-- Session-only roster. Never keep a live transform, joint or mesh in the editor.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={layouts={'Row','Column','Triangle','Circle'},limit=6}
M.stages={'Current scene','White studio','Nocturne','Sakura','Jade','Eclipse','Rooftop','Garden','Dollhouse','Pumpkin Castle',
    'Sunset Studio','Moonlit Garden'}

if wds_import and wds_import.hasDanceStudio then
    M.preview=require('WildsDanceStudio.preview_room')
    M.stages[13],M.stages[14]='Dark stage','Blue preview'
end

function M.stage_index(studio)
    for i,id in ipairs(M.stages) do if id==studio then return i end end
    return 1
end

function M.new()
    return {{seat=1},index=1,layout=1,spacing=1}
end

-- Keep playback arrays dense and ordered even when the editor has empty seats.
function M.slot(cast,seat)
    for i,slot in ipairs(cast) do
        if slot.seat==seat then return slot,i end
        if slot.seat>seat then return nil,i end
    end
    return nil,#cast+1
end

function M.occupied(cast,row)
    if row and row.virtual then return end
    for _,slot in ipairs(cast) do
        local other=slot.dancer
        if (not row and not other) or (row and other and row.id==other.id) then return slot.seat end
    end
end

function M.select(cast,row)
    local used=M.occupied(cast,row)
    if used and used~=cast.index then return false end
    local slot,i=M.slot(cast,cast.index)
    if not slot then
        slot={seat=cast.index}
        table.insert(cast,i,slot)
    elseif #cast==1 then slot.angle=nil end
    slot.dancer,slot.pose=row,nil
    return true
end

function M.remove(cast)
    local slot,i=M.slot(cast,cast.index)
    if slot then table.remove(cast,i) end
    if #cast==1 then
        local last=cast[1]
        last.x,last.y,last.z,last.pose=nil,nil,nil,nil
    end
end

-- A virtual choice may occur more than once. Give every performance its
-- own model handles. Live actors keep their updated lookup hint across songs.
function M.members(cast,standins)
    local members={}
    for i,slot in ipairs(cast) do
        local row=slot.dancer
        if standins and row and row.kind=='Human NPC' then
            row={double=true,source=row,kind=row.kind,code=row.code,name=row.name}
        elseif row and row.virtual then
            row={}
            for k,v in pairs(slot.dancer) do row[k]=v end
        end
        if row then row.angle=slot.angle end
        members[i]={dancer=row,seat=slot.seat}
    end
    return members
end

local function unit(layout,i,n)
    if layout=='Column' then return 0,i-(n+1)/2 end
    if layout=='Circle' then
        local a=2*math.pi*(i-1)/n
        return math.sin(a),-math.cos(a)
    end
    if layout=='Triangle' and n>=3 then
        if i==1 then return 0,-1 end
        if n<=4 then return i-(n+2)/2,0 end
        if i<=3 then return i-2.5,0 end
        return i-(n+4)/2,1
    end
    return i-(n+1)/2,0
end

local function dimensions(actor)
    local p=actor.plant
    if actor.rig.monster then
        local r,h=p.radius*p.ground.scale,p.height*p.ground.scale
        local crown=p.family=='Primate' and 2.8 or 2.2
        return r,math.max(crown*h,r*.8),p.ratio*p.ground.scale
    end
    if actor.rig.cat then
        local h=p.ground.height*p.ground.scale
        return 1.1*h,2.65*h,p.ratio*p.ground.scale
    end
    if p and p.pose_height then return p.pose_radius,p.pose_height,1 end
    return .9,2.05,1
end

-- The terrain ray starts 35 cm above its reference. Walk the reference
-- up a bank so the outer dancers do not start inside it.
local function floor_at(read,origin,target)
    local steps=math.max(1,math.ceil(Q.distance(origin,target)/.8))
    local y=origin.y
    for i=1,steps do
        local t=i/steps
        local p={x=origin.x+(target.x-origin.x)*t,y=y,z=origin.z+(target.z-origin.z)*t}
        local hit=read(p)
        if not hit then p.y=y+.35;hit=read(p) end
        if hit and math.abs(hit-y)<.65 then y=hit end
    end
    return y
end

-- Reuse the opening centre and preset distances even if a pose changes size.
function M.arrange(group,cast,read)
    for i,p in ipairs(group.points) do
        local slot=group.exact and {} or cast[i]
        local spacing=group.exact and 1 or cast.spacing
        local x=p.base_x*spacing+(slot.x or 0)
        local z=p.base_z*spacing+(slot.z or 0)
        if not p.origin or x~=p.x or z~=p.z then
            p.x,p.z=x,z
            p.origin=Q.add(group.origin,Q.rotate(group.yaw,{x=x,y=0,z=z}))
            if read and not group.studio then p.origin.y=floor_at(read,group.origin,p.origin) end
        end
        local angle=slot.angle or 0
        if angle~=p.angle then
            local half=math.rad(angle)*.5
            p.angle=angle
            p.turn={w=math.cos(half),x=0,y=math.sin(half),z=0}
            p.yaw=Q.mul(group.yaw,p.turn)
        end
    end
end

function M.resize(group,actors)
    for i,p in ipairs(group.points) do p.r,p.h,p.scale=dimensions(actors[i]) end
end

function M.distinct(cast,n)
    local used={}
    for _,slot in ipairs(cast) do
        local index=(slot.seat-1)%n+1
        if used[index] then return false end
        used[index]=true
    end
    return true
end

-- Clip.sample subtracts each track's first hip position. Restore the horizontal
-- differences once, in stage coordinates, leaving grounding local to each dancer.
function M.opening(clips,seats,mode)
    if #seats<2 or mode==3 or mode==4 then return end
    local points={}
    local used={}
    for i,seat in ipairs(seats) do
        if used[seat.track] then return end
        used[seat.track]=true
        local clip=clips[seat.track]
        if not clip then return end
        local x,z=-clip.origin[1],clip.origin[3]
        for _,p in ipairs(points) do
            -- Repeated tracks and small differences in stance need the preset.
            if mode~=2 and (x-p.x)^2+(z-p.z)^2<.5^2 then return end
        end
        points[i]={x=x,z=z}
    end
    points.exact=mode==2
    points.first=clips[1].origin
    return points
end

-- A rigid preset scales to the closest pair. Manual offsets remain in
-- metres and therefore retain their meaning when a model is replaced.
function M.layout(cast,actors,origin,yaw,read,opening)
    local layout=opening and 'VMD' or M.layouts[cast.layout]
    local points,step,sumx,sumz={},opening and 1 or 0,0,0
    local has_hunter=false
    for i,actor in ipairs(actors) do
        if not actor.dancer then has_hunter=true end
        local x,z
        if opening then x,z=opening[i].x,opening[i].z
        else x,z=unit(layout,i,#actors) end
        local r,h,scale=dimensions(actor)
        local point={x=x,z=z,r=r,h=h,scale=scale}
        point.face=actor.rig.monster and (actor.plant.tiny and 0 or .16) or .3
        if not opening then
            for _,p in ipairs(points) do
                local distance=math.sqrt((x-p.x)^2+(z-p.z)^2)
                step=math.max(step,(p.r+r+.25)/distance)
            end
        end
        points[i]=point
        sumx,sumz=sumx+x,sumz+z
    end
    for _,p in ipairs(points) do
        p.base_x,p.base_z=(p.x-sumx/#actors)*step,(p.z-sumz/#actors)*step
    end
    local pose=#actors==1 and actors[1].plant and actors[1].plant.pose_height
    local heading=pose and actors[1].plant.heading
    local group={points=points,origin=origin,yaw=yaw,layout=layout,has_hunter=has_hunter,studio=cast.studio,
        pose_height=pose,heading=heading,reclined=heading~=nil}
    if opening then
        -- The importer stored camera positions relative to track one, even when that seat is empty.
        group.lens={x=-opening.first[1]-sumx/#actors,y=0,z=opening.first[3]-sumz/#actors}
        group.exact=opening.exact
    end
    M.arrange(group,cast,read)
    return group
end

function M.plan(cast,actors,viewer,read,opening)
    local origin=assert(Q.vec(viewer:call('get_Position')))
    if cast.studio then
        -- The wider sets need extra vertical clearance above the cliffs around camp.
        local classic=cast.studio=='White studio' or cast.studio=='Nocturne'
        origin.y=origin.y+(classic and 60 or 96)
    end
    local q=viewer:call('get_Rotation')
    local yaw=assert(Q.quat({x=0,y=q.y,z=0,w=q.w}))
    return M.layout(cast,actors,origin,yaw,read,opening)
end

return M
