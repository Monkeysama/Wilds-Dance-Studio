-- The stage is in unscaled model space. Only the render pass borrows the live pose.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Clip=require('WildsDanceStudio.implementer_clip')
local Feet=require('WildsDanceStudio.foot_plant')
local Rig=require('WildsDanceStudio.implementer_rig')
local Terrain=require('WildsDanceStudio.foot_terrain_probe')
local M={}
local sides={'L_','R_'}
local zero={x=0,y=0,z=0}
local identity={w=1,x=0,y=0,z=0}
local function scale(v,s)return {x=v.x*s,y=v.y*s,z=v.z*s} end
local function pitch(deg)
    local a=math.rad(deg)/2
    return {w=math.cos(a),x=math.sin(a),y=0,z=0}
end
local function yaw(q)return Q.quat({w=q.w,x=0,y=q.y,z=0}) or identity end
local function relative(a,b)return Q.mul(Q.inverse(a),b) end
local function percentile(a,p)
    table.sort(a)
    return a[1+math.floor((#a-1)*p)]
end

local Skeleton=require('WildsDanceStudio.monster_skeleton')
local VirtualMotion=require('WildsDanceStudio.virtual_motion')
local Inertia=require('WildsDanceStudio.virtual_inertia')

function M.classify(xf)
    local shape=Skeleton.read(xf)
    return shape and shape.family
end

-- VMD provides absolute IK handles. Exports without them need an ankle
-- reconstructed from the two source bone directions before locking support.
local function steps(clip,key,high)
    local levels,track={},{}
    for i,frame in ipairs(clip.frames) do
        local p=frame.bones.Hip.wpos
        local ik=frame.bones[key..'Foot'].ik
        local goal
        if ik then goal={x=ik[1],y=ik[2],z=ik[3]}
        else
            local function direction(name,v)return Q.rotate(Clip.world(clip,name,frame),scale(v,high)) end
            local thigh=direction('Hip',{x=key=='L_' and .1 or -.1,y=-.1,z=0})
            local shin=direction(key..'Thigh',{x=0,y=-.44,z=0})
            local foot=direction(key..'Shin',{x=0,y=-.39,z=0})
            goal=Q.add({x=clip.origin[1]-p[1],y=p[2],z=p[3]-clip.origin[3]},Q.add(thigh,Q.add(shin,foot)))
        end
        levels[i]=goal.y
        track[i]={goal=goal,ankle=goal,dx=0,dz=0,ik=ik~=nil}
    end
    local floor=percentile(levels,.05)
    for _,r in ipairs(track) do
        r.lift=math.max(0,r.goal.y-floor-.012)
    end
    return track
end

local function support(plan,clip,high)
    local left,right=plan.L_.track,plan.R_.track
    for i,frame in ipairs(clip.frames) do
        local l,r=left[i],right[i]
        -- Without IK, a bent first pose can put the entire standing section
        -- above the low percentile. Only carry common lift on an upward jump.
        if not l.ik and not r.ik then
            local jump=math.max(0,frame.bones.Hip.wpos[2]-high-.02)
            local excess=math.max(0,math.min(l.lift,r.lift)-jump)
            l.lift,r.lift=l.lift-excess,r.lift-excess
        end
        l.weight=l.lift<.025 and 1 or 0
        r.weight=r.lift<.025 and 1 or 0
    end
    Feet.anchors(left,clip.fps)
    Feet.anchors(right,clip.fps)
end

local function length(v)return Q.distance(zero,v) end

local function hind_length(base,k)
    return length(Q.add(base[k..'LegU1'] or zero,base[k..'LegL0']))+length(base[k..'Foot0'])
end

local function geometry(plan)
    local b=plan.base
    local h=b.Hip.y
    if plan.tiny then
        local extent=length(b.Head)+(b.Chest and length(b.Chest) or 0)
        for i=0,(plan.spines or 0)-1 do extent=extent+length(b['Spine'..i]) end
        plan.radius=math.max(2*h,extent,length(b[plan.tail])+(plan.nextTail and length(b[plan.nextTail]) or 0))
    elseif plan.multi then
        plan.radius=h+length(b.Head)
    elseif plan.front then
        if plan.split or b.L_MiddleF1.y < -math.abs(b.L_MiddleF1.z) then h=h*1.25 end
        if not plan.split then
            -- Some long bodies animate spine translations along a curve.
            -- Straighten by measured segment length for the two IK frames.
            plan.positions={}
            plan.span=0
            for i=0,plan.spines do
                local key=i==plan.spines and 'Chest' or 'Spine'..i
                local len=length(b[key])
                plan.positions[key]={x=0,y=0,z=len}
                plan.span=plan.span+len
            end
        end
        plan.radius=plan.span*.5+plan.reach+h*.4
    else
        -- Limb offsets can differ from the base rig even for identical parent chains.
        local leg=hind_length(b,'L_')+length(b.L_Foot1)
        if plan.runner then h=.82*leg
        else h=h*leg/(hind_length(plan.bind,'L_')+length(plan.bind.L_Foot1)) end
        plan.radius=h+plan.reach
        if plan.wing then
            local span=length(b.L_WingU0)+length(b.L_WingU1)+length(b.L_WingL0)+length(b.L_HandW0)
            plan.radius=math.max(plan.radius,span*1.65)
        end
    end
    plan.height=h
    plan.unit=h/2
    -- Scale paw clearance with the distal segment, including live retargeting.
    if not plan.tiny and not plan.multi then
        if plan.front then plan.pad=plan.split and .12*h/(2.07*1.25) or .05*h
        elseif plan.wing then plan.pad=.34*length(b.L_Foot2)
        else plan.pad=.10*length(b.L_Foot2)/(plan.runner and .215 or .191) end
    end
end

function M.bind(xf,clip,row,browser)
    local plan
    if row.virtual and row.asset.motion then plan=VirtualMotion.bind(xf,row.asset,clip)
    else plan=assert(Skeleton.read(xf,true),'Unsupported monster skeleton') end
    assert(not row.family or plan.family==row.family,'Skeleton changed')
    plan.monster,plan.bias=true,0
    plan.tiny=plan.tiny or plan.family=='Lizard' or plan.family=='Segmented'
    plan.multi=plan.family=='Multi-legged'
    plan.runner=plan.family=='Biped'
    plan.wing=plan.family=='Winged'
    if plan.family=='Quadruped' then plan.front={} end
    plan.contacts=plan.supports or {}
    local base=plan.base
    local g={id=xf:get_address(),scale=xf:call('get_Scale').y}
    plan.ground=g
    local heights={}
    for i,frame in ipairs(clip.frames) do heights[i]=frame.bones.Hip.wpos[2] end
    local high=percentile(heights,.9)
    if high<.3 then high=.86 end
    plan.start=clip.origin[2]-high
    if not plan.simple then geometry(plan) end
    if row.virtual then
        plan.virtual,plan.frames=true,clip.frames
        plan.radius=math.max(plan.radius,row.asset.span*.52)
    end
    if plan.family=='Segmented' and browser then
        -- A short central chain may carry a much larger shell or coat.
        local mesh=browser:call('get_Mesh')
        local box=mesh and mesh:call('get_WorldAABB')
        if box then
            local span=Q.sub(box.maxpos,box.minpos)
            plan.radius=math.max(plan.radius,.5*math.max(span.x,span.y,span.z)/g.scale)
        end
    end
    plan.ratio=plan.height/high
    if plan.front or plan.multi or plan.supports and #plan.supports==4 then
        plan.turn=yaw(Clip.world(clip,'Hip',clip.frames[1]))
    end
    local tracks={}
    local function use(name,key)
        key=key or name
        assert(clip.inverse[key],'Missing motion track: '..key)
        tracks[#tracks+1]={name=name,key=key}
    end
    use('Hip');use('Head')
    if plan.runner or plan.family=='Primate' then use('Spine',clip.inverse.Spine_0 and 'Spine_0' or 'spine_0') end
    if not plan.multi then use('Chest',clip.inverse.Spine_2 and 'Spine_2' or clip.inverse.Spine_1 and 'Spine_1' or 'spine_1') end
    for _,k in ipairs(sides) do
        if plan.family=='Segmented' then break end
        use(k..'UpperArm');use(k..'Thigh')
        if plan.supports then
            plan[k]={track=steps(clip,k,high)}
        elseif not plan.tiny and not plan.simple then
            use(k..'Shin');use(k..'Foot')
            local leg={track=steps(clip,k,high),floor=0}
            plan[k]=leg
            if not plan.multi then
                leg.tip=k..(base[k..'MiddleF2'] and 'MiddleF2' or 'MiddleF1')
                plan.contacts[#plan.contacts+1]=leg
                if plan.front then
                    local front={tip=k..(base[k..'MiddleH2'] and 'MiddleH2' or 'MiddleH1'),floor=0}
                    plan.front[k]=front
                    plan.contacts[#plan.contacts+1]=front
                else
                    use(k..'Forearm')
                    if not plan.wing then use(k..'Hand') end
                    leg.upper=Q.add(base[k..'LegU1'] or zero,base[k..'LegL0'])
                    leg.lower=base[k..'Foot0']
                    leg.reach=hind_length(base,k)
                end
            end
        end
    end
    if plan.supports or not plan.tiny and not plan.simple then support(plan,clip,high) end
    if plan.supports then VirtualMotion.prepare_feet(plan,clip) end
    if row.virtual then Inertia.bind(plan,xf,clip) end
    return {id=g.id,target=Rig.target(xf),channels=plan.channels,motion={},mapped=#tracks,tracks=tracks,monster=true},plan
end

local function lizard(plan,p,w,at)
    local turn=yaw(w.Hip)
    p.Hip=Q.slerp(turn,w.Hip,.24)
    local chest=Q.mul(Q.slerp(turn,w.Chest,.38),pitch(-18))
    if plan.family=='Segmented' then
        local bend=Q.slerp(identity,relative(p.Hip,chest),1/plan.spines)
        for i=0,plan.spines-1 do p['Spine'..i]=bend end
        p.Head=Q.slerp(identity,relative(chest,w.Head),.65)
        p[plan.tail]=Q.slerp(identity,relative(chest,turn),.6)
        if plan.nextTail then p[plan.nextTail]=plan.rest[plan.nextTail] end
        at.y=math.max(plan.height,at.y)
        return
    end
    p.Spine=Q.slerp(identity,relative(p.Hip,chest),.5)
    p.Chest=p.Spine
    p.Head=Q.slerp(identity,relative(chest,w.Head),.65)
    p[plan.tail]=Q.slerp(identity,relative(p.Hip,turn),.8)
    p[plan.nextTail]=Q.slerp(identity,relative(chest,turn),.35)
    for _,k in ipairs(sides) do
        local sign=k=='L_' and 1 or -1
        local arm=Q.rotate(relative(chest,w[k..'UpperArm']),{x=sign,y=0,z=0})
        p[k..'ArmU0']=IK.rotation_between({x=sign,y=0,z=0},{x=sign,y=arm.y,z=arm.z})
        p[k..'LegU0']=Q.slerp(identity,relative(p.Hip,w[k..'Thigh']),.65)
    end
    at.y=math.max(plan.height*.8,at.y)
end

local function legs(plan,p,w,at,i,f)
    local base=plan.base
    local turn=yaw(w.Hip)
    p.Hip=Q.slerp(turn,w.Hip,.45)
    -- Center the two hip sockets above the stage pivot.
    local mid=scale(Q.add(base.L_LegU0,base.R_LegU0),.5)
    local shift=Q.rotate(p.Hip,mid)
    at.x,at.z=at.x-shift.x,at.z-shift.z
    local floor=0
    for _,k in ipairs(sides) do
        local leg=plan[k]
        local a,b=leg.track[i],leg.track[i+1] or leg.track[i]
        local function blend(x,y)return (x+(y-x)*f)*plan.ratio end
        local socket=Q.add(at,Q.rotate(p.Hip,base[k..'LegU0']))
        local foot=Q.slerp(turn,yaw(w[k..'Foot']),.6)
        local hock=Q.mul(foot,pitch(12))
        local pad=Q.mul(foot,pitch(plan.wing and -58 or -40))
        local down=Q.add(Q.rotate(hock,base[k..'Foot1']),Q.rotate(pad,base[k..'Foot2']))
        local toes=foot
        if base[k..'MiddleF1'].y<0 and math.abs(base[k..'MiddleF1'].y)>math.abs(base[k..'MiddleF1'].z) then
            toes=Q.mul(foot,pitch(-90))
        end
        local tip=Q.add(base[k..'MiddleF0'],Q.add(base[k..'MiddleF1'],base[k..'MiddleF2'] or zero))
        local tipOffset=Q.rotate(toes,tip)
        local target={x=blend(a.goal.x+a.dx,b.goal.x+b.dx),z=blend(a.goal.z+a.dz,b.goal.z+b.dz),
            y=leg.floor+blend(a.lift,b.lift)+plan.pad-tipOffset.y}
        leg.contact=target
        leg.lift=target.y+tipOffset.y-leg.floor-plan.pad
        local goal=Q.sub(target,down)
        -- Leave knee flexion at extension and keep a raised foot below its socket.
        local dx,dz=goal.x-socket.x,goal.z-socket.z
        local factor=math.min(1,.78*leg.reach/math.max(.001,math.sqrt(dx*dx+dz*dz)))
        goal.x,goal.z=socket.x+dx*factor,socket.z+dz*factor
        local dy=math.sqrt((leg.reach*.98)^2-(dx*dx+dz*dz)*factor^2)
        local offset=socket.y-at.y
        at.y=math.min(at.y,goal.y+dy-offset)
        floor=math.max(floor,leg.floor+plan.pad-tipOffset.y-down.y+math.abs(leg.upper.y-leg.lower.y)+.04*plan.unit-offset)
        leg.goal,leg.hock,leg.pad,leg.foot=goal,hock,pad,toes
    end
    at.y=math.max(floor,at.y)
    for _,k in ipairs(sides) do
        local leg=plan[k]
        local hip=Q.add(at,Q.rotate(p.Hip,base[k..'LegU0']))
        local knee=Q.add(hip,leg.upper)
        local ankle=Q.add(knee,leg.lower)
        leg.goal.y=math.min(leg.goal.y,hip.y-math.abs(leg.upper.y-leg.lower.y)-.03*plan.unit)
        local pole=Q.add(hip,Q.rotate(turn,{x=k=='L_' and .22 or -.22,y=0,z=1}))
        local solution=assert(IK.solve(hip,knee,ankle,leg.goal,pole))
        local r=assert(IK.rotations(hip,knee,ankle,solution,p.Hip,turn,turn))
        p[k..'LegU0'],p[k..'LegU1'],p[k..'LegL0']=r.thigh_local,identity,r.knee_local
        p[k..'Foot0']=relative(r.knee_world,leg.hock)
        p[k..'Foot1']=relative(leg.hock,leg.pad)
        p[k..'Foot2']=relative(leg.pad,leg.foot)
        for j=0,base[k..'MiddleF2'] and 2 or 1 do p[k..'MiddleF'..j]=identity end
    end
end

local function long_neck(p,chest,head,n,tilt)
    local previous=chest
    for i=0,n-1 do
        local t=(i+1)/(n+1)
        local q=Q.mul(Q.slerp(chest,head,t),pitch(tilt*math.sin(math.pi*t)))
        p['Neck'..i]=relative(previous,q)
        previous=q
    end
    p.Head=relative(previous,head)
end

local function shoulders(plan,p,k)
    local b=plan.base
    local joint=k..'Scapula'
    local offset,rotation=b[joint],plan.rest[joint]
    p[joint]=rotation
    local sub=k..'Scapula_sub'
    if b[sub] then
        p[sub]=plan.rest[sub]
        offset=Q.add(b[sub],Q.rotate(p[sub],offset))
        rotation=Q.mul(p[sub],rotation)
    end
    return Q.add(offset,Q.rotate(rotation,b[k..'ArmU0'])),rotation
end

local function upright(plan,p,w)
    local spine=Q.mul(w.Spine,pitch(plan.runner and -32 or -54))
    local chest=Q.mul(w.Chest,pitch(plan.runner and -38 or -67))
    p.Spine0=relative(p.Hip,spine)
    for i=1,plan.spines-1 do p['Spine'..i]=identity end
    p.Chest=relative(spine,chest)
    long_neck(p,chest,w.Head,plan.necks,plan.runner and -18 or 0)
    p[plan.tail]=relative(p.Hip,Q.mul(yaw(w.Hip),pitch(plan.runner and 0 or 16)))
    p[plan.nextTail]=pitch(plan.runner and 4 or -12)
    for _,k in ipairs(sides) do
        local _,shoulder=shoulders(plan,p,k)
        local axis=plan.runner and IK.rotation_between({x=0,y=-1,z=0},{x=k=='L_' and 1 or -1,y=0,z=0}) or identity
        local upper=Q.mul(w[k..'UpperArm'],axis)
        local lower=Q.mul(w[k..'Forearm'],axis)
        p[k..'ArmU0']=relative(Q.mul(chest,shoulder),upper)
        if plan.base[k..'ArmU1'] then p[k..'ArmU1']=identity end
        p[k..'ArmL0']=relative(upper,lower)
        p[k..'Hand0']=relative(lower,Q.mul(w[k..'Hand'],axis))
        p[k..'Hand1']=identity
    end
end

-- Large appendages follow arm elevation, keeping the wing's own fold and
-- membrane axes. A full wrist twist would roll the entire wing through the body.
local function roll(deg)
    local a=math.rad(deg)*.5
    return {w=math.cos(a),x=0,y=0,z=math.sin(a)}
end
local forward={x=0,y=0,z=1}
local downAxis={x=0,y=-1,z=0}
local function lean(q,amount)
    local dir=Q.rotate(q,forward)
    return IK.rotation_between(forward,{x=dir.x*amount,y=dir.y*amount,z=1})
end
local function winged(plan,p,w)
    local turn=yaw(w.Hip)
    local chest=Q.mul(Q.mul(turn,lean(relative(turn,w.Chest),.65)),pitch(-22))
    local bend=Q.slerp(identity,relative(p.Hip,chest),1/(plan.spines+1))
    for i=0,plan.spines-1 do p['Spine'..i]=bend end
    p.Chest=bend
    long_neck(p,chest,Q.mul(turn,lean(relative(turn,w.Head),1.5)),plan.necks,-16)
    p[plan.tail]=relative(p.Hip,Q.mul(turn,pitch(8)))
    p[plan.nextTail]=plan.rest[plan.nextTail]
    for _,k in ipairs(sides) do
        local sign=k=='L_' and 1 or -1
        local axis={x=sign,y=0,z=0}
        local arm=Q.rotate(relative(turn,w[k..'UpperArm']),axis)
        local fore=Q.rotate(relative(turn,w[k..'Forearm']),axis)
        p[k..'ScapulaW']=relative(chest,turn)
        p[k..'WingU0']=Q.mul(roll(sign*(20+24*arm.y)),plan.rest[k..'WingU0'])
        p[k..'WingU1']=plan.rest[k..'WingU1']
        p[k..'WingL0']=Q.mul(roll(sign*14*fore.y),plan.rest[k..'WingL0'])
        p[k..'HandW0']=plan.rest[k..'HandW0']
    end
end

local function beat(plan,k,opposite,i,f)
    local track=plan[opposite and (k=='L_' and 'R_' or 'L_') or k].track
    local a,b=track[i],track[i+1] or track[i]
    local function blend(x,y)return (x+f*(y-x))*plan.ratio end
    return {x=blend(a.goal.x+a.dx,b.goal.x+b.dx),y=blend(a.lift,b.lift),z=blend(a.goal.z+a.dz,b.goal.z+b.dz)}
end

-- Reconstruct the distal chain from its offset axes. Some paws point
-- forward from the ankle, others turn forward at the second toe joint.
local function paw(plan,k,front)
    local b=plan.base
    local stem=front and 'Arm' or 'Leg'
    local foot=front and 'Hand' or 'Foot'
    local toe=front and 'MiddleH' or 'MiddleF'
    local part=front and plan.front[k] or plan[k]
    local down,rotation=zero,identity
    local prev=k..foot..'0'
    local function next_bone(name,angle)
        local v=b[name]
        local q=v.y < -math.abs(v.z) and pitch(-angle) or identity
        part.pose[prev]=relative(rotation,q)
        rotation=q
        prev=name
        down=Q.add(down,Q.rotate(q,v))
    end
    part.pose={}
    next_bone(k..foot..'1',0)
    if not front then next_bone(k..'Foot2',0) end
    next_bone(k..toe..'0',0)
    next_bone(k..toe..'1',50)
    if b[k..toe..'2'] then next_bone(k..toe..'2',78) end
    part.pose[prev]=identity
    part.drop=down
    part.upper=Q.add(b[k..stem..'U1'] or zero,b[k..stem..'L0'])
    part.lower=b[k..foot..'0']
end

-- Split carriers and a serial spine use the same two shoulder/hip frames.
-- Keep the long back centered and distribute the turn to the neck and tail.
local function quadruped(plan,p,w,at,i,f)
    local base,turn=plan.base,plan.turn
    local half=plan.span*.5
    local body=math.max(plan.height*.86,math.min(plan.height*1.08,at.y))
    local hip={x=0,y=body,z=0}
    at.y=0
    local rear=Q.add(at,Q.rotate(turn,{x=0,y=0,z=-half}))
    local frontOrigin=Q.add(at,Q.rotate(turn,{x=0,y=0,z=half}))
    local chest=lean(relative(turn,w.Chest),.28)
    p.Chest=chest
    if plan.split then
        local positions={Chest=hip,Hip=hip,root_1=frontOrigin,root_2=rear}
        p.root_1,p.root_2,p.Hip=turn,turn,identity
        for j=0,plan.spines-1 do
            local key='Spine'..j
            positions[key]=Q.add(frontOrigin,Q.rotate(turn,{x=0,y=body,z=base[key].z-base.root_1.z}))
            p[key]=turn
        end
        plan.positions=positions
    else
        p.Hip=turn
        plan.positions.Hip=Q.add(rear,hip)
        for j=0,plan.spines-1 do p['Spine'..j]=identity end
    end
    p[plan.tail],p[plan.nextTail]=Q.mul(lean(relative(turn,w.Hip),.23),pitch(10)),pitch(-5)
    long_neck(p,chest,lean(relative(turn,w.Head),1.8),plan.necks,-28)
    for _,k in ipairs(sides) do
        local shoulder,scapula=shoulders(plan,p,k)
        for _,front in ipairs({false,true}) do
            local joint=front and 'Arm' or 'Leg'
            local foot=front and 'Hand' or 'Foot'
            local part=front and plan.front[k] or plan[k]
            if not part.pose then paw(plan,k,front) end
            local up=k..joint..'U0'
            local socket=front and shoulder or base[up]
            local parent=front and Q.mul(chest,scapula) or identity
            local start=Q.add(hip,front and Q.rotate(chest,socket) or socket)
            local target=beat(plan,k,front,i,f)
            local step=Q.rotate(Q.inverse(turn),Q.sub(target,at))
            local arm=Q.rotate(relative(turn,w[k..'UpperArm']),{x=k=='L_' and 1 or -1,y=0,z=0})
            local room=start.y+part.drop.y-math.abs(length(part.upper)-length(part.lower))-.10*plan.height
            local lift=math.max(0,math.min(plan.height*.25,room-part.floor-plan.pad,target.y))
            local goal={x=socket.x+step.x,y=part.floor+plan.pad+lift,z=socket.z+step.z+(front and .45*lift*arm.z or 0)}
            local ankle=Q.sub(goal,part.drop)
            local delta=Q.sub(ankle,start)
            local reach=.98*(length(part.upper)+length(part.lower))
            local limit=math.sqrt(math.max(0,reach^2-delta.y^2))
            local factor=math.min(1,limit/math.max(.001,math.sqrt(delta.x^2+delta.z^2)))
            ankle.x,ankle.z=start.x+factor*delta.x,start.z+factor*delta.z
            part.contact=Q.add(front and frontOrigin or rear,Q.rotate(turn,Q.add(ankle,part.drop)))
            -- Carry the bend plane with the target ray. Projecting a fixed pole
            -- onto a nearly horizontal forelimb can flip the elbow in one frame.
            local swing=IK.rotation_between(downAxis,Q.sub(ankle,start))
            local knee=Q.add(start,Q.rotate(swing,part.upper))
            local endpos=Q.add(knee,Q.rotate(swing,part.lower))
            local pole=Q.add(start,Q.rotate(swing,{x=socket.x*.25,y=0,z=front and -1 or 1}))
            local sol=assert(IK.solve(start,knee,endpos,ankle,pole))
            local r=assert(IK.rotations(start,knee,endpos,sol,parent,swing,swing))
            p[up],p[k..joint..'L0']=r.thigh_local,r.knee_local
            if base[k..joint..'U1'] then p[k..joint..'U1']=identity end
            for name,q in pairs(part.pose) do p[name]=q end
            p[k..foot..'0']=Q.mul(Q.inverse(r.knee_world),part.pose[k..foot..'0'])
        end
    end
    return p,plan.positions.Hip
end

-- For a multi-legged bind pose keep the two inner links and the terminal
-- claw fan intact. Solve the two long middle links to each independent pad.
local function multi_links(plan)
    local b,r=plan.base,plan.rest
    for _,k in ipairs(sides) do
        for i=0,plan.pairs-1 do
            local key=k..'Multi'..i..'_Leg'
            local tip=k..'Multi0_MiddleF'..i
            local pos,rot=zero,identity
            local points,axes={},{}
            for j=0,5 do
                pos=Q.add(pos,Q.rotate(rot,b[key..j]))
                rot=Q.mul(rot,r[key..j])
                points[j],axes[j]=pos,rot
            end
            local contact=Q.add(pos,Q.rotate(rot,b[tip]))
            plan.contacts[#plan.contacts+1]={key=key,tip=tip,side=k,opposite=i%2==1,floor=0,
                start=points[2],bend=points[3],ankle=points[4],axes=axes,
                pad=contact,drop=Q.sub(contact,points[4])}
        end
    end
end

local function multi_pose(plan,p,w,at,i,f)
    if #plan.contacts==0 then multi_links(plan) end
    local r,turn=plan.rest,plan.turn
    p.Hip=turn
    p.Head=Q.mul(lean(relative(turn,w.Head),.85),r.Head)
    p[plan.tail],p[plan.nextTail]=Q.mul(lean(relative(turn,w.Hip),.45),r[plan.tail]),r[plan.nextTail]
    local h=plan.height
    at.y=math.max(h*.86,math.min(h*1.06,at.y))
    for _,leg in ipairs(plan.contacts) do
        local key=leg.key
        local step=beat(plan,leg.side,leg.opposite,i,f)
        local delta=Q.rotate(Q.inverse(turn),Q.sub(step,at))
        local target={x=leg.pad.x+math.max(-h*.08,math.min(h*.08,delta.x)),
            y=leg.floor+.035*h+math.min(.16*h,step.y)-at.y,
            z=leg.pad.z+math.max(-h*.12,math.min(h*.12,delta.z))}
        leg.contact=Q.add(at,Q.rotate(turn,target))
        local solved=assert(IK.solve(leg.start,leg.bend,leg.ankle,Q.sub(target,leg.drop),leg.bend))
        local axis=leg.axes
        local q=assert(IK.rotations(leg.start,leg.bend,leg.ankle,solved,axis[1],axis[2],axis[3]))
        p[key..0],p[key..1]=r[key..0],r[key..1]
        p[key..2],p[key..3]=q.thigh_local,q.knee_local
        p[key..4],p[key..5],p[leg.tip]=relative(q.knee_world,axis[4]),r[key..5],r[leg.tip]
    end
    for _,k in ipairs(sides) do
        local sign=k=='L_' and 1 or -1
        local arm=Q.rotate(relative(turn,w[k..'UpperArm']),{x=sign,y=0,z=0})
        for j=0,6 do p[k..'Arm'..j]=r[k..'Arm'..j] end
        p[k..'Arm0']=Q.mul(roll(-sign*22),Q.mul(pitch(-18-20*arm.y),r[k..'Arm0']))
    end
end

function M.pose(plan,w,at,i,f)
    local p={}
    at=scale(at,plan.ratio)
    at.y=plan.height+.6*(at.y+plan.start*plan.ratio)
    if plan.simple then p,at=VirtualMotion.pose(plan,w,at,i,f)
    elseif plan.tiny then lizard(plan,p,w,at)
    elseif plan.multi then multi_pose(plan,p,w,at,i,f)
    elseif plan.front then p,at=quadruped(plan,p,w,at,i,f)
    else
        legs(plan,p,w,at,i,f)
        if plan.wing then winged(plan,p,w) else upright(plan,p,w) end
    end
    if plan.inertia then Inertia.apply(plan,p,at,i,f) end
    if plan.trails and plan.inertia then VirtualMotion.trails(plan,p,at,i,f) end
    if plan.virtual then
        -- Keep a little breathing motion even in held source poses. Use
        -- song time, never a wall clock, and avoid moving support parents.
        local a,b=plan.frames[i],plan.frames[i+1] or plan.frames[i]
        local time=a.time+f*(b.time-a.time)
        local key=p.Neck0 and 'Neck0' or p.Head and 'Head' or p.head and 'head'
        if key then
            local breath=math.sin(time*2.4+.26*math.sin(time*.7))
            p[key]=Q.mul(p[key],pitch((p.Neck0 and 1.05 or 1.8)*breath))
        end
    end
    return p,at
end

-- Distant monsters can have a live skeleton but a fully faded, disabled mesh.
-- The visibility pass runs before PrepareRendering. Only borrow this frame's
-- distance fade, never parts hidden by the mesh manager or another mod.
function M.display(s,xf,b,restore)
    if restore and not s.fade then return end
    local mesh=b:call('get_Mesh')
    local actor=xf:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('app.EnemyCharacter'))
    local setting=actor and actor:call('get_MeshSetting')
    if restore then
        local saved=s.fade
        if mesh and setting and saved.mesh==mesh:get_address() and saved.id==setting:get_address() then
            setting:call('set_AlphaOverall',saved.alpha+0.0)
            setting:call('updateAlpha')
            mesh:call('set_Enabled',saved.enabled)
        end
        s.fade=nil
    elseif mesh and setting and setting:call('get_AlphaOverall')<1 and setting:call('get_Visible')
        and setting:call('get_VisibleManager') and setting:call('get_VisibleOverall') then
        s.fade={mesh=mesh:get_address(),id=setting:get_address(),alpha=setting:call('get_AlphaOverall'),
            enabled=mesh:call('get_Enabled')}
        setting:call('set_AlphaOverall',1.0)
        setting:call('updateAlpha')
        mesh:call('set_Enabled',true)
    end
end

function M.measure(s)
    local plan=s.plant
    local g=plan.ground
    g.read=g.read or Terrain.ground_reader()
    g.base_y=s.stage.origin.y
    for _,leg in ipairs(plan.contacts) do
        if leg.contact then
            local point=Q.add(s.stage.origin,Q.rotate(s.stage.yaw,scale(leg.contact,g.scale)))
            point.y=g.base_y
            local y=g.read(point)
            leg.floor=y and math.abs(y-point.y)<.32 and (y-point.y)/g.scale or 0
        end
    end
end

-- Native locomotion keeps running. Capture this frame's pose, including
-- the current root frame, instead of restoring a stale pose from song start.
function M.render(s,xf)
    local root=xf:call('getJointByName','root')
    local inv=Q.inverse(Q.quat(root:call('get_Rotation')))
    local turn=Q.mul(inv,s.stage.yaw)
    local target=s.pose_delta and Q.add(s.stage.origin,s.pose_delta) or s.stage.origin
    local offset=Q.rotate(inv,Q.sub(target,root:call('get_Position')))
    local origin=scale(offset,1/s.plant.ground.scale)
    local positions=s.plant.positions or {Hip=s.local_hip}
    for _,c in ipairs(s.rig.channels) do
        local j=xf:call('getJointByName',c.name)
        assert(j and j:get_address()==c.id,'Skeleton changed')
        c.saved=assert(Q.quat(j:call('get_LocalRotation')))
        local point=positions[c.name]
        if point then
            c.position=assert(Q.vec(j:call('get_LocalPosition')))
            if c.parent=='root' then
                local rotation=s.plant.simple and s.pose[c.name] or s.plant.turn or s.local_rotation
                s.pose[c.name]=Q.mul(turn,rotation)
                point=Q.add(origin,Q.rotate(turn,point))
            end
            if c.name=='Hip' then s.position=point else c.stage=point end
        end
    end
    Rig.apply(s.rig,xf,s.pose,s.position,true)
end

return M
