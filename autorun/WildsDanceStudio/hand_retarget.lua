-- Retarget animated finger deltas and apply confirmed contacts.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Arms=require('WildsDanceStudio.arm_retarget')
local Clip=require('WildsDanceStudio.implementer_clip')
local M={}
local sides={'L','R'}
local identity={w=1,x=0,y=0,z=0}
local zero={x=0,y=0,z=0}
local x={x=1,y=0,z=0}
local y={x=0,y=1,z=0}
local z={x=0,y=0,z=1}
local function vec(a)return {x=a[1],y=a[2],z=a[3]}end
local function scale(a,t)return {x=a.x*t,y=a.y*t,z=a.z*t}end
local function middle(a,b)return scale(Q.add(a,b),.5)end
local function smooth(t)
    t=math.max(0,math.min(1,t))
    return t*t*(3-2*t)
end

local function chain(joints,wrist,name)
    local links={}
    while name~=wrist do
        local node=joints[name]
        assert(node and node.parent,'Incomplete finger chain')
        table.insert(links,1,name)
        name=node.parent
    end
    return links
end

-- Compare the source rotations before character retargeting. Relative forearm
-- travel cancels the rest-axis correction that differs between reference PMXs.
local function matches(clip,i,range)
    local spec,frames=range.match,clip.frames
    local function chest_space(frame,key)
        return Q.mul(Q.inverse(Clip.rotation(clip,frame,clip.arm_geometry.chest)),Clip.rotation(clip,frame,key))
    end
    for _,side in ipairs(sides) do
        local expected=spec[side]
        local wrist,forearm=side..'_Hand',side..'_Forearm'
        if Q.angle(chest_space(frames[i],wrist),expected.hand)>15 then return false end
        local middle=chest_space(frames[i],forearm)
        local a=chest_space(frames[i-spec.beforeFrames],forearm)
        local b=chest_space(frames[i+spec.afterFrames],forearm)
        if math.abs(Q.angle(a,middle)-expected.forearmIn)>.05
            or math.abs(Q.angle(b,middle)-expected.forearmOut)>.05 then return false end
        local first=i+math.ceil((range.enter-range.shoulderAnchor.time)*clip.fps)
        local last=i+math.floor((range.leave-range.shoulderAnchor.time)*clip.fps)
        for j=first,last do
            local hand=Clip.rotation(clip,frames[j],wrist)
            for _,point in ipairs({'upper','lower'}) do
                local name=side..'_'..range[point]
                if not clip.inverse[name] or
                    math.abs(Q.angle(hand,Clip.rotation(clip,frames[j],name))-expected[point])>.05 then return false end
            end
        end
    end
    return true
end

function M.identify(clip,profile,step)
    if clip.hand_contacts or clip.fps~=30 or not clip.arm_geometry or not clip.hand_geometry then return end
    local found={}
    for _,range in ipairs(profile.ranges) do
        local spec=range.match
        if spec then
            for i=1+spec.beforeFrames,#clip.frames-spec.afterFrames do
                if step then step(i) end
                local t=clip.frames[i].time
                local delta=t-range.shoulderAnchor.time
                if range.enter+delta>=0 and range.leave+delta<=clip.duration and matches(clip,i,range) then
                    local shifted={}
                    for k,v in pairs(range) do shifted[k]=v end
                    for _,k in ipairs({'enter','holdFrom','holdTo','leave'}) do shifted[k]=range[k]+delta end
                    shifted.shoulderAnchor={time=t,offset=range.shoulderAnchor.offset}
                    found[#found+1]=shifted
                end
            end
        end
    end
    if #found==0 then return end
    table.sort(found,function(a,b)return a.enter<b.enter end)
    for i=2,#found do
        if found[i].enter<found[i-1].leave then return end
    end
    return {version=1,ranges=found}
end

-- Keep an entire finger on its authored track if any joint moves during the gesture.
local function static_curls(plan,clip,range)
    local curls={}
    for name,tip in pairs(plan.tips) do
        local still=true
        for _,frame in ipairs(clip.frames) do
            if frame.time>range.leave then break end
            if frame.time>=range.enter then
                local parent=name:sub(1,2)..'Hand'
                for _,joint in ipairs(tip.links) do
                    if plan.fingers[joint] then
                        local local_q=Q.mul(Q.inverse(Clip.world(clip,parent,frame)),Clip.world(clip,joint,frame))
                        if Q.angle(local_q,plan.fingers[joint].base)>.05 then still=false;break end
                        parent=joint
                    end
                end
                if not still then break end
            end
        end
        if still then
            local angles=name:find('Thumb',1,true) and range.shape.thumb or range.shape.fingers
            for i=1,3 do
                local key=name:sub(1,-2)..i
                if plan.fingers[key] and angles[i]~=0 then
                    local axis=plan.fingers[key].flex
                    local a=-math.rad(angles[i])*.5
                    local q=scale(axis,math.sin(a))
                    q.w=math.cos(a)
                    curls[key]=q
                end
            end
        end
    end
    return curls
end

local function shape(plan,range,pose,weight)
    local curls=plan.curls[range]
    if not curls then return end
    for key,q in pairs(curls) do pose[key]=Q.mul(pose[key],Q.slerp(identity,q,weight)) end
end

local calibrate_center
function M.bind(clip,channels,arms,lookup,target_tips)
    local geometry=clip.hand_geometry
    if not geometry or geometry.version~=1 or not arms then return nil end
    local active={}
    for _,c in ipairs(channels) do active[c.name]=c end
    local reference=Clip.sample(clip,0,channels)
    local joints={}
    local function collect(name,wrist)
        if name==wrist or joints[name] then return end
        joints[name]=assert(active[name] and lookup(name),name)
        collect(joints[name].parent,wrist)
    end
    local plan={arms=arms,joints=joints,fingers={},tips={},centers={},curls={},measured=target_tips~=nil}
    for name,source in pairs(geometry.joints) do
        local side=name:sub(1,1)
        local wrist=arms[side].wrist
        if active[name] and reference[name] then
            collect(name,wrist)
            local rest=identity
            local links=chain(joints,wrist,name)
            for _,part in ipairs(links) do rest=Q.mul(rest,joints[part].q) end
            local joint=joints[name]
            local tip=name:sub(-1)=='3'
            local next_name=not tip and name:sub(1,-2)..(tonumber(name:sub(-1))+1)
            local next_joint=next_name and lookup(next_name)
            local local_axis=tip and Q.rotate(Q.inverse(joint.q),joint.p) or (next_joint and next_joint.p)
            if local_axis then
                local normal=Q.rotate(Q.inverse(rest),Q.rotate(Q.inverse(arms[side].hand_basis),y))
                local source_basis=assert(Q.align(x,y,vec(source.axis),vec(source.normal)))
                local target_basis=assert(Q.align(x,y,local_axis,normal))
                plan.fingers[name]={base=reference[name],map=Q.mul(target_basis,Q.inverse(source_basis)),
                    flex=Q.rotate(target_basis,z)}
                if tip then
                    -- Unmeasured fingertips extend the hunter's preceding segment.
                    local point=target_tips and target_tips[name]
                    local ratio=name:find('Thumb',1,true) and .9 or 1
                    plan.tips[name]={links=links,offset=point and vec(point) or scale(local_axis,ratio)}
                end
            end
        end
    end
    local contacts=clip.hand_contacts
    if contacts and contacts.version==1 then
        for _,range in ipairs(contacts.ranges) do
            assert(range.enter<range.holdFrom and range.holdFrom<=range.holdTo and range.holdTo<range.leave
                and range.leave<=clip.duration,'Invalid hand contact times')
            if range.transitionDepth then
                assert(type(range.transitionDepth.enter)=='number' and type(range.transitionDepth.leave)=='number',
                    'Invalid hand transition depth')
            end
            for _,side in ipairs(sides) do
                assert(plan.tips[side..'_'..range.upper] and plan.tips[side..'_'..range.lower],
                    'Missing annotated fingertip')
            end
            if range.shape then plan.curls[range]=static_curls(plan,clip,range) end
            if range.shoulderAnchor then
                plan.centers[range]=calibrate_center(plan,clip,channels,range)
            end
        end
        plan.ranges=contacts.ranges
    end
    return plan
end

local function tip(plan,name,pose,wrist)
    local record=plan.tips[name]
    local p,q=wrist.p,wrist.q
    for _,part in ipairs(record.links) do
        p=Q.add(p,Q.rotate(q,plan.joints[part].p))
        q=Q.mul(q,pose[part] or identity)
    end
    return Q.add(p,Q.rotate(q,record.offset))
end

local function measure(plan,pose,chest,range)
    local hands={}
    for _,side in ipairs(sides) do
        local frame=Arms.hand_frame(plan.arms,side,pose,chest)
        local upper=tip(plan,side..'_'..range.upper,pose,frame.wrist)
        local lower=tip(plan,side..'_'..range.lower,pose,frame.wrist)
        hands[side]={frame=frame,center=middle(upper,lower),direction=Q.sub(upper,lower)}
    end
    return hands,middle(hands.L.center,hands.R.center)
end

local function fingers(plan,pose)
    for name,cal in pairs(plan.fingers) do
        local delta=Q.mul(Q.inverse(cal.base),pose[name])
        if Q.angle(identity,delta)>1e-5 then
            pose[name]=Q.mul(cal.base,Q.mul(Q.mul(cal.map,delta),Q.inverse(cal.map)))
        end
    end
end

-- Apply one chest-local correction to the moving gesture, not a stationary target.
calibrate_center=function(plan,clip,channels,range)
    local anchor=range.shoulderAnchor
    assert(anchor.time>=range.holdFrom and anchor.time<=range.holdTo,'Anchor outside hand contact')
    local pose,_,i,world,f=Clip.sample(clip,anchor.time,channels)
    Arms.apply(plan.arms,pose,world,clip.frames[i].arms,clip.frames[math.min(i+1,#clip.frames)].arms,f)
    fingers(plan,pose)
    shape(plan,range,pose,1)
    local chest=world[plan.arms.chest]
    local hands,center=measure(plan,pose,chest,range)
    local shoulders=middle(hands.L.frame.shoulder.p,hands.R.frame.shoulder.p)
    local current=Q.rotate(Q.inverse(chest),Q.sub(center,shoulders))
    return Q.sub(scale(vec(anchor.offset),plan.arms.arm_length),current)
end

local function contact(plan,pose,chest,range,weight,depth)
    local axis=Q.rotate(chest,vec(range.chestDirection))
    local across=Q.rotate(chest,x)
    local clearance=Q.rotate(chest,scale(z,depth*.5))
    local hands,center=measure(plan,pose,chest,range)
    local shift=plan.centers[range] or scale(y,range.centerLift or 0)
    center=Q.add(center,Q.rotate(chest,shift))
    for _,side in ipairs(sides) do
        local hand=hands[side]
        local gap=range.shape and plan.measured and range.shape.surfaceGap or range.tipGap
        local turn=IK.rotation_between(hand.direction,axis)
        if turn then
            local degrees=Q.angle(identity,turn)
            turn=Q.slerp(identity,turn,math.min(1,range.maxPalmTurn/math.max(1e-6,degrees)))
            local target=Q.add(center,scale(across,gap*(side=='L' and .5 or -.5)))
            local wrist=hand.frame.wrist
            local delta=Q.sub(Q.sub(target,Q.rotate(turn,Q.sub(hand.center,wrist.p))),wrist.p)
            local travel=Q.distance(delta,zero)
            local displacement=scale(delta,weight*math.min(1,range.maxWristTravel/math.max(1e-6,travel)))
            displacement=Q.add(displacement,scale(clearance,side=='L' and 1 or -1))
            local limit=math.min(1,range.maxWristTravel/math.max(1e-6,Q.distance(displacement,zero)))
            local goal=Q.add(wrist.p,scale(displacement,limit))
            Arms.place_hand(plan.arms,side,pose,hand.frame,goal,Q.mul(Q.slerp(identity,turn,weight),wrist.q))
        end
    end
end

function M.apply(plan,pose,world,time)
    fingers(plan,pose)
    for _,range in ipairs(plan.ranges or {}) do
        if time>range.enter and time<range.leave then
            local entry=(time-range.enter)/(range.holdFrom-range.enter)
            local exit=(range.leave-time)/(range.leave-range.holdTo)
            local t=math.min(entry,exit)
            local weight=smooth(t)
            local pose_weight,depth=weight,0
            if range.transitionDepth then
                -- Separate the hands before blending across each other. Close the depth gap
                -- only after both hands have reached their contact orientation and position.
                local travel=entry<exit and range.transitionDepth.enter or range.transitionDepth.leave
                depth=travel*smooth((t-.34)/.22)*smooth((1-t)/.07)
                pose_weight=smooth((t-.27)/.66)
            end
            if pose_weight>0 or depth~=0 then
                shape(plan,range,pose,pose_weight)
                contact(plan,pose,world[plan.arms.chest],range,pose_weight,depth)
            end
            return weight,range.label
        end
    end
    return 0
end

return M
