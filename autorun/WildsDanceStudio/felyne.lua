-- Felynes have a thigh carrier, two leg segments and one paw. Work in
-- unscaled character space until the terrain samples cross into world space.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Feet=require('WildsDanceStudio.foot_plant')
local Clip=require('WildsDanceStudio.implementer_clip')
local Terrain=require('WildsDanceStudio.foot_terrain_probe')
local M={}
local sides={'L','R'}
local function pitch(deg)
    local a=math.rad(deg)*.5
    return {w=math.cos(a),x=math.sin(a),y=0,z=0}
end
local function length(v)return math.sqrt(v.x*v.x+v.y*v.y+v.z*v.z) end
local function joint(xf,name)return xf:call('getJointByName',name) end

function M.compatible(xf)
    for _,pair in ipairs({{'COG','root'},{'Hip','COG'},{'Neck','Spine_2'},{'Head','Neck'}}) do
        local j=joint(xf,pair[1])
        local p=j and j:call('get_Parent')
        if not p or p:call('get_Name')~=pair[2] then return false end
    end
    for _,side in ipairs(sides) do
        local parent='Hip'
        for _,name in ipairs({'Thigh_Sub','Thigh','Shin','Foot','Toe'}) do
            local key=side..'_'..name
            local j=joint(xf,key)
            local p=j and j:call('get_Parent')
            if not p or p:call('get_Name')~=parent then return false end
            parent=key
        end
        if not joint(xf,side..'_Hand') then return false end
    end
    return true
end

function M.measure(xf,ground)
    if not ground then
        assert(M.compatible(xf),'Unsupported Felyne skeleton')
        local function rest(name)
            return assert(Q.vec(joint(xf,name):call('get_BaseLocalPosition')))
        end
        local scale=xf:call('get_Scale').y
        local height=rest('COG').y
        assert(height>0 and scale>0,'Unsupported Felyne skeleton')
        ground={id=xf:get_address(),read=Terrain.ground_reader(),height=height,scale=scale}
        for _,side in ipairs(sides) do
            local k=side..'_'
            local thigh=Q.add(rest(k..'Thigh_Sub'),rest(k..'Thigh'))
            local shin,foot,toe=rest(k..'Shin'),rest(k..'Foot'),rest(k..'Toe')
            -- Standing toe centers are about 3 cm up on the 7 cm paw.
            ground[side]={key=k,thigh=thigh,shin=shin,foot=foot,toe=toe,
                reach=length(shin)+length(foot),pad=length(toe)*.45,floor=0}
        end
        return ground
    end
    local base=ground.base_y or xf:call('get_Position').y
    for _,side in ipairs(sides) do
        local leg=ground[side]
        local p=joint(xf,leg.key..'Toe'):call('get_Position')
        local y=ground.read({x=p.x,y=base,z=p.z})
        if y and math.abs(y-base)<.22 then leg.floor=(y-base)/ground.scale end
    end
    return ground
end

local paw_pitch,toe_pitch=pitch(-34),pitch(-90)
local function paw(g,w,offset)
    local hip=Q.add(offset,Q.rotate(w.Hip,g.thigh))
    local bend=Q.add(hip,Q.rotate(w[g.key..'Thigh'],g.shin))
    local ankle=Q.add(bend,Q.rotate(w[g.key..'Shin'],g.foot))
    local foot=Q.mul(w[g.key..'Foot'],paw_pitch)
    local bottom=math.max(2*g.pad,g.pad-Q.rotate(foot,g.toe).y)
    return hip,bend,ankle,foot,bottom
end

-- Use the high standing percentile, not a possibly seated first frame.
function M.prepare(clip,ground,origin)
    local heights={}
    for i,frame in ipairs(clip.frames) do heights[i]=frame.bones.Hip.wpos[2] end
    table.sort(heights)
    local high=heights[1+math.floor(.9*(#heights-1))]
    local ratio=ground.height/(high>.3 and high or .86)
    local plan={cat=true,ground=ground,ratio=ratio,originY=origin,bias=ground.height-origin,first=clip.origin[2]}
    for _,side in ipairs(sides) do
        local g=ground[side]
        g.track={}
        local levels={}
        for i,frame in ipairs(clip.frames) do
            local w={Hip=Clip.world(clip,'Hip',frame)}
            for _,bone in ipairs({'Thigh','Shin','Foot'}) do
                local key=g.key..bone
                w[key]=Clip.world(clip,key,frame)
            end
            local p=frame.bones.Hip.wpos
            local offset={x=(clip.origin[1]-p[1])*ratio,y=p[2]*ratio,z=(p[3]-clip.origin[3])*ratio}
            local _,_,ankle,_,bottom=paw(g,w,offset)
            local ik=frame.bones[g.key..'Foot'].ik
            local goal=ik and {x=ik[1]*ratio,y=ik[2]*ratio,z=ik[3]*ratio} or ankle
            local h=ik and goal.y or ankle.y-bottom
            levels[i]=h
            g.track[i]={ankle=ankle,goal=goal,h=h,ik=ik~=nil,dx=0,dz=0}
        end
        table.sort(levels)
        local low=levels[1+math.floor(.05*(#levels-1))]
        for _,r in ipairs(g.track) do
            if r.ik then
                -- A planted ankle can rock by several millimetres on its toe.
                local lift=math.max(0,r.h-low)
                r.lift=lift*math.max(0,math.min(1,(lift-.007)/.009))
            end
            r.weight=(r.h<low+.035 or r.ankle.y<.12) and 1 or 0
        end
        Feet.anchors(g.track,clip.fps)
    end
    return plan
end

local forward={x=0,y=0,z=1}
local bend_spine=pitch(25)
function M.apply(plan,pose,offset,w,index,f)
    local ground=plan.ground
    local scale=plan.ratio
    offset.x,offset.z=offset.x*scale,offset.z*scale
    local requested=(offset.y+plan.first)*scale
    offset.y=0
    local gap,source_lift=math.huge,math.huge
    for _,side in ipairs(sides) do
        local g=ground[side]
        g.hip,g.bend,g.ankle,g.rotation,g.bottom=paw(g,w,offset)
        g.gap=g.ankle.y-g.bottom
        gap=math.min(gap,g.gap)
        local a=g.track[index]
        local b=g.track[index+1] or a
        if a.lift and b.lift then source_lift=math.min(source_lift,a.lift+(b.lift-a.lift)*f)
        else source_lift=-1 end
    end
    -- Both feet can leave the floor only on a source lift. For a grounded
    -- step keep the lower paw planted and preserve the swing paw's clearance.
    local fk_lift=math.max(0,requested+gap)
    local rise=source_lift>=0 and source_lift or fk_lift
    local height=math.max(ground.height*.55,requested)+rise-fk_lift
    for _,side in ipairs(sides) do
        local g=ground[side]
        local a=g.track[index]
        local b=g.track[index+1] or a
        local x=g.ankle.x+a.dx+(b.dx-a.dx)*f
        local z=g.ankle.z+a.dz+(b.dz-a.dz)*f
        local y=g.floor+g.bottom+g.gap-gap+rise
        local reach=g.reach-.002
        local depth=math.sqrt(math.max(0,reach^2-(x-g.hip.x)^2-(z-g.hip.z)^2))
        height=math.min(height,y+depth-g.hip.y)
        g.target={x=x,y=y,z=z}
        if plan.contacts then
            local toe=Q.rotate(g.rotation,g.toe)
            g.contact={x=x+.5*toe.x,y=y-g.floor-g.bottom,z=z+.5*toe.z}
        end
    end
    for _,side in ipairs(sides) do
        local g=ground[side]
        local k=g.key
        local thigh,shin=w[k..'Thigh'],w[k..'Shin']
        g.target.y=g.target.y-height
        -- Transport the knee direction with the leg, so a folded shin
        -- cannot pull the pole through the hip-to-ankle axis.
        local turn=assert(IK.rotation_between(Q.sub(g.bend,g.hip),Q.sub(g.target,g.hip)))
        local pole=Q.add(g.hip,Q.rotate(turn,Q.rotate(thigh,forward)))
        local solution=assert(IK.solve(g.hip,g.bend,g.ankle,g.target,pole))
        local q=assert(IK.rotations(g.hip,g.bend,g.ankle,solution,w.Hip,thigh,shin))
        pose[k..'Thigh'],pose[k..'Shin']=q.thigh_local,q.knee_local
        pose[k..'Foot']=Q.mul(Q.inverse(q.knee_world),g.rotation)
        if pose[k..'Toe'] then pose[k..'Toe']=Q.mul(Q.inverse(g.rotation),Q.mul(w[k..'Toe'],toe_pitch)) end
    end
    offset.y=height-plan.originY
    -- Carry the Felyne's natural forward lean without tipping the authored face or paws.
    pose.Spine_2=Q.mul(pose.Spine_2,bend_spine)
    for _,n in ipairs({'L_Shoulder','R_Shoulder','Neck'}) do
        if pose[n] then pose[n]=Q.mul(Q.inverse(bend_spine),pose[n]) end
    end
end

return M
