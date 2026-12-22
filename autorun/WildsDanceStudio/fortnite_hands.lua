-- The Unity dance pack contains world rotations, without VMD arm goals.
-- Recover the distance between the hands on the original skeleton, then
-- move both wrists about their live midpoint. Lengths below are in metres.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Arms=require('WildsDanceStudio.arm_retarget')
local IK=require('WildsDanceStudio.leg_ik')
local M={}
local zero={x=0,y=0,z=0}
local down={x=0,y=-1,z=0}
local palmLength=.0951
local palmCenter=.65
local function dot(a,b)return a.x*b.x+a.y*b.y+a.z*b.z end
local function scale(v,s)return {x=v.x*s,y=v.y*s,z=v.z*s}end
local function smooth(t)
    t=math.max(0,math.min(1,t))
    return t*t*(3-2*t)
end

local function fingers(prefix,lookup,tips)
    local result={}
    for i,name in ipairs({'IndexF','MiddleF','RingF','PinkyF'}) do
        local base=prefix..name
        local a,b,c=lookup(base..1),lookup(base..2),lookup(base..3)
        local p=a.p
        if a.parent==prefix..'Palm' then p=Q.add(p,lookup(a.parent).p) end
        local tip=tips and tips[base..3]
        result[i]={key=base,p=p,middle=b.p,last=c.p,
            tip=tip and {x=tip[1],y=tip[2],z=tip[3]} or c.p}
    end
    return result
end

function M.bind(clip,lookup,tips)
    local plan={nodes={},chest='Spine_2'}
    if not clip.inverse[plan.chest] then return end
    local size=0
    for _,side in ipairs({'L','R'}) do
        local prefix=side..'_'
        local arm={clavicle=prefix..'Shoulder',shoulder=prefix..'UpperArm',
            elbow=prefix..'Forearm',wrist=prefix..'Hand'}
        local parent=plan.chest
        for _,key in ipairs({arm.clavicle,arm.shoulder,arm.elbow,arm.wrist}) do
            local node=lookup(key)
            if not clip.inverse[key] or node.parent~=parent then return end
            plan.nodes[key]=node
            parent=key
        end
        local knuckle=lookup(prefix..'MiddleF1')
        if knuckle.parent~=arm.wrist then return end
        arm.palm=scale(knuckle.p,palmCenter)
        arm.length=Q.distance(plan.nodes[arm.elbow].p,zero)+Q.distance(plan.nodes[arm.wrist].p,zero)
        local ok,points=pcall(fingers,prefix,lookup,tips)
        if ok then arm.fingers=points end
        size=size+Q.distance(knuckle.p,zero)
        plan[side]=arm
    end
    plan.size=size/(2*palmLength)
    return plan
end

-- In the converted basis both chains run along mirrored X axes. The
-- clavicles' common vertical and depth offsets cancel in the difference.
local function along(q,d)
    return {x=d*(1-2*(q.y*q.y+q.z*q.z)),y=2*d*(q.x*q.y+q.w*q.z),z=2*d*(q.x*q.z-q.w*q.y)}
end

local function reach(world,arm)
    local collar=along(world[arm.clavicle],.155111)
    local upper=along(world[arm.shoulder],.266514)
    local lower=along(world[arm.elbow],.223492)
    return Q.add(collar,Q.add(upper,lower))
end

local function tip(world,q,finger)
    local k=finger.key
    if not world[k..1] or not world[k..2] or not world[k..3] then return end
    return Q.add(Q.add(Q.rotate(q,finger.p),Q.rotate(world[k..1],finger.middle)),
        Q.add(Q.rotate(world[k..2],finger.last),Q.rotate(world[k..3],finger.tip)))
end

-- Facing palms can still have overlapping fingertips. Only tilt open hands
-- apart at contact, keeping each finger's animation relative to its wrist.
local function separate(plan,world,a,b,weight)
    if not plan.L.fingers or not plan.R.fingers then return end
    local l,r=a.wrist.q,b.wrist.q
    local n,m=Q.rotate(l,down),Q.rotate(r,down)
    local x,y=along(l,1),along(r,-1)
    weight=weight*smooth((-.55-dot(n,m))/.25)*smooth((dot(x,y)-.6)/.25)
    if weight<=0 then return end
    local normal=scale(Q.sub(m,n),1/Q.distance(n,m))
    local span=Q.sub(a.goal,b.goal)
    weight=weight*smooth(dot(normal,span)/.03)
    if weight<=0 then return end
    local depth=0
    for i,finger in ipairs(plan.L.fingers) do
        local p,q=tip(world,l,finger),tip(world,r,plan.R.fingers[i])
        if p and q then
            local d=Q.add(span,Q.sub(p,q))
            local gap=dot(d,normal)
            local slip=Q.distance(d,scale(normal,gap))
            depth=math.max(depth,(.016*plan.size-gap)*smooth((.04-slip)/.025))
        end
    end
    if depth<=0 then return end
    local shift=scale(normal,weight*math.min(.12,depth/(.34*plan.size)))
    a.turn=Q.mul(IK.rotation_between(x,Q.add(x,shift)),l)
    b.turn=Q.mul(IK.rotation_between(y,Q.sub(y,shift)),r)
end

local function target(arm,frame,delta)
    local origin,wrist=frame.shoulder.p,frame.wrist.p
    local reach=Q.distance(origin,wrist)
    -- A small translation near the shoulder can flip a fully folded arm.
    local limit=.45*reach
    local distance=Q.distance(delta,zero)
    if distance>limit then delta=scale(delta,limit/distance) end
    local goal=Q.add(wrist,delta)
    -- A straight elbow has no reliable bend plane. Swing the arm as a
    -- unit there, fading the radial component back in as the elbow bends.
    local straight=smooth((reach/arm.length-.96)/.037)
    if straight>0 then
        local ray=Q.sub(goal,origin)
        goal=Q.add(goal,scale(ray,straight*(reach/Q.distance(goal,origin)-1)))
    end
    return goal
end

function M.apply(plan,pose,world)
    local chest=world[plan.chest]
    local axis=along(chest,1)
    local l,r=plan.L,plan.R
    local wrists=Q.add(scale(axis,.046446),Q.add(reach(world,l),reach(world,r)))
    local width=dot(wrists,axis)
    local distance=Q.distance(wrists,zero)
    if width<=-.12 or distance>.55 then return end
    local knuckles=Q.add(along(world[l.wrist],palmLength),along(world[r.wrist],palmLength))
    local palms=Q.add(wrists,scale(knuckles,palmCenter))
    local palmGap=Q.distance(palms,zero)
    local gap=math.min(distance,palmGap)
    local weight=smooth((.42-gap)/.20)*smooth((width+.12)/.12)
    if weight==0 then return end

    local a=Arms.hand_frame(plan,'L',pose,chest)
    local b=Arms.hand_frame(plan,'R',pose,chest)
    local left=Q.add(a.wrist.p,Q.rotate(a.wrist.q,l.palm))
    local right=Q.add(b.wrist.p,Q.rotate(b.wrist.q,r.palm))
    local delta=scale(Q.sub(scale(palms,plan.size),Q.sub(left,right)),.5*weight)
    a.goal=target(l,a,delta)
    b.goal=target(r,b,scale(delta,-1))
    local contact=smooth((.085-palmGap)/.025)*smooth(width/.04)
    if contact>0 then separate(plan,world,a,b,contact) end
    Arms.place_hand(plan,'L',pose,a,a.goal,a.turn or a.wrist.q)
    Arms.place_hand(plan,'R',pose,b,b.goal,b.turn or b.wrist.q)
end

return M
