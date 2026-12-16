-- Find sustained facing palms in source space. All corrections are computed
-- from the current pose so a seek gives the same result as normal playback.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Clip=require('WildsDanceStudio.implementer_clip')
local Arms=require('WildsDanceStudio.arm_retarget')
local IK=require('WildsDanceStudio.leg_ik')
local M={}
local down={x=0,y=-1,z=0}
local zero={x=0,y=0,z=0}
local function scale(v,n)return {x=v.x*n,y=v.y*n,z=v.z*n}end
local function dot(a,b)return a.x*b.x+a.y*b.y+a.z*b.z end
local function length(v)return math.sqrt(dot(v,v))end
local function unit(v)return scale(v,1/math.max(.00001,length(v)))end
local function smooth(v)
    v=math.min(1,math.max(0,v))
    return v*v*(3-2*v)
end

local function source(clip,frame,inv,arm,side)
    local w=frame.arms[side].wrist
    local q=Q.mul(inv,Q.mul(Clip.world(clip,arm.wrist,frame),arm.palm_basis))
    local finger=Q.rotate(q,arm.source_palm)
    return Q.add({x=w[1],y=w[2],z=w[3]},scale(finger,.72)),Q.rotate(q,down),unit(finger)
end

local function facing(clip,frame,arms)
    local l,r=frame.arms.L.wrist,frame.arms.R.wrist
    if l[1]-r[1]<.05*arms.source_span or l[1]-r[1]>.45*arms.source_span then return false end
    local inv=Q.inverse(Clip.world(clip,arms.chest,frame))
    local a,n,f=source(clip,frame,inv,arms.L,'L')
    local b,m,g=source(clip,frame,inv,arms.R,'R')
    local delta=Q.sub(a,b)
    if length(delta)>.125*arms.L.reach or dot(n,m)>-.83 or dot(f,g)<.78 then return false end
    local axis=unit(delta)
    return dot(axis,n)<-.42 and dot(axis,m)>.42
end

function M.bind(clip,arms,lookup,hands,waist)
    local ranges=clip.hand_contacts and clip.hand_contacts.ranges
    if ranges and #ranges==0 then return end
    local weights,opening={},{}
    local first
    for i=1,#clip.frames+1 do
        local frame=clip.frames[i]
        if frame and facing(clip,frame,arms) then first=first or i
        elseif first then
            if i-first>=4 then
                for k=first,i-1 do weights[k]=math.min(1,(k-first+1)/3,(i-k)/3) end
                for k=math.max(1,first-4),math.min(#clip.frames,i+3) do
                    opening[k]=math.max(opening[k] or 0,math.min(1,(k-first+5)/8,(i+4-k)/8))
                end
            end
            first=nil
        end
    end
    local relaxed={}
    -- A fixed first-pose curl can put both sets of fingers through the other
    -- palm. Only open fingers whose local rotations stay static at contact.
    if hands and next(weights) then
        for name,node in pairs(hands.fingers) do
            local parent=hands.joints[name].parent
            while not clip.inverse[parent] and hands.joints[parent] do parent=hands.joints[parent].parent end
            if clip.inverse[parent] then
                relaxed[name]=hands.joints[name].q
                for k in pairs(opening) do
                    local frame=clip.frames[k]
                    local q=Q.mul(Q.inverse(Clip.world(clip,parent,frame)),Clip.world(clip,name,frame))
                    if Q.angle(node.base,q)>.05 then relaxed[name]=nil;break end
                end
            end
        end
    end
    local chain={}
    local key='Head'
    while key and key~=arms.chest do
        local node=lookup(key)
        if not node then break end
        table.insert(chain,1,{name=key,p=node.p,q=node.q})
        key=node.parent
    end
    return {arms=arms,weights=weights,opening=opening,chain=key==arms.chest and chain or nil,
        ranges=ranges,frames=clip.frames,relaxed=relaxed,waist=waist,
        chest_offset=arms.chest=='Spine_2' and lookup('Spine_2').p or zero}
end

local function palm(arms,side,pose,chest)
    local frame=Arms.hand_frame(arms,side,pose,chest)
    local arm,wrist=arms[side],frame.wrist
    frame.offset=Q.rotate(wrist.q,scale(arm.target_palm,.72))
    frame.center=Q.add(wrist.p,frame.offset)
    frame.normal=Q.rotate(Q.mul(wrist.q,Q.inverse(arm.hand_basis)),down)
    frame.thickness=length(arm.target_palm)*.15
    return frame
end

-- In Spine_1 space the fitted waist is an ellipse. Only push out a resting
-- palm on its own side. Leave the moving skirt and the upper ribs alone.
local function waist_contact(plan,hand,side,spine,span)
    if not spine then return end
    local p=Q.add(Q.rotate(Q.inverse(spine),hand.center),plan.chest_offset)
    local edge=smooth((.09-math.abs(p.y+.02))/.035)*smooth(((side=='L' and p.x or -p.x)-.05)/.04)
    if edge==0 then return end
    local cloth=plan.waist
    local x=cloth and cloth.widthRadius or .56*span
    local z=cloth and cloth.depthRadius or .39*span
    local dz=p.z-(cloth and cloth.centerZ or .07*span)
    local radius=math.sqrt((p.x/x)^2+(dz/z)^2)
    local depth=math.sqrt(p.x*p.x+dz*dz)*(1/radius-1)+hand.thickness
    if depth<=0 then return end
    local normal=Q.rotate(spine,unit({x=p.x/(x*x),y=0,z=dz/(z*z)}))
    return normal,math.min(cloth and .042 or .018,depth)*edge
end

local function move(arms,side,pose,frame,v,turn)
    local q=frame.wrist.q
    if turn then
        q=Q.mul(turn,q)
        v=Q.add(v,Q.sub(frame.offset,Q.rotate(turn,frame.offset)))
    end
    local d=length(v)
    if d<.00001 then return end
    local goal=Q.add(frame.wrist.p,scale(v,math.min(1,.045/d)))
    Arms.place_hand(arms,side,pose,frame,goal,q)
end

function M.apply(plan,pose,world,time,i,f)
    for _,range in ipairs(plan.ranges or {}) do
        if time>=range.enter-.1 and time<=range.leave+.1 then return end
    end
    local arms=plan.arms
    local chest=world[arms.chest]
    local a,b=palm(arms,'L',pose,chest),palm(arms,'R',pose,chest)
    local axis=Q.rotate(chest,{x=1,y=0,z=0})
    local guard=smooth(dot(Q.sub(a.wrist.p,b.wrist.p),axis)/.035)
    if guard==0 then return end
    local open=smooth((plan.opening[i] or 0)*(1-f)+(plan.opening[i+1] or 0)*f)*guard
    if open>0 then
        for name,q in pairs(plan.relaxed) do
            local weight=name:find('Thumb',1,true) and .58 or .94
            pose[name]=Q.slerp(pose[name],q,open*weight)
        end
    end
    local amount=smooth((plan.weights[i] or 0)*(1-f)+(plan.weights[i+1] or 0)*f)*guard
    if amount>0 then
        local normal=unit(Q.sub(b.normal,a.normal))
        local delta=Q.sub(a.center,b.center)
        local adjust=scale(Q.sub(scale(normal,a.thickness+b.thickness),delta),.5*amount)
        local function turn(n)
            local q=IK.rotation_between(n,normal)
            return q and Q.slerp({w=1,x=0,y=0,z=0},q,amount)
        end
        move(arms,'L',pose,a,adjust,turn(scale(a.normal,-1)))
        move(arms,'R',pose,b,scale(adjust,-1),turn(b.normal))
        return 'Palms',amount
    end
    -- Conservative inner volumes only push out penetrations. They never pull a
    -- passing hand toward the head or chest, or attempt to fit the clothing.
    local span=Q.distance(a.shoulder.p,b.shoulder.p)
    local torso=Q.add(scale(Q.add(a.shoulder.p,b.shoulder.p),.5),Q.rotate(chest,{x=0,y=-.40*span,z=.08*span}))
    local head
    if plan.chain then
        local p,q=zero,chest
        for _,node in ipairs(plan.chain) do
            p=Q.add(p,Q.rotate(q,node.p))
            q=world[node.name] or Q.mul(q,pose[node.name] or node.q)
        end
        head=Q.add(p,Q.rotate(q,{x=0,y=.29*span,z=.16*span}))
    end
    local label
    local function separate(hand,side)
        local origin,radius,kind=torso,.46*span,'Torso'
        if head and Q.distance(hand.center,head)<Q.distance(hand.center,torso) then
            origin,radius,kind=head,.41*span,'Face'
        end
        local ray=Q.sub(hand.center,origin)
        local depth=radius+hand.thickness-length(ray)
        local normal,travel=waist_contact(plan,hand,side,world.Spine_1,span)
        if normal then kind='Waist'
        elseif depth>0 then normal,travel=unit(ray),math.min(depth,.018)
        else return end
        -- Reject fast passes. Use the neighbouring source samples, including
        -- during paused seeks when no previous rendered pose is available.
        local function steady(k)
            local a=plan.frames[math.max(1,k-2)].arms[side].wrist
            local b=plan.frames[math.min(#plan.frames,k+2)].arms[side].wrist
            local d=math.sqrt((a[1]-b[1])^2+(a[2]-b[2])^2+(a[3]-b[3])^2)
            return smooth((.08-d)/.05)
        end
        local stability=steady(i)*(1-f)+steady(i+1)*f
        local strength=guard*stability*smooth((.2-dot(normal,hand.normal))/.55)
        if strength*travel>.0001 then
            move(arms,side,pose,hand,scale(normal,travel*strength))
            label=kind
        end
    end
    separate(a,'L')
    separate(b,'R')
    return label
end
return M
