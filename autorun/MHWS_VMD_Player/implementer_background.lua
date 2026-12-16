local Q=require('MHWS_VMD_Player.body_foot_orientation')
local M={}

function M.frame(track,time)
    local frame=math.max(0,math.min(track.frame_count-1,math.floor(time*track.fps+1e-6)))
    return frame//track.frames_per_atlas+1,frame%track.frames_per_atlas,frame
end

function M.layout(eye,rotation,fov,aspect,actor,source_aspect)
    local forward=Q.rotate(rotation,{x=0,y=0,z=-1})
    local delta=Q.sub(actor,eye)
    local depth=math.max(.5,delta.x*forward.x+delta.y*forward.y+delta.z*forward.z+2)
    local height=2*depth*math.tan(math.rad(fov)/2)*1.01
    local width=height*aspect
    if width/height>source_aspect then height=width/source_aspect else width=height*source_aspect end
    return Q.add(eye,{x=forward.x*depth,y=forward.y*depth,z=forward.z*depth}),width,height
end

local function holder(plan,kind,path)
    local resource=assert(sdk.create_resource('via.render.'..kind..'Resource',path),'Background resource missing: '..path)
    plan.resources[#plan.resources+1]=resource
    return assert(resource:create_holder('via.render.'..kind..'ResourceHolder')):add_ref()
end

function M.release(plan)
    for _,resource in ipairs(plan.resources) do resource:release() end
    plan.resources={}
end

local function object(plan,name)
    local manager=sdk.get_native_singleton('via.SceneManager')
    local scene=sdk.call_native_func(manager,sdk.find_type_definition('via.SceneManager'),'get_CurrentScene')
    if not scene or scene:get_address()~=plan.scene then return end
    local go=scene:call('findGameObject(System.String)',name or plan.object_name)
    if go and go:call('get_Valid') and (name or go:get_address()==plan.id) then return go end
end

-- Request resources before creating the mesh. A cold component can report ready
-- with zero materials and retain that empty table for its entire lifetime.
function M.prepare(raw)
    assert(raw.fps>0 and raw.frame_count>0 and raw.frames_per_atlas>0,'Invalid background timing')
    local plan={track=raw,object_name='MHWS VMD Background',resources={},textures={}}
    local ok,why=pcall(function()
        plan.mesh=holder(plan,'Mesh',raw.mesh)
        plan.material=holder(plan,'MeshMaterial',raw.material)
        for i,path in ipairs(raw.atlases) do
            plan.textures[i]=holder(plan,'Texture',path)
        end
    end)
    if not ok then M.release(plan);error(why,0) end
    return plan
end

function M.capture_exposure(plan,compensation,studio_ev)
    local camera_go=assert(sdk.get_primary_camera()):call('get_GameObject')
    local tone=camera_go:call('getComponent(System.Type)',sdk.typeof('via.render.ToneMapping'))
    if tone then
        local auto=tone:call('getAutoExposure')
        local ev=tone:call('get_EV')
        local use_auto=tone:call('get_UseAutoExposure')
        local fixed=sdk.find_type_definition('via.render.ToneMapping.AutoExposure'):get_field('FixedEnable'):get_data(nil)
        -- queryRealEV includes the main camera's offset. Lower EV brightens the subject.
        plan.exposure={id=tone:get_address(),camera=camera_go:call('get_Name'),auto=auto,ev=ev,
            local_exposure=tone:call('get_EnableLocalExposure'),mode=use_auto and fixed or auto,
            fixed_ev=use_auto and (studio_ev or tone:call('queryRealEV')-(compensation or 0)) or ev}
    end
end

function M.bind(plan,studio)
    local manager=sdk.get_native_singleton('via.SceneManager')
    local scene=assert(sdk.call_native_func(manager,sdk.find_type_definition('via.SceneManager'),'get_CurrentScene'))
    plan.scene=scene:get_address()
    if not studio then M.capture_exposure(plan,plan.track.exposure_compensation) end
    assert(not scene:call('findGameObject(System.String)',plan.object_name),'Background already present')
    local go=assert(sdk.find_type_definition('via.GameObject'):get_method('create(System.String)'):call(nil,plan.object_name))
    plan.id=go:get_address()
    go:call('set_DrawSelf',false)
    local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
    if not mesh then mesh=assert(go:call('createComponent(System.Type)',sdk.typeof('via.render.Mesh'))) end
    mesh:call('setMesh',plan.mesh)
    mesh:call('set_Material',plan.material)
    M.display_only(mesh)
    return plan
end

function M.display_only(mesh)
    for _,name in ipairs({'DrawShadowCast','DrawFarCascadeShadowCast','DrawGlobalSparseShadow',
        'DrawRaytracing','DrawSignedDistanceField','DrawVoxelize','DrawEnvmap','DrawDepthBlocker',
        'DrawDepthOcclusion','DrawOccluder','DrawLateOccluder','Occluder'}) do
        mesh:call('set_'..name,false)
    end
    mesh:call('set_FrustumCulling',false)
end

function M.apply(plan,time,actor)
    local go=assert(object(plan),'Background scene or object changed')
    local mesh=assert(go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh')))
    if not mesh:call('get_ReadyToDraw') then return false end
    if not plan.slots then
        local count=mesh:call('get_MaterialNum')
        if count~=plan.track.frames_per_atlas then
            -- On a cold load ReadyToDraw can precede the material table.
            plan.wait_since=plan.wait_since or os.clock()
            if os.clock()-plan.wait_since<2 then return false end
            error('Background material count '..tostring(count)..', expected '..plan.track.frames_per_atlas)
        end
        plan.slots={}
        for i=0,plan.track.frames_per_atlas-1 do
            local name=assert(mesh:call('getMaterialName',i))
            local frame=assert(tonumber(name:match('Background_(%d+)$')),'Background material name mismatch')
            local texture
            for j=0,mesh:call('getMaterialTextureNum',i)-1 do
                if mesh:call('getMaterialTextureName',i,j)=='EmissiveMap' then texture=j;break end
            end
            plan.slots[frame]={index=i,texture=assert(texture,'Background emission map missing')}
            mesh:call('setMaterialsEnable',i,false)
        end
    end
    local atlas,tile,frame=M.frame(plan.track,time)
    if frame~=plan.frame then
        local slot=assert(plan.slots[tile])
        mesh:call('setMaterialTexture',slot.index,slot.texture,assert(plan.textures[atlas]))
        if plan.tile~=nil and plan.tile~=tile then mesh:call('setMaterialsEnable',plan.slots[plan.tile].index,false) end
        mesh:call('setMaterialsEnable',slot.index,true)
        plan.frame,plan.tile=frame,tile
    end
    local cam=assert(sdk.get_primary_camera())
    local camera_go=cam:call('get_GameObject')
    M.apply_exposure(plan,camera_go)
    local xf=camera_go:call('get_Transform')
    local output=camera_go:call('getComponent(System.Type)',sdk.typeof('via.render.RenderOutput'))
    if output then mesh:call('set_RenderOutputID',output:call('get_RenderOutputID')) end
    local p,q=assert(Q.vec(xf:call('get_Position'))),assert(Q.quat(xf:call('get_Rotation')))
    local projection=cam:call('get_ProjectionMatrix')
    local aspect=math.abs(projection[1].y/projection[0].x)
    local target,width,height=M.layout(p,q,cam:call('get_FOV'),aspect,actor,plan.track.aspect)
    local panel=go:call('get_Transform')
    panel:call('set_Position',Vector3f.new(target.x,target.y,target.z))
    panel:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
    panel:call('set_LocalScale',Vector3f.new(width,height,1))
    go:call('set_DrawSelf',true)
    return true
end

function M.apply_exposure(plan,camera_go)
    if not plan.exposure then return end
    local tone=camera_go:call('getComponent(System.Type)',sdk.typeof('via.render.ToneMapping'))
    assert(tone and tone:get_address()==plan.exposure.id,'Background exposure camera changed')
    -- The counter-exposed emissive backdrop must not drive the subject's meter.
    tone:call('setAutoExposure',plan.exposure.mode)
    tone:call('set_EV',plan.exposure.fixed_ev+0.0)
    tone:call('set_EnableLocalExposure',false)
end

function M.restore(plan)
    local go=plan.id and object(plan)
    if go then
        go:call('set_DrawSelf',false)
        sdk.find_type_definition('via.GameObject'):get_method('destroy(via.GameObject)'):call(nil,go)
    end
    plan.id=nil
    M.release(plan)
    M.restore_exposure(plan)
end

function M.restore_exposure(plan)
    local saved=plan.exposure
    if saved then
        local camera_go=object(plan,saved.camera)
        local tone=camera_go and camera_go:call('getComponent(System.Type)',sdk.typeof('via.render.ToneMapping'))
        if tone and tone:get_address()==saved.id then
            tone:call('setAutoExposure',saved.auto)
            tone:call('set_EV',saved.ev+0.0)
            tone:call('set_EnableLocalExposure',saved.local_exposure)
        end
        plan.exposure=nil
    end
end

return M
