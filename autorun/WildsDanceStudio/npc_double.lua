-- Independent WDS human performers. Retain resource holders, never NPC objects.
local M={}
local Physics=require('WildsDanceStudio.npc_physics')
local Guard,Writer
local function scene()
    return sdk.call_native_func(sdk.get_native_singleton('via.SceneManager'),
        sdk.find_type_definition('via.SceneManager'),'get_CurrentScene')
end
local function component(go,t)
    return go:call('getComponent(System.Type)',sdk.typeof(t))
end
local function create(go,t)
    return go:call('createComponent(System.Type)',sdk.typeof(t))
end
local function constraints(go)
    local jc=component(go,'via.motion.JointConstraints')
    local assets={}
    if jc and jc:call('get_Enabled') then
        for i=0,jc:call('getLayerCount')-1 do
            local layer=jc:call('getLayer',i)
            local res=layer and layer:call('get_JointConstraintsAsset')
            if res then assets[#assets+1]=res:add_ref() end
        end
    end
    return assets
end
-- The motion driver needs a single skeleton with both arms and legs.
-- Some NPCs distribute those joints across separate pieces of equipment.
local function inspect(xf,parts)
    local body,visible
    local function collect(parent,depth)
        local node=parent:call('get_Child')
        while node do
            local go=node:call('get_GameObject')
            local name=go:call('get_Name')
            if name:match('^ch0[0-4]_') then
                local mesh=component(go,'via.render.Mesh')
                if mesh and go:call('get_DrawSelf') and mesh:call('get_Enabled') and mesh:call('get_MeshReady') then
                    local full=node:call('getJointByName','L_Instep') and node:call('getJointByName','L_Hand')
                        and node:call('getJointByName','Spine_1')
                    visible=true
                    if not parts then
                        if full then body=true;return end
                    else
                        local res,mat=mesh:call('getMesh'),mesh:call('get_Material')
                        if res and mat then
                            local p={code=name,mesh=res:add_ref(),material=mat:add_ref(),flags={},jc=constraints(go),
                                physics=Physics.capture(go),parts={}}
                            local count=math.min(mesh:call('getMaterialsEnableCount') or 0,mesh:call('get_MaterialNum') or 0)
                            for i=0,count-1 do p.flags[i]=mesh:call('getMaterialsEnable',i) end
                            for i=0,(mesh:call('getPartsEnableCount') or 0)-1 do p.parts[i]=mesh:call('getPartsEnable',i) end
                            parts[#parts+1]=p
                            if full and (not body or name:match('^ch04_')) then body=#parts end
                        end
                    end
                end
                if depth<3 then collect(node,depth+1) end
            end
            if body and not parts then return end
            node=node:call('get_Next')
        end
    end
    collect(xf,1)
    if not body then return visible and 'Unsupported stand-in skeleton' or 'NPC body not loaded' end
    if parts then parts[1],parts[body]=parts[body],parts[1] end
end

function M.reason(xf)
    local ok,reason=pcall(inspect,xf)
    if ok then return reason end
    return 'NPC body not loaded'
end

local function capture(xf)
    local parts={}
    local reason=inspect(xf,parts)
    if reason then error(reason,0) end
    local root=xf:call('get_GameObject')
    local cs=component(root,'via.motion.CustomSkeleton')
    local handle=cs and cs:call('get_SkeletonResourceHandle')
    local scale=xf:call('get_Scale')
    local spec={scene=scene():get_address(),skeleton=handle and handle:add_ref(),parts=parts,
        scale={x=scale.x,y=scale.y,z=scale.z},jc=constraints(root)}
    parts[1].physics=Physics.merge(parts[1].physics,Physics.capture(root))
    for _,p in ipairs(parts) do if p.physics then spec.physics=true;break end end
    return spec
end

local function find(part)
    if not part.id then return end
    local sc=scene()
    if not sc or sc:get_address()~=part.scene then return end
    local go=sc:call('findGameObject(System.String)',part.name)
    if go and go:get_address()==part.id and go:call('get_Valid') then return go end
end
function M.resolve(row)
    local root=row.objects and row.objects[1]
    local go=root and find(root)
    if go then return go:call('get_Transform') end
end
function M.destroy(row)
    if not row.objects then return end
    for i=#row.objects,1,-1 do
        local part=row.objects[i]
        local ok,err=pcall(function()
            local go=find(part)
            if go then
                go:call('set_DrawSelf',false)
                sdk.find_type_definition('via.GameObject'):get_method('destroy(via.GameObject)'):call(nil,go)
            end
        end)
        if not ok then log.error('[WDS double] cleanup '..tostring(err)) end
    end
    row.objects,row.faceApi,row.weights,row.snapshot=nil,nil,nil,nil
end
local function spawn(row,slot,viewer)
    local spec=row.snapshot
    local sc=assert(scene(),'Scene loading')
    assert(sc:get_address()==spec.scene,'Select NPC again after scene change')
    row.objects={}
    row.started=os.clock()
    local origin=viewer:call('get_Position')
    for i,source in ipairs(spec.parts) do
        local name='WDS_Double_'..slot..'_'..i
        assert(not sc:call('findGameObject(System.String)',name),'Virtual dancer already present')
        local go=assert(sdk.find_type_definition('via.GameObject'):get_method('create(System.String)'):call(nil,name))
        local part={name=name,scene=spec.scene,id=go:get_address(),source=source}
        row.objects[i]=part
        if source.code:match('^ch00_') then row.face_id=part.id end
        go:call('set_DrawSelf',false)
        local xf=go:call('get_Transform')
        xf:call('set_Position',Vector3f.new(origin.x,origin.y,origin.z))
        xf:call('set_Rotation',viewer:call('get_Rotation'))
        local scale=spec.scale
        xf:call('set_LocalScale',Vector3f.new(scale.x,scale.y,scale.z))
        for _,t in ipairs({'via.render.StreamingTextureController','via.render.StreamingMeshController'}) do
            pcall(create,go,t)
        end
        local mesh=assert(create(go,'via.render.Mesh'))
        part.renderer=mesh:get_address()
        mesh:call('setMesh',source.mesh)
        mesh:call('set_Enabled',true)
        if i==1 and spec.skeleton then
            local cs=assert(create(go,'via.motion.CustomSkeleton'))
            cs:call('set_SkeletonResourceHandle',spec.skeleton)
        end
    end
end
local function renderer(part)
    local go=assert(find(part),'Stand-in removed')
    local mesh=component(go,'via.render.Mesh')
    assert(mesh and mesh:get_address()==part.renderer,'Stand-in mesh changed')
    return mesh,go
end
local function add_jc(go,part,extra)
    local assets={}
    for _,list in ipairs({part.source.jc,extra or {}}) do
        for _,asset in ipairs(list) do assets[#assets+1]=asset end
    end
    if #assets==0 then return end
    local jc=assert(create(go,'via.motion.JointConstraints'))
    jc:call('setLayerCount',#assets)
    for i,a in ipairs(assets) do
        local layer=jc:call('getLayer',i-1)
        if not layer then
            layer=sdk.create_instance('via.motion.JointConstraintsLayer'):add_ref()
            jc:call('setLayer',i-1,layer)
        end
        layer:call('set_JointConstraintsAsset',a)
        layer:call('set_BlendRate',1.0)
    end
end
local function ready(part)
    local mesh,go=renderer(part)
    if not mesh:call('get_MeshReady') then return false end
    if not part.linked then
        local box=mesh:call('get_ModelLocalAABB')
        if not box or box.minpos.x>box.maxpos.x then return false end
        if not part.settled then part.settled=true;return false end
        mesh:call('set_Material',part.source.material)
        part.linked=true
        return false
    end
    if not mesh:call('get_MaterialReady') or not mesh:call('get_MaterialLinked') then return false end
    if not part.configured then
        local n=mesh:call('getMaterialsEnableCount') or 0
        local count=mesh:call('get_MaterialNum') or 0
        if n<count and next(part.source.flags) then mesh:call('setMaterialsEnableCount',count);n=count end
        local size=mesh:call('getPartsEnableCount') or 0
        if next(part.source.parts) and size~=#part.source.parts+1 then
            size=#part.source.parts+1
            mesh:call('setPartsEnableCount',size)
        end
        for i,v in pairs(part.source.parts) do if i<size then mesh:call('setPartsEnable',i,v) end end
        local keys=mesh:call('get_BlendShapeChannelNum') or 0
        if keys>0 then
            if not mesh:call('get_BlendShapeEnable') then mesh:call('set_BlendShapeEnable',true) end
            if (mesh:call('get_BlendShapeChannelWeightCount') or 0)<keys then
                mesh:call('set_BlendShapeChannelWeightCount',keys)
            end
        end
        for i,visible in pairs(part.source.flags) do
            if i<n then mesh:call('setMaterialsEnable',i,visible) end
        end
        pcall(mesh.call,mesh,'set_FrustumCulling(System.Boolean)',false)
        pcall(mesh.call,mesh,'set_OcclusionCulling(System.Boolean)',false)
        part.configured=true
    end
    return true
end
local function face(row)
    Guard=Guard or package.loaded['ShapeKeySystem_Core.Guard']
    Writer=Writer or package.loaded['ShapeKeySystem_Core.Writer']
    local channels,values,seen={},{},{}
    if Guard and Guard.mesh_ready and Guard.STABLE_FRAMES and Writer and Writer.limit and Writer.set_weight then
        for _,part in ipairs(row.objects) do
            local mesh=renderer(part)
            local n=mesh:call('get_BlendShapeChannelNum') or 0
            part.keys={}
            for i=0,n-1 do
                local raw=mesh:call('getBlendShapeChannelName(System.UInt32)',i)
                if raw and raw~='' then
                    local name=raw:match('([^.]+)$'):gsub('_[Ll][Oo][Dd]%d+$','')
                    if not seen[name] then
                        channels[#channels+1]={name=name,parts={part.source.code}}
                        seen[name]=true
                    end
                    part.keys[#part.keys+1]={index=i,name=name,raw=raw}
                end
            end
        end
    end
    row.faceApi={actor='double '..row.code,channels=function()return channels end,
        get=function(name)return values[name] end,
        set=function(_,name,value)values[name]=value;return true end,
        release=function(_,name)values[name]=0 end,
        release_all=function()for k in pairs(values) do values[k]=0 end end}
    row.weights=values
end
function M.flush(row)
    if row.placed then
        row.placed=nil
        for _,p in ipairs(row.objects) do Physics.placed(find(p),p.source.physics) end
    end
    if not row.objects or not row.weights or not next(row.weights) then return end
    for _,part in ipairs(row.objects) do
        if part.keys and #part.keys>0 then
            local mesh=renderer(part)
            if Guard.mesh_ready(mesh) then
                part.age=(part.age or 0)+1
                if part.age>=Guard.STABLE_FRAMES then
                    local limit=Writer.limit(mesh)
                    for _,k in ipairs(part.keys) do
                        local v=row.weights[k.name]
                        if v and k.index<limit then Writer.set_weight(mesh,k.index,v,k.raw) end
                    end
                end
            else part.age=0 end
        end
    end
end
function M.advance(row,slot,viewer,resolve)
    if row.prepared then return true end
    if not row.objects then
        row.snapshot=capture(assert(resolve(row.source),'NPC body not loaded'))
        spawn(row,slot,viewer)
        return false
    end
    if os.clock()-row.started>=12 then error('Stand-in loading timeout | '..tostring(row.waiting),0) end
    local all=true
    for _,part in ipairs(row.objects) do
        if not ready(part) then all=false;row.waiting=part.source.code end
    end
    if not all then return false end
    local xf=assert(M.resolve(row),'Dancer unavailable')
    if row.snapshot.physics and not row.skeletonReady then
        for i,p in ipairs(row.objects) do
            local _,go=renderer(p)
            if not Physics.skeleton(go,p.source.physics,i==1) then
                all=false
                row.waiting='Motion '..p.source.code
            end
        end
        if not all then return false end
        row.motion,row.skeletonReady=true,true
    end
    local cog=xf:call('getJointByName','COG')
    if not cog or not xf:call('getJointByName','L_Instep') then
        if row.skeletonReady then error('Unsupported stand-in skeleton',0) end
        row.waiting='COG / L_Instep'
        if not row.motion then
            row.motion=true
            create(xf:call('get_GameObject'),'via.motion.Motion')
        end
        return false
    end
    if not row.linked then
        for i,part in ipairs(row.objects) do
            local mesh,go=renderer(part)
            if i>1 then
                local tr=go:call('get_Transform')
                tr:call('set_Parent',xf)
                tr:call('set_LocalPosition',Vector3f.new(0,0,0))
                tr:call('set_LocalRotation',Quaternion.new(1,0,0,0))
                tr:call('set_LocalScale',Vector3f.new(1,1,1))
                tr:call('set_SameJointsConstraint',true)
            end
            Physics.prepare(go,part.source.physics,i==1)
            add_jc(go,part,i==1 and row.snapshot.jc)
        end
        row.linked=true
        return false
    end
    if row.cog~=cog:get_address() then row.cog=cog:get_address();return false end
    if row.snapshot.physics and not row.physicsBound then
        for _,p in ipairs(row.objects) do
            local _,go=renderer(p)
            Physics.bind(go,p.source.physics)
        end
        row.physicsBound,row.placed=true,true
        return false
    end
    face(row)
    row.prepared=true
    return true
end
function M.show(row)
    if row.shown then return end
    for _,p in ipairs(row.objects) do assert(find(p),'Dancer unavailable'):call('set_DrawSelf',true) end
    row.shown=true
end
return M
