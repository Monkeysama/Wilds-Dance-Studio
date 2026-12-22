-- Unity evaluates sockets, animated props and particle history at bake time.
-- Keep the packed data on the song and read just the two active frame ranges.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Clip=require('WildsDanceStudio.implementer_clip')
local Feet=require('WildsDanceStudio.foot_plant')
local Virtual=require('WildsDanceStudio.virtual_dancer')
local M={}

function M.prepare(row,score,path)
    local file=assert(io.open((path:gsub('[^/]+$','stage.bin')),'rb'))
    local data=file:read('a')
    file:close()
    local parts={}
    for i,p in ipairs(score.props) do
        parts[i]={kind=p.kind,material=p.material,tint=p.color,textured=p.material~='Stage' and p.material~='Solid'}
    end
    local offsets={}
    local at=1+40*#parts*score.frames
    for i=1,score.samples do
        offsets[i]=at
        local count=string.unpack('<I4',data,at)
        assert(count<=score.peak,'Inconsistent stage light count')
        at=at+4+count*(score.sockets and 62 or 60)
    end
    if score.sockets then
        row.references=at
        row.stride=12*(#score.sockets+#score.emitters)
        at=at+row.stride*math.max(score.frames,score.samples)
    end
    assert(at==#data+1,'Inconsistent stage track size')
    row.data,row.score,row.offsets=data,score,offsets
    for i=1,score.peak do parts[#parts+1]={kind='light',material='Stage'} end
    Virtual.prepare_effects(row,'Art/WildsDanceStudio/Fortnite/',parts)
end

local function reference(row,key,frame)
    local x,y,z=string.unpack('<fff',row.data,row.references+frame*row.stride+(key-1)*12)
    return {x=x,y=y,z=z}
end

-- A spark or footprint belongs to the contact pose, even when seeking
-- directly into its decay. Evaluate only those poses, using the same floor
-- correction as playback. No writes to the live skeleton during preparation.
local function impacts(row,actor,s)
    local rig=s.rig
    if rig.cat or not rig.cog then return end
    local chains={}
    for i,hit in ipairs(row.score.bursts) do
        local key,frame=hit[1],hit[2]
        local link=row.links[key]
        if link and not chains[key] then
            local chain={}
            local j=actor:call('getJointByName',link.name)
            while j and j:call('get_Name')~='Hip' do
                local p=Q.vec(j:call('get_LocalPosition'))
                j=j:call('get_Parent')
                if j then table.insert(chain,1,{parent=j:call('get_Name'),p=p}) end
            end
            if j then chains[key]=chain end
        end
        if chains[key] then
            local pose,offset,n,world,f=Clip.sample(s.clip,frame/30,rig.channels)
            if s.plant then Feet.apply(s.plant,pose,offset,world,n,f) end
            local home=Q.add(rig.hip,rig.cog.position)
            -- Dancers.hold centers the hip horizontally on the stage.
            if s.formation or s.dancer or s.link_seat then home.x,home.z=0,0 end
            local p=Q.add(home,offset)
            local q={w=1,x=0,y=0,z=0}
            for _,bone in ipairs(chains[key]) do
                if pose[bone.parent] then q=Q.mul(q,pose[bone.parent]) end
                p=Q.add(p,Q.rotate(q,bone.p))
            end
            row.impacts[-i]=Q.sub(p,reference(row,key,frame))
        end
    end
end

-- Resolve against the actual cast before the first frame (also on song
-- changes). Keep names, not borrowed joint pointers, across engine updates.
function M.bind(row,actor,s)
    local plant=s and s.plant
    if plant and plant.L and plant.R and not s.rig.cat then
        plant.ride=row.score.ride
        plant.skates=row.score.skates
    end
    if not row.score.sockets then return end
    row.links,row.impacts={},{}
    local function exists(key)return actor:call('getJointByName',key) end
    for i,name in ipairs(row.score.sockets) do
        local joint=name:gsub('_Grip$','_MiddleF1'):gsub('_Surface$','')
        local tip=name:match('^(.)_Grip$')
        if tip then tip=tip..'_MiddleF3' end
        local found=exists(joint)
        if not found then
            if joint:find('F%d$') then joint=joint:sub(1,2)..'Hand'
            elseif joint:find('_Toe$') then joint=joint:sub(1,2)..'Foot' end
            found=exists(joint)
        end
        if found then
            row.links[i]={name=joint,grip=tip~=nil,tip=tip and exists(tip) and tip or nil,
                surface=name:find('_Surface$')~=nil}
            if plant and plant.skates and joint:find('_Toe$') then
                local ref=plant[joint:sub(1,1)].stand
                row.links[i].shoe=ref.toe-plant.skates[2]
            end
        end
    end
    if #row.score.bursts>0 then impacts(row,actor,s) end
end

local function lerp(a,b,f)
    return {x=a.x+(b.x-a.x)*f,y=a.y+(b.y-a.y)*f,z=a.z+(b.z-a.z)*f}
end

-- Align a rigid two-hand prop around its primary grip without stretching it.
local function swing(a,b)
    local zero={x=0,y=0,z=0}
    local span=Q.distance(a,zero)*Q.distance(b,zero)
    if span<.01 then return end
    return Q.quat({w=span+a.x*b.x+a.y*b.y+a.z*b.z,
        x=a.y*b.z-a.z*b.y,y=a.z*b.x-a.x*b.z,z=a.x*b.y-a.y*b.x})
end

local function attachments(row,actor,anchor,frame,nextFrame,f,light,phase)
    local targets,props,lights,tips={},{},{},{}
    local function position(name)
        local j=actor:call('getJointByName',name)
        return j and Q.vec(j:call('get_Position'))
    end
    for i,link in pairs(row.links) do
        local p=position(link.name)
        if p and link.shoe then p.y=p.y-link.shoe end
        local tip=link.tip and position(link.tip)
        targets[i]=p and tip and lerp(p,tip,.5) or p
    end
    local function source(key,fx)
        if fx then return reference(row,key,light-1) end
        local p=reference(row,key,frame)
        if f>0 then p=lerp(p,reference(row,key,nextFrame),f) end
        return p
    end
    local function bind(key,support,fx)
        if not key or key==0 then return anchor end
        local cache=fx and lights or props
        if cache[key] then return cache[key] end
        local yaw=anchor.yaw
        if key<0 then
            local shift=row.impacts[key]
            if not shift then return anchor end
            cache[key]={origin=Q.add(anchor.origin,Q.rotate(yaw,shift)),yaw=yaw}
        else
            local owner=row.score.emitters[key-#row.score.sockets]
            local joint=owner or key
            local target=targets[joint]
            if not target then return anchor end
            local p=source(joint,fx)
            if owner then
                local track=reference(row,key,light-1)
                if row.links[joint].grip then
                    p=Q.add(p,track)
                    target=tips[joint] or target
                else
                    p=lerp(p,Q.sub(p,track),phase)
                end
            elseif support and targets[support] then
                local a=Q.rotate(yaw,Q.sub(source(support,fx),p))
                local delta=swing(a,Q.sub(targets[support],targets[joint]))
                if delta then yaw=Q.mul(delta,yaw) end
            end
            cache[key]={origin=Q.sub(target,Q.rotate(yaw,p)),yaw=yaw}
            -- Track contact horizontally without lifting the water with the hand.
            if row.links[joint].surface then cache[key].origin.y=anchor.origin.y end
        end
        return cache[key]
    end
    return bind,targets,tips
end

-- Resolve metadata once. Scene objects themselves are always frame-local.
local position,rotation,scale,gameObject,component,float4
local function methods()
    local tr=sdk.find_type_definition('via.Transform')
    position=tr:get_method('set_Position')
    rotation=tr:get_method('set_Rotation')
    scale=tr:get_method('set_LocalScale')
    gameObject=tr:get_method('get_GameObject')
    component=sdk.find_type_definition('via.GameObject'):get_method('getComponent(System.Type)')
    float4=sdk.find_type_definition('via.render.Mesh'):get_method('setMaterialFloat4')
end

local function show(xf,part,visible)
    if visible~=part.visible and (visible or part.visible) then
        gameObject:call(xf):call('set_DrawSelf',visible)
        part.visible=visible
    end
    return visible
end

local function place(xf,part,anchor,x,y,z,qx,qy,qz,qw,sx,sy,sz)
    local p,q=anchor.origin,anchor.yaw
    -- Stage yaw is a Y rotation. Keep hundreds of quads out of the
    -- temporary-vector path, but retain full rotation for two-hand props.
    if q.x==0 and q.z==0 then
        local c,s=q.w*q.w-q.y*q.y,2*q.w*q.y
        x,y,z=p.x+c*x+s*z,p.y+y,p.z+c*z-s*x
        qx,qy,qz,qw=q.w*qx+q.y*qz,q.w*qy+q.y*qw,q.w*qz-q.y*qx,q.w*qw-q.y*qy
    else
        p=Q.add(p,Q.rotate(q,{x=x,y=y,z=z}))
        q=Q.mul(q,{x=qx,y=qy,z=qz,w=qw})
        x,y,z=p.x,p.y,p.z
        qx,qy,qz,qw=q.x,q.y,q.z,q.w
    end
    if part.x~=x or part.y~=y or part.z~=z then
        position:call(xf,Vector3f.new(x,y,z))
        part.x,part.y,part.z=x,y,z
    end
    if part.qx~=qx or part.qy~=qy or part.qz~=qz or part.qw~=qw then
        rotation:call(xf,Quaternion.new(qw,qx,qy,qz))
        part.qx,part.qy,part.qz,part.qw=qx,qy,qz,qw
    end
    if part.sx~=sx or part.sy~=sy or part.sz~=sz then
        scale:call(xf,Vector3f.new(sx,sy,sz))
        part.sx,part.sy,part.sz=sx,sy,sz
    end
end

local function paint(xf,meshType,part,shape,k,power,r,g,b,a,tex)
    local params=part.shape~=shape or part.k~=k
    local color=part.r~=r or part.g~=g or part.b~=b or part.a~=a
    if not params and not color and part.power==power then return end
    local mesh=component:call(gameObject:call(xf),meshType)
    assert(mesh and mesh:get_address()==part.renderer,'Stage renderer changed')
    if params then
        float4:call(mesh,0,part.params,Vector4f.new(0,shape,k,tex and 1 or 0))
        part.shape,part.k=shape,k
    end
    if color then
        float4:call(mesh,0,part.color,Vector4f.new(r,g,b,a))
        part.r,part.g,part.b,part.a=r,g,b,a
    end
    if part.power~=power then
        mesh:call('setMaterialFloat',0,part.gain,power)
        part.power=power
    end
end

function M.draw(row,anchor,time,loops,options,clip,actor)
    local score,parts,data=row.score,row.model.effects,row.data
    if #score.props>0 and (options.hide_ui or row.hideOutline) then
        Virtual.prop_outline(row,options.hide_ui)
    end
    local motion=Clip.cursor(clip,time+loops*score.period)
    local frame=math.min(score.frames-1,math.floor(motion*30))
    local nextFrame=frame+1
    local f=motion*30-frame
    if nextFrame>=score.frames then
        nextFrame=clip.motion_loop and math.floor(clip.motion_loop*30+.5) or frame
        nextFrame=math.min(nextFrame,score.frames-1)
        if clip.motion_end then f=f/math.max(.0001,clip.motion_end*30-frame) end
    end
    f=math.min(1,f)
    local lightTime=time
    -- For incommensurate scores, keep bursts on the dancer's step after a wrap.
    if loops>0 and math.abs(Clip.cursor(clip,time)-motion)>.034 then lightTime=motion end
    local main=score.samples-(score.exitFrames or 0)
    local light=math.min(main,math.floor(lightTime*30)+1)
    if row.exitFrame then light=main+row.exitFrame end
    local power=options.effect_brightness*.0038
    local count=#score.props
    -- Unattached lights have discrete 30 Hz samples. Props still interpolate
    -- and live sockets still move between two identical light samples.
    local sameLights=not row.links and light==row.light and power==row.power
        and Q.distance(anchor.origin,row.origin)<.00001 and Q.angle(anchor.yaw,row.yaw)<.001
    if sameLights and (count==0 or motion==row.motion) then return end
    row.motion,row.light,row.power,row.origin,row.yaw=motion,light,power,anchor.origin,anchor.yaw
    local bind,targets,tips
    if row.links and actor then
        bind,targets,tips=attachments(row,actor,anchor,frame,nextFrame,f,light,lightTime*30-light+1)
    end
    local active,start=0,0
    if not sameLights and light>0 and power>0 then
        active,start=string.unpack('<I4',data,row.offsets[light])
    end
    local needed=count+(sameLights and 0 or math.max(active,row.active or 0))
    if needed==0 then row.active=0;return end
    if not position then methods() end
    local transforms=Virtual.effect_transforms(row,needed)
    local meshType=sdk.typeof('via.render.Mesh')
    local at=1+frame*count*40
    for i=1,count do
        local part=parts[i]
        local x,y,z,qx,qy,qz,qw,sx,sy,sz,nextPos=string.unpack('<ffffffffff',data,at)
        at=nextPos
        local hide=row.exitFrame and row.exitFrame>2 and score.props[i].hideOnExit
        local xf=transforms[i]
        if show(xf,part,sx~=0 and not hide) then
            local desc=score.props[i]
            if f>0 and nextFrame~=frame then
                local offset=1+(nextFrame*count+i-1)*40
                local a,b,c,u,v,w,r,l,m,n=string.unpack('<ffffffffff',data,offset)
                if l~=0 then
                    x,y,z=x+(a-x)*f,y+(b-y)*f,z+(c-z)*f
                    sx,sy,sz=sx+(l-sx)*f,sy+(m-sy)*f,sz+(n-sz)*f
                    local q=Q.slerp({x=qx,y=qy,z=qz,w=qw},{x=u,y=v,z=w,w=r},f)
                    qx,qy,qz,qw=q.x,q.y,q.z,q.w
                end
            end
            local base=bind and bind(desc.socket,desc.support) or anchor
            if desc.grip and targets and targets[desc.socket] then
                local q={x=qx,y=qy,z=qz,w=qw}
                base={origin=targets[desc.socket],yaw=anchor.yaw}
                local p=Q.rotate(q,{x=0,y=-desc.grip,z=0})
                x,y,z=p.x,p.y,p.z
                local tip=Q.rotate(q,{x=0,y=desc.tip-desc.grip,z=0})
                tips[desc.socket]=Q.add(base.origin,Q.rotate(base.yaw,tip))
            end
            place(xf,part,base,x,y,z,qx,qy,qz,qw,sx,sy,sz)
            if not part.power then
                local c=part.tint
                paint(xf,meshType,part,22,0,.31,c[1],c[2],c[3],c[4] or 1,part.textured)
            end
        end
    end
    if sameLights then return end
    at=start
    local keys=at+active*60
    for i=1,active do
        local x,y,z,qx,qy,qz,qw,w,h,shape,k,r,g,b,a,nextPos=string.unpack('<fffffffffffffff',data,at)
        at=nextPos
        local part=parts[count+i]
        local xf=transforms[count+i]
        if show(xf,part,w>0 and h>0 and a>.0001) then
            local base=bind and bind(string.unpack('<i2',data,keys+2*(i-1)),nil,true) or anchor
            -- Give both ends of a line room for the shader's soft caps.
            -- k is the fraction of the expanded half-length used by one cap.
            if shape==2 then
                local pad=.72*h
                w=w+pad
                k=pad/w
            end
            place(xf,part,base,x,y,z,qx,qy,qz,qw,w,h,1)
            paint(xf,meshType,part,shape,k,power,r,g,b,a)
        end
    end
    for i=active+1,row.active or 0 do show(transforms[count+i],parts[count+i],false) end
    row.active=active
end

return M
