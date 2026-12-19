-- Unity evaluates sockets, animated props and particle history at bake time.
-- Keep the packed data on the song and read just the two active frame ranges.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Clip=require('WildsDanceStudio.implementer_clip')
local Virtual=require('WildsDanceStudio.virtual_dancer')
local M={}

function M.prepare(row,score,path)
    local file=assert(io.open((path:gsub('[^/]+$','stage.bin')),'rb'))
    local data=file:read('a')
    file:close()
    local parts={}
    for i,p in ipairs(score.props) do
        parts[i]={kind=p.kind,material=p.material,tint=p.color,textured=p.material~='Stage'}
    end
    local offsets={}
    local at=1+40*#parts*score.frames
    for i=1,score.samples do
        offsets[i]=at
        local count=string.unpack('<I4',data,at)
        assert(count<=score.peak,'Inconsistent stage light count')
        at=at+4+count*60
    end
    assert(at==#data+1,'Inconsistent stage track size')
    row.data,row.score,row.offsets=data,score,offsets
    for i=1,score.peak do parts[#parts+1]={kind='light',material='Stage'} end
    Virtual.prepare_effects(row,'Art/WildsDanceStudio/Fortnite/',parts)
end

local function target(scene,part,visible)
    if not visible and not part.visible then return end
    local go=scene:call('findGameObject(System.String)',part.name)
    assert(go and go:call('get_Valid') and go:get_address()==part.id,'Stage object unavailable')
    if visible~=part.visible then go:call('set_DrawSelf',visible);part.visible=visible end
    if visible then return go end
end

local function place(go,part,anchor,x,y,z,qx,qy,qz,qw,sx,sy,sz)
    local xf=go:call('get_Transform')
    local p=Q.add(anchor.origin,Q.rotate(anchor.yaw,{x=x,y=y,z=z}))
    local q=Q.mul(anchor.yaw,{x=qx,y=qy,z=qz,w=qw})
    xf:call('set_Position',Vector3f.new(p.x,p.y,p.z))
    xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
    xf:call('set_LocalScale',Vector3f.new(sx,sy,sz))
end

local function paint(go,part,shape,k,power,r,g,b,a,tex)
    local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
    assert(mesh and mesh:get_address()==part.renderer,'Stage renderer changed')
    mesh:call('setMaterialFloat4',0,part.params,Vector4f.new(0,shape,k,tex and 1 or 0))
    mesh:call('setMaterialFloat4',0,part.color,Vector4f.new(r,g,b,a))
    if part.power~=power then
        mesh:call('setMaterialFloat',0,part.gain,power)
        part.power=power
    end
end

function M.draw(row,anchor,time,loops,options,clip)
    local score,parts,data=row.score,row.model.effects,row.data
    local motion=Clip.cursor(clip,time+loops*score.period)
    local frame=math.min(score.frames-1,math.floor(motion*30))
    local lightTime=time
    -- For incommensurate scores, keep bursts on the dancer's step after a wrap.
    if loops>0 and math.abs(Clip.cursor(clip,time)-motion)>.034 then lightTime=motion end
    local light=math.min(score.samples,math.floor(lightTime*30)+1)
    local power=options.effect_brightness*.0038
    if frame==row.frame and light==row.light and power==row.power
        and Q.distance(anchor.origin,row.origin)<.00001 and Q.angle(anchor.yaw,row.yaw)<.001 then return end
    row.frame,row.light,row.power,row.origin,row.yaw=frame,light,power,anchor.origin,anchor.yaw
    local scene=Virtual.effect_scene(row)
    local count=#score.props
    local at=1+frame*count*40
    for i=1,count do
        local part=parts[i]
        local x,y,z,qx,qy,qz,qw,sx,sy,sz,nextPos=string.unpack('<ffffffffff',data,at)
        at=nextPos
        local go=target(scene,part,sx~=0)
        if go then
            place(go,part,anchor,x,y,z,qx,qy,qz,qw,sx,sy,sz)
            if not part.power then
                local c=part.tint
                paint(go,part,22,0,.31,c[1],c[2],c[3],1,part.textured)
            end
        end
    end
    local active=0
    if light>0 and power>0 then active,at=string.unpack('<I4',data,row.offsets[light]) end
    for i=1,active do
        local x,y,z,qx,qy,qz,qw,w,h,shape,k,r,g,b,a,nextPos=string.unpack('<fffffffffffffff',data,at)
        at=nextPos
        local part=parts[count+i]
        local go=target(scene,part,w>0 and h>0 and a>.0001)
        if go then
            place(go,part,anchor,x,y,z,qx,qy,qz,qw,w,h,1)
            paint(go,part,shape,k,power,r,g,b,a)
        end
    end
    for i=active+1,row.active or 0 do target(scene,parts[count+i],false) end
    row.active=active
end

return M
