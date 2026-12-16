-- Calibrate the live proportions and anatomical palm bases before solving the arms.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local M={}
local sides={'L','R'}
local identity={w=1,x=0,y=0,z=0}
local zero={x=0,y=0,z=0}
local function vec(a)return {x=a[1],y=a[2],z=a[3]}end
local function scale(a,t)return {x=a.x*t,y=a.y*t,z=a.z*t}end
local function midpoint(a,b)return scale(Q.add(a,b),.5)end
local function mix(a,b,t)return Q.add(vec(a),scale(Q.sub(vec(b),vec(a)),t))end
local function smooth(t)
    t=math.max(0,math.min(1,t))
    return t*t*(3-2*t)
end

local function forward(nodes,name,cache,rotations,world)
    if cache[name] then return cache[name] end
    local node=nodes[name]
    local parent=forward(nodes,node.parent,cache,rotations,world)
    local result={p=Q.add(parent.p,Q.rotate(parent.q,node.p)),
        q=world and world[name] or Q.mul(parent.q,rotations and rotations[name] or node.q)}
    cache[name]=result
    return result
end

function M.bind(geometry,lookup)
    if not geometry or geometry.version~=1 then return nil end
    local nodes={}
    local function collect(name,stop)
        if name==stop or nodes[name] then return end
        local row=assert(lookup(name),name)
        assert(row.parent,'Arm hierarchy does not reach '..stop)
        nodes[name]=row
        collect(row.parent,stop)
    end
    local plan={chest=geometry.chest,nodes=nodes}
    local centers={}
    local span_source,span_target=0,0
    for _,side in ipairs(sides) do
        local prefix=side..'_'
        local clavicle,shoulder,elbow,wrist=prefix..'Shoulder',prefix..'UpperArm',prefix..'Forearm',prefix..'Hand'
        local source=geometry[side]
        collect(wrist,geometry.chest)
        assert(nodes[shoulder].parent==clavicle and nodes[elbow].parent==shoulder and nodes[wrist].parent==elbow,
            'Unsupported arm chain')
        local palm={}
        for _,finger in ipairs({'IndexF1','MiddleF1','PinkyF1'}) do
            local name=prefix..finger
            collect(name,wrist)
            -- Unmapped metacarpals use identity during playback.
            local p=zero
            while name~=wrist do
                local node=nodes[name]
                p=Q.add(p,node.p)
                name=node.parent
            end
            palm[#palm+1]=p
        end
        local x={x=side=='L' and 1 or -1,y=0,z=0}
        local anatomical=assert(Q.align(x,{x=0,y=0,z=1},palm[2],Q.sub(palm[1],palm[3])))
        local basis=source.palm
        plan[side]={clavicle=clavicle,shoulder=shoulder,elbow=elbow,wrist=wrist,
            collar=assert(IK.rotation_between(nodes[shoulder].p,vec(source.collar))),
            upper=assert(IK.rotation_between(nodes[elbow].p,x)),lower=assert(IK.rotation_between(nodes[wrist].p,x)),
            source_palm=vec(source.palmOffset),target_palm=scale(Q.add(Q.add(palm[1],palm[2]),palm[3]),1/3),
            palm_basis={w=basis[1],x=basis[2],y=basis[3],z=basis[4]},hand_basis=Q.inverse(anatomical),
            reach=source.upper+source.lower}
        centers[side]=forward(nodes,shoulder,{[geometry.chest]={p=zero,q=identity}}).p
        span_source=span_source+source.upper+source.lower
        span_target=span_target+Q.distance(nodes[elbow].p,zero)+Q.distance(nodes[wrist].p,zero)
    end
    plan.width=Q.distance(centers.L,centers.R)/geometry.span
    plan.reach=span_target/span_source
    plan.arm_length=span_target/2
    plan.source_span=geometry.span
    return plan
end

function M.apply(plan,pose,world,first,last,f)
    local chest=world[plan.chest]
    local cache={[plan.chest]={p=zero,q=chest}}
    local l,r=mix(first.L.wrist,last.L.wrist,f),mix(first.R.wrist,last.R.wrist,f)
    local calibrate=1-smooth((r.x-l.x)/(.25*plan.source_span))
    if calibrate==0 then return end
    local function scaled(v)return {x=v.x*plan.width,y=v.y*plan.reach,z=v.z*plan.reach}end
    for _,side in ipairs(sides) do
        local arm=plan[side]
        local parent=forward(plan.nodes,plan.nodes[arm.clavicle].parent,cache,pose,world)
        world[arm.clavicle]=Q.mul(world[arm.clavicle],Q.slerp(identity,arm.collar,calibrate))
        pose[arm.clavicle]=Q.mul(Q.inverse(parent.q),world[arm.clavicle])
        world[arm.shoulder]=Q.mul(world[arm.shoulder],Q.slerp(identity,arm.upper,calibrate))
        world[arm.elbow]=Q.mul(world[arm.elbow],Q.slerp(identity,arm.lower,calibrate))
        forward(plan.nodes,arm.wrist,cache,pose,world)
    end
    local center=midpoint(cache[plan.L.shoulder].p,cache[plan.R.shoulder].p)
    for _,side in ipairs(sides) do
        local arm=plan[side]
        local source_palm=Q.mul(world[arm.wrist],arm.palm_basis)
        local hand=Q.slerp(world[arm.wrist],Q.mul(source_palm,arm.hand_basis),calibrate)
        local a,b=first[side],last[side]
        local shoulder,elbow,wrist=cache[arm.shoulder],cache[arm.elbow],cache[arm.wrist]
        local wrist_local=side=='L' and l or r
        local source_upper=mix(a.shoulder,b.shoulder,f)
        local source_reach=Q.distance(source_upper,wrist_local)/arm.reach
        -- Full-length gestures and crossed wrists retain their calibrated FK envelope.
        local amount=calibrate*(1-smooth((source_reach-.87)/.12))
            *(1-smooth((Q.distance(wrist_local,zero)/arm.reach-.60)/.40))
        pose[arm.shoulder]=Q.mul(Q.inverse(cache[arm.clavicle].q),shoulder.q)
        pose[arm.elbow]=Q.mul(Q.inverse(shoulder.q),elbow.q)
        local forearm=elbow.q
        if amount>0 then
            local source_handle=Q.add(wrist_local,Q.rotate(Q.mul(Q.inverse(chest),source_palm),arm.source_palm))
            local palm_goal=Q.add(center,Q.rotate(chest,scaled(source_handle)))
            local desired=Q.sub(palm_goal,Q.rotate(hand,arm.target_palm))
            local wrist_goal=Q.add(wrist.p,scale(Q.sub(desired,wrist.p),amount))
            local source_ray=Q.rotate(chest,Q.sub(wrist_local,source_upper))
            local source_bend=Q.rotate(chest,Q.sub(mix(a.elbow,b.elbow,f),source_upper))
            local aim=IK.rotation_between(source_ray,Q.sub(wrist_goal,shoulder.p))
            if aim then
                local pole=Q.add(shoulder.p,Q.rotate(aim,source_bend))
                local ik=assert(IK.solve(shoulder.p,elbow.p,wrist.p,wrist_goal,pole))
                local solved=assert(IK.rotations(shoulder.p,elbow.p,wrist.p,ik,cache[arm.clavicle].q,shoulder.q,elbow.q))
                pose[arm.shoulder]=solved.thigh_local
                pose[arm.elbow]=solved.knee_local
                forearm=solved.knee_world
            end
        end
        pose[arm.wrist]=Q.mul(Q.inverse(forearm),hand)
    end
end

function M.hand_frame(plan,side,pose,chest)
    local arm=plan[side]
    local cache={[plan.chest]={p=zero,q=chest}}
    local wrist=forward(plan.nodes,arm.wrist,cache,pose)
    return {shoulder=cache[arm.shoulder],elbow=cache[arm.elbow],wrist=wrist,clavicle=cache[arm.clavicle]}
end

function M.place_hand(plan,side,pose,frame,wrist_goal,orientation)
    local arm=plan[side]
    local shoulder,elbow,wrist=frame.shoulder,frame.elbow,frame.wrist
    local aim=IK.rotation_between(Q.sub(wrist.p,shoulder.p),Q.sub(wrist_goal,shoulder.p))
    if not aim then return end
    local pole=Q.add(shoulder.p,Q.rotate(aim,Q.sub(elbow.p,shoulder.p)))
    local ik=assert(IK.solve(shoulder.p,elbow.p,wrist.p,wrist_goal,pole))
    local solved=assert(IK.rotations(shoulder.p,elbow.p,wrist.p,ik,frame.clavicle.q,shoulder.q,elbow.q))
    pose[arm.shoulder],pose[arm.elbow]=solved.thigh_local,solved.knee_local
    pose[arm.wrist]=Q.mul(Q.inverse(solved.knee_world),orientation)
end

return M
