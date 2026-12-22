-- Work in the character root frame. Terrain supplies only the vertical coordinate.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Shoe=require('WildsDanceStudio.shoe_contact')
local Clip=require('WildsDanceStudio.implementer_clip')
local M={}
local sides={'L','R'}
local function mix(a,b,t)return a+(b-a)*t end
local function smooth(t)
    t=math.min(1,math.max(0,t))
    return t*t*(3-2*t)
end
local function percentile(a,p)
    table.sort(a)
    return a[1+math.floor((#a-1)*p)]
end

local function chain(leg,w,offset)
    local key,g=leg.key,leg.geometry
    local thigh=w[key..'Thigh']
    local knee=w[key..'Knee'] or thigh
    local shin=w[key..'Shin']
    local hip=Q.add(offset,Q.rotate(w.Hip,g.Thigh))
    local bend=Q.add(hip,Q.rotate(thigh,g.Knee))
    local ankle=Q.add(Q.add(bend,Q.rotate(knee,g.Shin)),Q.rotate(shin,g.Foot))
    local toe=Q.add(ankle,Q.rotate(w[key..'Foot'],leg.toe))
    return ankle,toe,hip,bend
end

local function clearance(leg,ankle,toe)
    local ref=leg.stand
    return math.min(ankle.y-ref.foot-(ref.floorFoot or 0),toe.y-ref.toe-(ref.floorToe or 0))
end

-- Consolidate each quiet interval into one anchor. Blend the entry and release
-- over three source frames instead of feeding back the last displayed pose.
function M.anchors(track,fps,step)
    local start,previous
    for i=2,#track+1 do
        if step then step(i) end
        local a,b=track[i-1],track[i]
        local quiet=b and a.weight>.9 and b.weight>.9 and
            Q.distance(a.goal,b.goal)*fps<.21 and Q.distance(a.ankle,b.ankle)*fps<.55
        if quiet and not start then start=i-1 end
        if start and not quiet then
            local last=i-1
            if last-start>=3 then
                local x,z=0,0
                for k=start,last do
                    x=x+track[k].ankle.x
                    z=z+track[k].ankle.z
                end
                x,z=x/(last-start+1),z/(last-start+1)
                for k=math.max(previous and previous+1 or 1,start-2),math.min(#track,last+2) do
                    local row=track[k]
                    row.held=k>=start and k<=last
                    local amount=smooth(math.min(k-start+3,last-k+3)/3)*row.weight
                    -- Fade the correction at the edge, not the distance back to
                    -- the anchor after the dancer has already taken a step.
                    local p=track[math.max(start,math.min(last,k))].ankle
                    local dx,dz=x-p.x,z-p.z
                    -- Release a travelling foot even if its source handle is stationary.
                    amount=amount*(1-smooth((math.sqrt(dx*dx+dz*dz)-.045)/.045))
                    -- Overlapping fades share the gap, never the planted endpoints.
                    local blend=previous and k<start and k<=previous+2
                        and smooth((k-previous)/(start-previous)) or 1
                    row.dx,row.dz=mix(row.dx,dx*amount,blend),mix(row.dz,dz*amount,blend)
                end
                previous=last
            end
            start=nil
        end
    end
    -- At adjoining holds there may be no frames available for a fade.
    -- Ease out and back in on the source timeline, keeping still spans fixed.
    local max_step=.30/fps
    local function ease(x,neighbor)
        if x>0 then return math.min(x,math.max(0,neighbor+max_step)) end
        return math.max(x,math.min(0,neighbor-max_step))
    end
    local function limit(row,other)
        row.dx=ease(row.dx,other.dx)
        row.dz=ease(row.dz,other.dz)
    end
    for i=2,#track do
        if step then step(i) end
        limit(track[i],track[i-1])
    end
    for i=#track-1,1,-1 do
        if step then step(i) end
        limit(track[i],track[i+1])
    end
end

-- Some clips have no foot handles. Remove isolated lateral reversals
-- near the floor, leaving a travelling step and a steady glide alone.
local function settle(track,fps,step)
    for i=2,#track-1 do
        if step then step(i) end
        local a,b,c=track[i-1],track[i],track[i+1]
        local weight=math.min(a.weight,b.weight,c.weight)
        if weight>0 and not b.held then
            local p,q,r=a.ankle,b.ankle,c.ankle
            local speed=math.sqrt((r.x-p.x)^2+(r.z-p.z)^2)*fps*.5
            local amount=.25*weight*(1-smooth((speed-.25)/.65))
            b.dx=b.dx+(p.x+r.x-2*q.x)*amount
            b.dz=b.dz+(p.z+r.z-2*q.z)*amount
        end
    end
end

function M.prepare(clip,geometry,stand,originY,step)
    local plan={originY=originY,ground=stand}
    local floors={}
    for _,side in ipairs(sides) do
        local key=side..'_'
        local g=geometry[side]
        local leg={key=key,geometry=g,stand=stand[side],toe=Q.add(g.Instep,g.Toe),track={}}
        plan[side]=leg
        local heights={}
        local project
        if clip.frames[1].rotations and wds_import.make_leg then
            local o=clip.offsets
            project=wds_import.make_leg(o.Hip,g.Thigh,o[key..'Thigh'],g.Knee,
                o[key..'Knee'] or o[key..'Thigh'],g.Shin,o[key..'Shin'],g.Foot,o[key..'Foot'],leg.toe)
        end
        for i,frame in ipairs(clip.frames) do
            if step then step(i) end
            local p=frame.bones.Hip.wpos
            local offset={x=clip.origin[1]-p[1],y=p[2]-clip.origin[2],z=p[3]-clip.origin[3]}
            local ankle,toe
            if project then
                local x,y,z,ty=project(frame.rotations)
                ankle={x=x+offset.x,y=y+offset.y,z=z+offset.z}
                toe={y=ty+offset.y}
            else
                local w={Hip=Clip.world(clip,'Hip',frame)}
                for _,bone in ipairs({'Thigh','Knee','Shin','Foot'}) do
                    local name=key..bone
                    if clip.inverse[name] then w[name]=Clip.world(clip,name,frame) end
                end
                ankle,toe=chain(leg,w,offset)
            end
            local h=originY+clearance(leg,ankle,toe)
            local ik=frame.bones[key..'Foot'].ik
            local goal=ik and {x=ik[1],y=ik[2],z=ik[3]} or ankle
            heights[i]=ik and ik[2] or h
            leg.track[i]={ankle=ankle,goal=goal,h=h,height=heights[i],dx=0,dz=0}
        end
        local floor=percentile(heights,.05)
        -- Split the standing shoe correction between the clip baseline and
        -- contact IK so takeoff neither drops the whole lift nor pins the heel.
        local ref=leg.stand
        local shoe=ref.sole and .5*(ref.idle-ref.bias) or 0
        for _,row in ipairs(leg.track) do
            row.weight=1-smooth((row.height-floor-.022)/.045)
            if row.weight==1 then floors[#floors+1]=row.h+shoe end
        end
        M.anchors(leg.track,clip.fps,step)
        leg.has_ik=clip.frames[1].bones[key..'Foot'].ik~=nil
        if not leg.has_ik then settle(leg.track,clip.fps,step) end
    end
    plan.bias=-percentile(floors,.5)
    return plan
end

-- A pose can rest on a hip, elbow or knee. Preserve the authored angles
-- instead of stretching both legs to put the soles on the floor.
local pad={Hip=.125,Spine_0=.11,Spine_1=.12,Spine_2=.115,Head=.14,
    Thigh=.09,Knee=.068,Shin=.055,UpperArm=.063,Forearm=.045,Hand=.035}
function M.pose(plan,clip,rig,xf)
    local _,_,_,world=Clip.sample(clip,0,rig.channels)
    local positions={Hip={x=0,y=0,z=0}}
    local low,high,radius=-pad.Hip,0,.5
    for _,channel in ipairs(rig.channels) do
        local key,parent=channel.key,channel.parent
        if key and positions[parent] then
            local joint=xf:call('getJointByName',channel.name)
            local link=Q.vec(joint:call('get_LocalPosition'))
            local p=Q.add(positions[parent],Q.rotate(world[parent],link))
            positions[key]=p
            local side,bone=channel.name:match('^([LR])_(.+)')
            local gap=pad[bone or channel.name] or .015
            if bone=='Foot' or bone=='Toe' then gap=plan[side].stand[bone:lower()] end
            low=math.min(low,p.y-gap)
            high=math.max(high,p.y+(bone=='Hand' and .11 or gap))
            radius=math.max(radius,math.sqrt(p.x*p.x+p.z*p.z)+gap)
        end
    end
    plan.bias=-low-plan.originY
    plan.pose_height=high-low+.17
    plan.pose_radius=math.max(radius,.73)
    if plan.pose_height<1.2 and world.Head and world.Spine_2
        and math.abs(Q.rotate(world.Spine_2,{x=0,y=1,z=0}).y)<.58 then
        local face=Q.rotate(world.Head,{x=0,y=0,z=1})
        plan.heading=math.abs(face.y)>.8 and math.pi/2 or math.atan(face.x,face.z)
    end
end

local function solve(leg,pose,w,lift)
    local key=leg.key
    local hip,bend,ankle=leg.hip,leg.bend,leg.ankle
    local target=leg.target
    target.y=target.y-lift
    if Q.distance(ankle,target)<.0001 then return end
    -- Carry the authored bend direction into the new plane, even near extension.
    local ab,ac=Q.sub(bend,hip),Q.sub(ankle,hip)
    local t=(ab.x*ac.x+ab.y*ac.y+ab.z*ac.z)/(ac.x*ac.x+ac.y*ac.y+ac.z*ac.z)
    local pole=Q.sub(bend,{x=t*ac.x,y=t*ac.y,z=t*ac.z})
    local solved=assert(IK.solve(hip,bend,ankle,target,pole))
    local thigh=w[key..'Thigh']
    local knee=w[key..'Knee'] or thigh
    local rotation=assert(IK.rotations(hip,bend,ankle,solved,w.Hip,thigh,knee))
    pose[key..'Thigh']=rotation.thigh_local
    pose[key..'Knee']=rotation.knee_local
    local shin=Q.mul(rotation.knee_world,pose[key..'Shin'])
    pose[key..'Foot']=Q.mul(Q.inverse(shin),w[key..'Foot'])
end

local function solve_pose(plan,pose,offset,w,i,f,reference)
    if plan.pose_height then offset.y=offset.y+plan.bias;return end
    local sum,total,support=0,0,0
    for _,side in ipairs(sides) do
        local leg=plan[side]
        local a,b=leg.track[i],leg.track[i+1] or leg.track[i]
        local ankle,toe,hip,bend=chain(leg,w,offset)
        local gap=plan.originY+clearance(leg,ankle,toe)+plan.bias
        local ref=leg.stand
        if ref.sole then
            gap=Shoe.gap(ref,{y=plan.originY+ankle.y+plan.bias},w[leg.key..'Foot'],gap,ref.rear,ref.front)
        end
        local weight=mix(a.weight,b.weight,f)
        if not leg.has_ik then weight=math.min(weight,1-smooth((gap-.025)/.045)) end
        local target={x=ankle.x+mix(a.dx,b.dx,f),z=ankle.z+mix(a.dz,b.dz,f)}
        leg.ankle,leg.hip,leg.bend,leg.target=ankle,hip,bend,target
        leg.gap,leg.weight,leg.toe_pos=gap,weight,toe
        -- Preserve this frame's hip-to-ankle distance, including its authored bend.
        local span=(target.x-hip.x)^2+(target.z-hip.z)^2
        local length=Q.distance(hip,ankle)
        local reach=Q.distance(hip,bend)+Q.distance(bend,ankle)
        local height=math.sqrt(math.max(0,length*length-span))
        local limit=math.sqrt(math.max(0,reach*reach-span))
        -- A nearly horizontal leg cannot reliably determine pelvis height.
        -- Fade its leverage before the vertical solution changes sign.
        local drop=hip.y-ankle.y
        local upright=smooth(drop/(.45*reach))
        local desired=(height-drop)*upright-gap
        -- Near extension a small height error changes the knee angle most.
        local strength=weight^2*upright/(.015+limit-height)
        sum,total=sum+strength*desired,total+strength
        support=math.max(support,weight*upright)
        leg.limit=limit-drop-gap
        -- Leave up to 3 mm of bend when the other foot sets the hip height.
        leg.reserve=math.min(.003,(limit-height)*.5*upright)
    end
    -- Only a planted leg imposes a hard reach limit. A releasing foot
    -- takes up the remaining distance instead of pulling the pelvis down.
    local wanted=total>0 and support*sum/total or 0
    local shift=wanted
    for _,side in ipairs(sides) do
        local leg=plan[side]
        shift=math.min(shift,mix(wanted,leg.limit,leg.weight^3))
    end
    if reference then return shift end
    if plan.measure_slope then
        local flat=plan.flat
        if not flat then
            flat={originY=plan.originY,bias=plan.bias}
            for _,side in ipairs(sides) do
                local leg=plan[side]
                local ref=leg.stand
                local stand={foot=ref.foot,toe=ref.toe,sole=ref.sole,bias=ref.bias,lift=ref.lift,
                    rear=0,front=0}
                flat[side]={stand=stand,key=leg.key,track=leg.track,geometry=leg.geometry,
                    toe=leg.toe,has_ik=leg.has_ik}
            end
            plan.flat=flat
        end
        flat.originY,flat.bias=plan.originY,plan.bias
        plan.terrain_shift=shift-solve_pose(flat,nil,offset,w,i,f,true)
    end
    local lift=plan.bias+shift
    for _,side in ipairs(sides) do
        local leg=plan[side]
        local target,ankle,toe=leg.target,leg.ankle,leg.toe_pos
        local free=math.max(0,(leg.gap+shift)*(1-leg.weight),shift-leg.limit+leg.reserve)
        target.y=ankle.y+plan.bias-leg.gap+free
        if plan.contacts then
            leg.contact={x=target.x+.4*(toe.x-ankle.x),y=free,z=target.z+.4*(toe.z-ankle.z)}
        end
        solve(leg,pose,w,lift)
    end
    offset.y=offset.y+lift
end
-- A vehicle is above the ground even at the lowest point in its cycle.
-- Keep the authored hip height and move the body along the deck normal
-- when a boot touches it. No previous-frame state is needed after a seek.
local function ride(plan,offset,w,i,f)
    offset.y=offset.y+plan.ride.hip-plan.originY
    local planes=plan.ride.planes
    if not planes then return end
    local a,b=planes[i],planes[i+1] or planes[i]
    local weight=mix(a[5],b[5],f)
    if weight<=0 then return end
    local x,y,z=mix(a[1],b[1],f),mix(a[2],b[2],f),mix(a[3],b[3],f)
    local height=mix(a[4],b[4],f)-plan.originY*y
    local function gap(p,pad)
        return p.x*x+p.y*y+p.z*z-height-pad
    end
    local low=math.huge
    for _,side in ipairs(sides) do
        local leg=plan[side]
        local ankle,toe=chain(leg,w,offset)
        local ref=leg.stand
        low=math.min(low,gap(ankle,ref.foot),gap(toe,ref.toe))
    end
    local d=weight*low
    offset.x,offset.y,offset.z=offset.x-x*d,offset.y-y*d,offset.z-z*d
end

function M.apply(plan,pose,offset,w,i,f)
    if plan.ride then return ride(plan,offset,w,i,f) end
    solve_pose(plan,pose,offset,w,i,f,false)
    if plan.skates then offset.y=offset.y+plan.skates[1] end
end

return M
