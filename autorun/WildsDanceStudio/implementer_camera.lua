local Q=require('WildsDanceStudio.body_foot_orientation')
local Clip=require('WildsDanceStudio.implementer_clip')
local IK=require('WildsDanceStudio.leg_ik')
local Terrain=require('WildsDanceStudio.foot_terrain_probe')
local Adjust=require('WildsDanceStudio.camera_adjust')
local M={}
local yaw_back={w=0,x=0,y=1,z=0}
local zero={x=0,y=0,z=0}
local function vector(a) return Q.vec({x=a[1],y=a[2],z=a[3]}) end
local function scale(v,n) return {x=v.x*n,y=v.y*n,z=v.z*n} end
local function dot(a,b) return a.x*b.x+a.y*b.y+a.z*b.z end

function M.open(raw,step)
    assert(raw and raw.frames and #raw.frames>0,'Camera has no frames')
    local frames,shot={},1
    for i,source in ipairs(raw.frames) do
        if step then step(i) end
        local p=assert(vector(source.pos),'Invalid camera position')
        local q=source.rot
        q=assert(Q.quat({w=q[4],x=q[1],y=-q[2],z=-q[3]}),'Invalid camera orientation')
        assert(source.fov>0 and source.fov<180,'Camera field of view out of range')
        assert(source.time>=0 and (i==1 or source.time>frames[i-1].time),'Invalid camera time')
        p.x=-p.x
        if source.cut then shot=i end
        frames[i]={time=source.time,p=p,q=Q.mul(q,yaw_back),fov=source.fov,cut=source.cut,shot=shot}
    end
    return frames
end

function M.sample(frames,time)
    local lo,hi=1,#frames
    while hi-lo>1 do
        local mid=(hi+lo)//2
        if frames[mid].time<=time then lo=mid else hi=mid end
    end
    local a,b=frames[lo],frames[hi]
    if time<=a.time then return a end
    if time>=b.time then return b end
    if b.cut then return a end
    local f=(time-a.time)/(b.time-a.time)
    local function lerp(x,y) return x+(y-x)*f end
    return {p={x=lerp(a.p.x,b.p.x),y=lerp(a.p.y,b.p.y),z=lerp(a.p.z,b.p.z)},
        q=Q.slerp(a.q,b.q,f),fov=lerp(a.fov,b.fov),lift=a.lift and lerp(a.lift,b.lift),
        dolly=a.dolly and lerp(a.dolly,b.dolly),
        subject_depth=a.subject_depth and lerp(a.subject_depth,b.subject_depth),shot=a.shot}
end

local function camera()
    local cam=sdk.get_primary_camera and sdk.get_primary_camera()
    local go=cam and cam:call('get_GameObject')
    return cam,go and go:call('get_Transform')
end

local function pose_yaw(plan)
    -- At LockScene the engine may already have restored its own camera.
    local q=plan and plan.last and plan.last.q
    if not q then
        local _,xf=camera()
        q=xf and xf:call('get_Rotation')
    end
    return q and Q.quat({w=q.w,x=0,y=q.y,z=0}) or {w=1,x=0,y=0,z=0}
end

-- The sliders retain their initial basis. Rotate only new steps from
-- the current view into that basis, so orbiting never moves the pose.
function M.pose_delta(move,plan)
    if move.dx then
        local view=pose_yaw(plan)
        move.yaw=move.yaw or view
        local step=Q.rotate(Q.mul(Q.inverse(move.yaw),view),{x=move.dx,y=0,z=move.dz})
        move.dx,move.dz=nil,nil
        move.x=math.max(-3,math.min(3,move.x+step.x))
        move.z=math.max(-3,math.min(3,move.z+step.z))
    end
    if move.x==0 and move.y==0 and move.z==0 then
        move.yaw=nil
        return
    end
    move.yaw=move.yaw or pose_yaw(plan)
    return Q.rotate(move.yaw,move)
end

local function scene()
    local manager=sdk.get_native_singleton and sdk.get_native_singleton('via.SceneManager')
    local current=manager and sdk.call_native_func(manager,sdk.find_type_definition('via.SceneManager'),'get_CurrentScene')
    return current and current:get_address()
end

local function bound_camera(plan)
    local cam,xf=camera()
    if cam and xf and cam:get_address()==plan.id and xf:get_address()==plan.xf_id and scene()==plan.scene then
        return cam,xf
    end
end

local function read(cam,xf)
    return {p=assert(Q.vec(xf:call('get_Position'))),q=assert(Q.quat(xf:call('get_Rotation'))),
        fov=cam:call('get_FOV')}
end

local function write(cam,xf,pose)
    local p,q=pose.p,pose.q
    assert(xf:call('set_Position',Vector3f.new(p.x,p.y,p.z))~=false,'Camera position write failed')
    assert(xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))~=false,'Camera orientation write failed')
    assert(cam:call('set_FOV',pose.fov+0.0)~=false,'Camera field of view write failed')
end

local function smooth(t)
    t=math.min(1,math.max(0,t))
    return t*t*(3-2*t)
end

-- Work in the authored camera space. Use a standing column, so a jump or a
-- crouch does not make the lens chase the dancer. Only the horizontal path moves.
function M.measure(actor)
    local hip=actor:call('getJointByName','Hip'):call('get_Position').y
    local function above_hip(name)
        local joint=actor:call('getJointByName',name)
        return joint:call('get_Position').y-hip
    end
    return {height=hip-actor:call('get_Position').y,head=above_hip('Head'),
        shoulder=(above_hip('L_Shoulder')+above_hip('R_Shoulder'))*.5}
end

local function reframe(frames,body,clip,plant,reference,step)
    local shift=plant.originY+plant.bias-clip.origin[2]
    local head=body.head-reference.head
    local shoulder=body.shoulder-reference.shoulder
    -- A clip can start seated. Estimate the upright column once, excluding
    -- brief jumps; never shrink it below the calibrated standing height.
    local heights={}
    for i,frame in ipairs(clip.frames) do heights[i]=frame.bones.Hip.wpos[2] end
    table.sort(heights)
    local hip=math.max(body.height-shift,heights[1+math.floor(.9*(#heights-1))])
    for i,key in ipairs(frames) do
        if step then step(i) end
        local _,at=Clip.sample(clip,key.time,{})
        local inverse=Q.inverse(key.q)
        local base=Q.rotate(inverse,Q.sub({x=at.x,y=0,z=at.z},key.p))
        local up=Q.rotate(inverse,{x=0,y=1,z=0})
        local tangent=math.tan(math.rad(key.fov/2))
        local depth=math.max(.15,-base.z-up.z*hip)
        local span=2*tangent*depth
        local floor=.5-base.y/(2*tangent*math.max(.15,-base.z))
        local margin=-(base.z+up.z*(hip+reference.head))*tangent-base.y-up.y*(hip+reference.head)
        local face=smooth((margin+.30)/.25)
        local full=face*smooth((1.24-floor)/.16)
        local portrait=smooth((1.60-span)/.65)
        local upper=shoulder+(head-shoulder)*portrait
        local room=math.min(.10,math.max(0,.27-margin-.065*span))
        -- In a medium shot keep space for hair above the head joint. A tight
        -- facial close-up can intentionally crop the crown.
        local tight=smooth((span-.65)/.35)*smooth((.24-margin)/.14)
        room=room+.125*tight
        key.lift=shift*(.5+.5*face)+face*(1-full)*(upper+room)
        key.dolly=depth*(face*.15+full*.07+tight*.08*face*(1-full))
        local last=frames[i-1]
        key.reset=key.cut or (last and key.time-last.time<.06 and (Q.distance(key.p,last.p)>.6
            or Q.angle(key.q,last.q)>20 or math.abs(key.fov-last.fov)>8))
        key.shot=key.reset and i or last and last.shot or 1
    end
    -- Filter only the compensation, in both directions within a shot. Seeking,
    -- pausing and playing at a different frame rate sample the same curve.
    local function filter(i,j,dt)
        local a,b=frames[i],frames[j]
        local weight=math.exp(-dt/.12)
        a.lift=a.lift+(b.lift-a.lift)*weight
        a.dolly=a.dolly+(b.dolly-a.dolly)*weight
    end
    for i=2,#frames do
        if step then step(i) end
        if not frames[i].reset then filter(i,i-1,frames[i].time-frames[i-1].time) end
    end
    for i=#frames-1,1,-1 do
        if step then step(i) end
        if not frames[i+1].reset then filter(i,i+1,frames[i+1].time-frames[i].time) end
    end
    for i,key in ipairs(frames) do
        if step then step(i) end
        key.p=Q.add(key.p,Q.rotate(key.q,{x=0,y=0,z=key.dolly}))
        key.p.y=key.p.y+key.lift
    end
end

-- Keep the authored azimuth and roll. Low-angle shots need to pivot when
-- terrain raises the eye, otherwise a small dancer falls below the frame.
function M.frame_cat(key,focus,height)
    local tan=math.tan(math.rad(key.fov/2))
    local local_center=Q.rotate(Q.inverse(key.q),Q.sub(focus,key.p))
    local depth=math.max(-local_center.z,height*1.39/tan)
    local room=math.max(.04*height,depth*tan-height*1.34)
    local x=math.max(-depth*tan*.5,math.min(depth*tan*.5,-local_center.x))
    local y=math.max(-room,math.min(room,-local_center.y))
    key.p=Q.add(focus,Q.rotate(key.q,{x=x,y=y,z=depth}))
    key.subject_depth=depth
end

function M.raise_cat(p,q,limit,depth)
    if p.y>=limit then return q end
    local aim=Q.rotate(q,{x=0,y=0,z=-depth})
    local raised={x=aim.x,y=aim.y-(limit-p.y),z=aim.z}
    p.y=limit
    return Q.mul(IK.rotation_between(aim,raised),q)
end

-- Bound each moving dancer by a vertical cylinder in stage coordinates.
-- Centre between opposite projected edges, including on an asymmetric set.
local function group_bounds(group,offset)
    local x0,x1,z0,z1=math.huge,-math.huge,math.huge,-math.huge
    local top,bottom,wide=0,0,false
    for _,p in ipairs(group.points) do
        local delta=Q.rotate(p.turn,p.offset or offset)
        local x,z=p.x+delta.x*p.scale,p.z+delta.z*p.scale
        local floor=p.origin.y-group.origin.y+(p.pose_lift or 0)
        local lift=math.max(0,delta.y+(group.hip_bias or 0))*p.scale
        p.center={x=x,y=floor+p.h*.5+lift,z=z}
        x0,x1=math.min(x0,x-p.r),math.max(x1,x+p.r)
        z0,z1=math.min(z0,z-p.r),math.max(z1,z+p.r)
        top,bottom=math.max(top,floor+p.h+lift),math.min(bottom,floor+lift)
        if p.r>2.5 then wide=true end
    end
    local center={x=(x0+x1)*.5,y=(top+bottom)*.5,z=(z0+z1)*.5}
    return center,wide,top
end

local function group_focus(group,center,back)
    local far=0
    for _,p in ipairs(group.points) do
        far=math.max(far,dot(Q.sub(center,p.center),back)+p.r+math.abs(back.y)*p.h*.5)
    end
    group.focus=Q.add(group.origin,Q.rotate(group.yaw,center))
    group.backdrop=Q.add(group.focus,Q.rotate(group.yaw,scale(back,-far)))
end

local function group_shot(group,key,offset,aspect,heading)
    local back=Q.rotate(key.q,{x=0,y=0,z=1})
    local half=.5*(heading-math.atan(back.x,back.z))
    local q=Q.mul({w=math.cos(half),x=0,y=math.sin(half),z=0},key.q)
    back=Q.rotate(q,{x=0,y=0,z=1})
    local center,wide,top=group_bounds(group,offset)
    local elevation=wide and .39 or group.layout=='Row' and .14 or .27
    if group.pose_height then elevation=group.reclined and .66 or top<1.4 and .31 or .14 end
    if back.y<elevation then
        local tilt=math.sqrt((1-elevation^2)/math.max(.000001,back.x^2+back.z^2))
        local elevated={x=back.x*tilt,y=elevation,z=back.z*tilt}
        if math.abs(back.y)>.999999 then elevated.z=-math.sqrt(1-elevation^2) end
        q=Q.mul(IK.rotation_between(back,elevated),q)
        back=Q.rotate(q,{x=0,y=0,z=1})
    end
    local fov=math.min(85,math.max(wide and 61 or 49,key.fov))
    local tan=math.tan(math.rad(fov*.5))*(group.pose_height and .75 or group.studio and wide and .76 or .92)
    local edges={}
    for i,plane in ipairs({{x=0,y=1/tan,z=1},{x=0,y=-1/tan,z=1},
        {x=1/(tan*aspect),y=0,z=1},{x=-1/(tan*aspect),y=0,z=1}}) do
        local n=Q.rotate(q,plane)
        local radius=math.sqrt(n.x*n.x+n.z*n.z)
        local edge=-math.huge
        for _,p in ipairs(group.points) do
            edge=math.max(edge,dot(Q.sub(p.center,center),n)+radius*p.r+math.abs(n.y)*p.h*.5)
        end
        edges[i]=edge
    end
    center=Q.add(center,Q.rotate(q,{x=(edges[3]-edges[4])*tan*aspect*.5,y=(edges[1]-edges[2])*tan*.5,z=0}))
    local depth=math.max(edges[1]+edges[2],edges[3]+edges[4])*.5
    group_focus(group,center,back)
    return {q=q,p=Q.add(center,scale(back,depth)),center=center,fov=fov,subject_depth=depth}
end

-- Evaluate the actual perspective, including the height of each slot.
-- Choose once to keep the angle stable on seeks and camera cuts.
local function group_view(group,aspect)
    local best=-math.huge
    local key={q={w=1,x=0,y=0,z=0},fov=49}
    for angle=78,-78,-3 do
        local heading=math.rad(angle)
        local shot=group_shot(group,key,zero,aspect,heading)
        local inverse=Q.inverse(shot.q)
        local projected={}
        local gap=1
        for i,p in ipairs(group.points) do
            local at=Q.sub(p.center,shot.p)
            at.y=at.y+p.h*(p.face or .3)
            local v=Q.rotate(inverse,at)
            local x,y,r=v.x/-v.z,v.y/-v.z,p.r/-v.z
            for _,other in ipairs(projected) do
                local d=math.sqrt((x-other.x)^2+(y-other.y)^2)
                gap=math.min(gap,d/(r+other.r))
            end
            projected[i]={x=x,y=y,r=r}
        end
        local score=gap+.16*math.cos(heading)
        if score>best then best=score;group.heading=heading end
    end
end

function M.frame_group(group,key,offset,aspect)
    if not group.heading then group_view(group,aspect) end
    local back=Q.rotate(key.q,{x=0,y=0,z=1})
    local pan=group.layout=='Row' and .49 or .15
    return group_shot(group,key,offset,aspect,group.heading+pan*back.x)
end

local function adjust(raw,frames,body,clip,plant,step)
    local reference=clip.camera_rig or (raw.source=='unity' and {head=.56,shoulder=.46}
        or {head=.45,shoulder=.36})
    reframe(frames,body,clip,plant,reference,step)
end

function M.prepare(raw,body,clip,plant,step)
    local frames=M.open(raw,step)
    if body and plant then adjust(raw,frames,body,clip,plant,step) end
    return frames
end

function M.bind(raw,actor,ground,clip,plant,group,prepared)
    local frames=prepared
    if group and not raw then frames={{time=0,p=zero,q={w=1,x=0,y=0,z=0},fov=50}}
    elseif not frames then frames=M.open(raw) end
    local cam,xf=camera()
    assert(cam and xf,'No primary camera')
    local q=assert(Q.quat(actor:call('get_Rotation')))
    local yaw=assert(Q.quat({w=q.w,x=0,y=q.y,z=0}))
    local anchor=assert(Q.vec(actor:call('get_Position')))
    if ground and ground.id~=actor:get_address() then ground=nil end
    local floor=anchor.y
    if ground and ground.L and ground.L.floorToe and ground.R.floorToe then
        local difference=(ground.L.floorToe+ground.R.floorToe)/2
        if math.abs(difference)<=.25 then floor=floor+difference end
    end
    local hip=not group and actor:call('getJointByName','Hip')
    local height=hip and hip:call('get_Position').y-floor
    if group then
        anchor,yaw,floor=group.origin,group.yaw,group.origin.y
        local heights={}
        for i,frame in ipairs(clip.frames) do heights[i]=frame.bones.Hip.wpos[2] end
        table.sort(heights)
        group.hip_bias=clip.origin[2]-heights[1+math.floor(.9*(#heights-1))]
    elseif plant and plant.monster then
        local size=plant.ratio*ground.scale
        height=plant.height*ground.scale
        local radius=plant.radius*ground.scale
        -- Wide rest poses include fully extended tails and wing appendages.
        -- Use the horizontal room of a landscape shot for these models.
        if plant.simple and radius>3 then radius=math.max(height*1.25,radius*.66) end
        local center=math.max(height*1.18,radius*.28)
        -- A long view from ground level often sits inside a bank or behind
        -- the tents. Keep the lens above the foreground and pivot at the body.
        local elevation=plant.tiny and .72 or radius>=3 and (plant.multi and .52 or .41)
        if plant.wing then radius=math.max(1.8*height,radius*.71) end
        for _,key in ipairs(frames) do
            local _,at=Clip.sample(clip,key.time,{})
            local focus={x=at.x*size,y=center,z=at.z*size}
            local back=Q.rotate(key.q,{x=0,y=0,z=1})
            local source=scale(key.p,size)
            -- A 23 degree portrait would put the camera behind the camp tents.
            -- Widen the lens while keeping the angular size of the subject.
            local half=math.rad(key.fov/2)
            local depth=math.max(radius/math.sin(half),dot(Q.sub(source,focus),back))
            key.fov=math.max(plant.tiny and 46 or 60,key.fov)
            depth=depth*math.sin(half)/math.sin(math.rad(key.fov/2))
            if radius>=3 then depth=math.min(depth,2.35*radius) end
            if elevation and back.y<elevation then
                local tilt=math.sqrt((1-elevation^2)/math.max(.000001,back.x^2+back.z^2))
                local elevated={x=back.x*tilt,y=elevation,z=back.z*tilt}
                key.q=Q.mul(IK.rotation_between(back,elevated),key.q)
                back=Q.rotate(key.q,{x=0,y=0,z=1})
            end
            key.p=Q.add(focus,scale(back,depth))
            key.q=M.raise_cat(key.p,key.q,height*.68,depth)
            key.subject_depth=depth
        end
    elseif plant and plant.cat then
        -- Scale the camera about the same origin as the dance. Felyne ears
        -- and the wider head need more space than a scaled human close-up.
        local size=plant.ratio*ground.scale
        height=ground.height*ground.scale
        for _,key in ipairs(frames) do
            local _,at=Clip.sample(clip,key.time,{})
            key.p=scale(key.p,size)
            M.frame_cat(key,{x=at.x*size,y=height,z=at.z*size},height)
        end
    elseif not prepared and plant and height and (raw.source=='vmd' or raw.source=='unity') then
        adjust(raw,frames,M.measure(actor),clip,plant)
    end
    local ok,aspect=pcall(function()
        local matrix=cam:call('get_ProjectionMatrix')
        return math.abs(matrix[1].y/matrix[0].x)
    end)
    local near_ok,near=pcall(cam.call,cam,'get_NearClipPlane')
    if not group and ground and ground.base_y then
        floor=ground.base_y+(floor-anchor.y)
        anchor.y=ground.base_y
    end
    local reader=ground and ground.read
    if not reader then
        local ready,value=pcall(Terrain.ground_reader)
        if ready then reader=value end
    end
    return {id=cam:get_address(),xf_id=xf:get_address(),scene=scene(),frames=frames,yaw=yaw,
        focus=plant and plant.simple and plant.anchor,head=plant and plant.simple and plant.head,
        anchor=anchor,native=read(cam,xf),tail=raw and frames[#frames].time,
        trace=Terrain.camera_reader(),formation=group,
        wings=not group and plant and plant.wing,
        base_floor=floor,ground=reader,height=height or 1,
        aspect=ok and aspect and aspect>0 and aspect<8 and aspect or 16/9,
        near=near_ok and near and near>0 and near or .1}
end

local function floor_at(plan,p)
    local reference=plan.base_floor
    local hit
    if plan.ground then
        -- The terrain-only ray starts just above the local standing plane, below overhead geometry.
        local ok,y=pcall(plan.ground,{x=p.x,y=reference,z=p.z})
        if ok and y and y>=reference-.30 and y<=reference+.30 then hit=y end
    end
    local floor=hit or reference
    local last=plan.floor_sample
    if last then
        local horizontal=math.sqrt((p.x-last.x)^2+(p.z-last.z)^2)
        if horizontal<.45 then floor=math.max(floor,last.y-.008-.8*horizontal) end
    end
    plan.floor_sample={x=p.x,y=floor,z=p.z}
    return floor,hit
end

local function clear_fraction(eye,subject,trace,margin)
    local distance=Q.distance(eye,subject)
    if distance<.65 then return 1 end
    local hit=trace(subject,eye)
    if not hit or hit<.45 or hit>=distance then return 1 end
    return math.max(.3,hit-margin)/distance
end

-- A near wing can cross a frame corner even with its wrist in view.
-- Retreat only to clear the tips, easing back on the song clock.
local tips={'L_IndexW4_CH_end','R_IndexW4_CH_end','L_MiddleW4_CH_end','R_MiddleW4_CH_end',
    'L_RingW4_CH_end','R_RingW4_CH_end','L_PinkyW4_CH_end','R_PinkyW4_CH_end'}
function M.fit_wings(plan,eye,q,tan,actor,time,depth)
    local inverse=Q.inverse(q)
    local room=0
    for _,key in ipairs(tips) do
        local j=actor:call('getJointByName',key)
        if j then
            local p=Q.rotate(inverse,Q.sub(j:call('get_Position'),eye))
            room=math.max(room,p.z+math.max(math.abs(p.y),math.abs(p.x)/plan.aspect)/(.94*tan))
        end
    end
    local dt=plan.wing_time and time-plan.wing_time
    if dt and dt>=0 and dt<.2 then room=math.max(room,plan.wing_room*math.exp(-4*dt)) end
    room=math.min(room,depth*.26)
    plan.wing_time,plan.wing_room=time,room
    return Q.add(eye,Q.rotate(q,{x=0,y=0,z=room}))
end

-- A long establishing shot can collapse to a metre indoors. Move in
-- immediately, widen the lens and let the framing recover on source time.
function M.avoid(plan,eye,q,fov,chest,head,margin,time)
    local fraction=math.min(clear_fraction(eye,chest,plan.trace,margin),
        clear_fraction(eye,head,plan.trace,margin))
    if plan.pull then
        local dt=time-plan.pull.time
        if dt>=0 and dt<.2 then fraction=math.min(fraction,plan.pull.fraction*math.exp(4.5*dt)) end
    end
    if fraction>=1 then plan.pull=nil;return eye,q,fov end
    plan.pull={time=time,fraction=fraction}
    local center=Q.add(chest,scale(Q.sub(head,chest),.32))
    local delta=Q.sub(eye,center)
    local p=Q.add(center,scale(delta,fraction))
    local turn=IK.rotation_between(Q.rotate(q,{x=0,y=0,z=1}),delta)
    local blend=smooth((1-fraction)/.55)
    if turn then q=Q.slerp(q,Q.mul(turn,q),blend) end
    local half=math.min(1.05,Q.distance(eye,center)*math.tan(math.rad(fov*.5)))
    local wide=math.min(78,2*math.deg(math.atan(half,Q.distance(p,center))))
    return p,q,fov+math.max(0,wide-fov)*blend
end

-- A distant reveal of the original scenery can start on a blank studio wall.
-- Pull wide solo shots in along their own axis, leaving close-ups alone.
function M.studio_eye(p,q,tangent,focus,height)
    local v=Q.rotate(Q.inverse(q),Q.sub(focus,p))
    local span=-v.z*tangent/height
    if span<=1.1 then return p end
    local weight=smooth((span-1.1)/.85)
    local depth=math.min(-v.z,(1.48+.06*span)*height/tangent)
    local shift={x=v.x*.94,y=v.y*.94,z=v.z+depth}
    return Q.add(p,scale(Q.rotate(q,shift),weight))
end

local function observe(plan)
    local cam,xf=bound_camera(plan)
    assert(cam,'Primary camera or scene changed')
    local seen=read(cam,xf)
    local last=plan.last
    if not last or Q.distance(last.p,seen.p)>.0002 then plan.native.p=seen.p end
    if not last or Q.angle(last.q,seen.q)>.02 then plan.native.q=seen.q end
    if not last or math.abs(last.fov-seen.fov)>.001 then plan.native.fov=seen.fov end
    return cam,xf
end

-- Fly from the last displayed transform. Yaw about world up, pitch about
-- the lens's right axis, then translate in the new view without a pivot.
local function fly(plan,view)
    if not (view.look_x or view.dx or view.dolly) then return end
    local last=plan.last
    local p,q=last.p,last.q
    if view.look_x then
        local forward=Q.rotate(q,{x=0,y=0,z=-1})
        local pitch=math.asin(math.max(-1,math.min(1,forward.y)))
        local limit=math.rad(89)
        local a=-view.look_x*.5
        local b=(math.max(-limit,math.min(limit,pitch+view.look_y))-pitch)*.5
        q=Q.quat(Q.mul({w=math.cos(a),x=0,y=math.sin(a),z=0},
            Q.mul(q,{w=math.cos(b),x=math.sin(b),y=0,z=0})))
        view.look_x,view.look_y=nil,nil
    end
    if view.dx or view.dolly then
        p=Q.add(p,Q.rotate(q,{x=view.dx or 0,y=0,z=(view.dz or 0)+(view.dolly or 0)}))
        if plan.base_floor then p.y=math.max(plan.base_floor+(last.clearance or .15),p.y) end
        view.dx,view.dz,view.dolly=nil,nil,nil
    end
    plan.last={p=p,q=q,fov=last.fov,clearance=last.clearance}
end

function M.hold_view(s,locked)
    local plan=s.locked_view
    if not (locked or s.free_view) then
        if plan then M.restore(plan);s.locked_view=nil end
    elseif not plan then
        local cam,xf=camera()
        if cam and xf then
            s.locked_view={id=cam:get_address(),xf_id=xf:get_address(),scene=scene(),
                native=read(cam,xf),last=read(cam,xf)}
        end
    else
        local cam,xf=observe(plan)
        if s.free_view then fly(plan,s.free_view) end
        write(cam,xf,plan.last)
    end
end

-- Rotate both the lens and its position about the same point so the pose
-- keeps its place in the frame. Translation controls retain their own axes.
local function orbit(move,p,q,center,floor)
    local relative=Q.sub(p,center)
    if move.turn then
        relative=Q.add(Q.rotate(move.turn,relative),move.shift)
        q=Q.mul(move.turn,q)
    end
    if move.look_x then
        local pivot=move.delta or zero
        local arm=Q.sub(relative,pivot)
        local radius=math.max(.01,Q.distance(arm,zero))
        local elevation=math.asin(math.max(-1,math.min(1,arm.y/radius)))
        local minimum=math.asin(math.max(-.996,math.min(.996,(floor-center.y-pivot.y)/radius)))
        local pitch=math.max(elevation-math.rad(85),math.min(elevation-minimum,move.look_y))
        local a,b=-move.look_x*.5,pitch*.5
        move.look_x,move.look_y=nil,nil
        local yaw={w=math.cos(a),x=0,y=math.sin(a),z=0}
        local tilt={w=math.cos(b),x=math.sin(b),y=0,z=0}
        local turn=Q.mul(yaw,Q.mul(q,Q.mul(tilt,Q.inverse(q))))
        -- Keep the translation from earlier orbits fixed when the model moves.
        move.shift=Q.add(pivot,Q.rotate(turn,Q.sub(move.shift or zero,pivot)))
        move.turn=Q.quat(move.turn and Q.mul(turn,move.turn) or turn)
        relative=Q.add(pivot,Q.rotate(turn,arm))
        q=Q.mul(turn,q)
    end
    return Q.add(center,relative),q
end

function M.apply(plan,time,offset,height_adjust,distance_adjust,actor,avoid,move,options)
    local cam,xf=observe(plan)
    if move and move.free and plan.last then
        fly(plan,move)
        write(cam,xf,plan.last)
        return
    end
    local fixed=plan.fixed
    local group=plan.followers or plan.formation
    local anchor=plan.dance_origin or actor and Q.vec(actor:call('get_Position')) or plan.anchor
    local yaw,key,shot=plan.yaw
    if fixed then
        -- Frame once in stage space. Neither cuts nor moving seats can move this pivot.
        group=fixed.group
        if not fixed.frame then
            fixed.frame=M.frame_group(group,{q={w=1,x=0,y=0,z=0},fov=50},zero,plan.aspect)
        end
        key,anchor,yaw,move=fixed.frame,group.origin,group.yaw,fixed
    else
        key=M.sample(plan.frames,time)
        shot=key.shot
        if group and group.lens and plan.tail and not plan.followers and options and options.original_camera then
            local center=group_bounds(group,offset or zero)
            group_focus(group,center,Q.rotate(key.q,{x=0,y=0,z=1}))
            key={p=Q.add(key.p,group.lens),q=key.q,fov=key.fov,center=center}
        elseif group then key=M.frame_group(group,key,offset or zero,plan.aspect) end
    end
    local p=Q.add(anchor,Q.rotate(yaw,key.p))
    local q=Q.mul(yaw,key.q)
    local tangent=math.tan(math.rad(key.fov/2))
    if plan.studio_height and offset and not group then
        local center={x=offset.x,y=plan.studio_height,z=offset.z}
        p=M.studio_eye(p,q,tangent,Q.add(anchor,Q.rotate(plan.yaw,center)),plan.studio_height)
    end
    local distance=distance_adjust or 1
    if fixed then distance=distance*fixed.zoom
    elseif plan.followers then distance=math.max(1,distance) end
    if distance~=1 then
        local base=group and group.focus or Q.add(anchor,Q.rotate(plan.yaw,{x=0,y=plan.height,z=0}))
        local back=Q.rotate(q,{x=0,y=0,z=1})
        local depth=math.max(.15,dot(Q.sub(p,base),back))
        p=Q.add(p,scale(back,depth*(distance-1)))
    end
    p.y=p.y+(height_adjust or 0)
    if not fixed and plan.wings and actor and distance==1 then
        p=M.fit_wings(plan,p,q,tangent,actor,time,key.subject_depth)
    end
    if move and (move.look_x or move.turn) then
        local center=group and group.focus or Q.add(anchor,{x=0,y=plan.height,z=0})
        p,q=orbit(move,p,q,center,plan.base_floor+.15)
    end
    local adjusted=key.fov
    if plan.adjust and not (fixed or plan.followers or move and move.free) then
        local h=options and options.terrain and not group and not plan.surface and plan.terrain_shift
        local lift=Adjust.slope(plan,time,shot,h,options and options.terrain_gain,options and options.terrain_damping)
        plan.adjust.terrain=h and lift or nil
        p.y=p.y+lift
        p,q,adjusted=Adjust.correct(plan,shot,p,q,adjusted,anchor,offset,group)
        tangent=math.tan(math.rad(adjusted/2))
    end
    local floor,hit=floor_at(plan,p)
    -- The sphere through the near-corner bounds the lowest point even when the camera rolls.
    local clearance=math.max(.12,plan.near*math.sqrt(1+(1+plan.aspect^2)*tangent^2)+.025)
    local unclamped=p.y
    if plan.surface then
        -- The lens clearance was applied along the local normal in bind().
        floor=p.y-clearance
    elseif key.subject_depth then
        q=M.raise_cat(p,q,floor+clearance,key.subject_depth*distance)
    else p.y=math.max(p.y,floor+clearance) end
    local fov=adjusted
    if actor and avoid and plan.trace then
        local chest,head
        if group then
            chest=group.focus
            head=Q.add(chest,{x=0,y=key.center.y*.6,z=0})
        else
            chest=Q.vec(actor:call('getJointByName',plan.focus or 'Hip'):call('get_Position'))
            head=Q.vec(actor:call('getJointByName',plan.head or 'Head'):call('get_Position'))
            chest.y,head.y=chest.y+.15,head.y+.08
        end
        p,q,fov=M.avoid(plan,p,q,fov,chest,head,clearance,time)
        if fov>adjusted then
            local tan=math.tan(math.rad(fov/2))
            clearance=math.max(clearance,plan.near*math.sqrt(1+(1+plan.aspect^2)*tan^2)+.025)
        end
        p.y=math.max(p.y,floor+clearance)
    else plan.pull=nil end
    plan.last={p=p,q=q,fov=fov,floor=floor,terrain=hit,clearance=clearance,unclamped=unclamped,
        scale=1,lift=key.lift or 0,dolly=key.dolly,shot=shot}
    write(cam,xf,plan.last)
end

function M.restore(plan)
    if not plan or not plan.last then return end
    local cam,xf=bound_camera(plan)
    if cam then write(cam,xf,plan.native) end
    plan.last=nil
end

function M.readback(plan)
    local cam,xf=bound_camera(plan)
    if plan.last and cam then return read(cam,xf),plan.last end
end

return M
