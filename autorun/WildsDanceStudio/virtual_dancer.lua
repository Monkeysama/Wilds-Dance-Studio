-- Build a display object without the character prefab's gameplay components.
local Rig=require('WildsDanceStudio.implementer_rig')
local Secondary=require('WildsDanceStudio.virtual_secondary')
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Wings=require('WildsDanceStudio.virtual_wings')
local Background=require('WildsDanceStudio.implementer_background')
local Nocturne=require('WildsDanceStudio.nocturne')
local Sets=require('WildsDanceStudio.stage_sets')
local prefs=require('WildsDanceStudio.playback_controls').global
local M={catalog=require('WildsDanceStudio.virtual_catalog')}
local name='WDS Virtual Dancer'

local function scene()
    local manager=sdk.get_native_singleton('via.SceneManager')
    return sdk.call_native_func(manager,sdk.find_type_definition('via.SceneManager'),'get_CurrentScene')
end

local function holder(m,t,path)
    local resource=assert(sdk.create_resource(t,path),'Model unavailable')
    m.resources[#m.resources+1]=resource
    local h=assert(resource:create_holder(t..'Holder'),'Model unavailable'):add_ref()
    assert(h:call('get_ResourcePath')==path,'Model unavailable')
    return h
end

-- A bare mesh has no idle animation. Relax the open bind jaw and straight
-- claws, using the bend axes of the original Congalala. The dance controls
-- the hands and tail base, so only pose their undriven children here.
local function rest(xf)
    local function bend(key,degrees,x,y,z)
        local j=xf:call('getJointByName',key)
        if not j then return end
        local half=math.rad(degrees)*.5
        local s=math.sin(half)
        j:call('set_LocalRotation',Quaternion.new(math.cos(half),x*s,y*s,z*s))
    end
    bend('Jaw',12,1,0,0)
    bend('Tongue0',5,1,0,0)
    bend('Tongue1',-18,1,0,0)
    for _,k in ipairs({'L_','R_'}) do
        local sign=k=='L_' and 1 or -1
        for _,finger in ipairs({'IndexH','MiddleH','RingH'}) do
            bend(k..finger..'1',34,0,sign,0)
            bend(k..finger..'2',47,0,sign,0)
        end
        bend(k..'ThumbH1',28,0,0,sign)
        bend(k..'ThumbH2',36,0,0,sign)
    end
    for i=4,11 do bend('Tail'..i,i<8 and 5 or 19,1,0,0) end
end

-- The bundled catalog has Chinese names. Cache only text from the game's English messages.
local english={}
local label,message,language
local function english_name(id)
    if not language then
        label=sdk.find_type_definition('app.EnemyDef'):get_method('EnemyName(app.EnemyDef.ID)')
        message=sdk.find_type_definition('via.gui.message'):get_method('get(System.Guid, via.Language)')
        language=sdk.find_type_definition('via.Language'):get_field('English'):get_data(nil)
    end
    return message:call(nil,label:call(nil,id),language)
end

function M.display_name(asset,lang)
    if lang~='en' then return asset.name end
    if asset.code=='Em0022_00_1' then return 'Furious Rajang' end
    if asset.name=='未命名' then return 'Unnamed' end
    local id=asset.id
    if not english[id] then
        local ok,text=pcall(english_name,id)
        english[id]=ok and text and text~='' and not text:find('#Rejected#',1,true) and text or asset.code
    end
    return english[id]
end

function M.filter(kind,query)
    local rows={}
    local key=query:lower()
    local id=key:match('^%d%d?%d?$') and tonumber(key)
    for _,a in ipairs(M.catalog) do
        if (kind=='All' or a.kind==kind or kind=='Wildlife' and a.kind=='Fish')
            and (id==a.id or not id and (a.name:find(key,1,true) or a.code:lower():find(key,1,true))) then
            rows[#rows+1]=a
        end
    end
    return rows
end

function M.selection(asset,label)
    return {name=label,kind='Virtual',code=asset.code,monster=true,virtual=true,asset=asset,family=asset.family}
end

function M.check_quest()
    local mission=sdk.get_managed_singleton('app.MissionManager')
    if mission and (mission:call('get_IsFixQuestFinish') or mission:call('get_IsQuestEndShowing')
        or mission:call('get_IsQuestResult')) then error('Quest ended',0) end
end

function M.prepare(row,slot)
    M.check_quest()
    local asset=row.asset
    assert(not asset.reason,asset.reason)
    if asset.addon then
        local catalog=sdk.get_managed_singleton('app.EnemyManager'):call('get_Catalog')
        local list=catalog:get_field('_EnemyPackagePrefabList')
        local item=list:get_size()>asset.id and list:get_element(asset.id)
        assert(item and item:call('get_ResourcePath'):find('/'..asset.code..'_pkg.pfb',1,true),'Add-on missing')
    end
    local sc=assert(scene(),'Scene loading')
    local viewer=assert(Rig.player(),'Hunter changed')
    local objectName=slot and slot>1 and name..' '..slot or name
    assert(not sc:call('findGameObject(System.String)',objectName),'Virtual dancer already present')
    local path='Art/Model/Character/'..asset.path
    local m={name=objectName,scene=sc:get_address(),viewer=viewer:get_address(),start=os.clock(),resources={}}
    row.model=m
    m.mesh=holder(m,'via.render.MeshResource',path..'.mesh')
    m.material=holder(m,'via.render.MeshMaterialResource',asset.material or path..'.mdf2')
    if Wings[row.code] then
        local cache={}
        local function shared(t,p)
            if not cache[p] then cache[p]=holder(m,t,p) end
            return cache[p]
        end
        m.wings={}
        for i,spec in ipairs(Wings[row.code]) do
            m.wings[i]={name=objectName..' Wing '..i,scene=m.scene,spec=spec,
                mesh=shared('via.render.MeshResource',spec.path..'.mesh'),
                material=shared('via.render.MeshMaterialResource',spec.material or spec.path..'.mdf2')}
        end
    end
end

local function resolve(m)
    if not m or not m.id then return end
    local sc=scene()
    if not sc or sc:get_address()~=m.scene then return end
    local go=sc:call('findGameObject(System.String)',m.name)
    if go and go:call('get_Valid') and go:get_address()==m.id then return go:call('get_Transform') end
end

function M.resolve(row)return resolve(row.model) end

-- Keep the mesh origin and its render bounds in the same slot as its
-- skeleton. Only our hidden display object may be placed this way.
function M.place(row,position)
    local xf=assert(resolve(row.model),'Dancer unavailable')
    xf:call('set_Position',Vector3f.new(position.x,position.y,position.z))
end

local function destroy(m)
    local xf=resolve(m)
    if xf then
        local go=xf:call('get_GameObject')
        go:call('set_DrawSelf',false)
        sdk.find_type_definition('via.GameObject'):get_method('destroy(via.GameObject)'):call(nil,go)
    end
end

local function release_slot(slot)
    if slot.key then destroy(slot.key) end
    if slot.fill then destroy(slot.fill) end
    if slot.rim then destroy(slot.rim) end
    if slot.shade then destroy(slot.shade) end
end

-- The hunter's hidden silhouette otherwise shows through a solid vehicle.
-- Only restore a component that we actually disabled on this camera.
function M.prop_outline(row,hide)
    if hide==row.hideOutline then return end
    row.hideOutline=hide
    if hide then
        local camera=sdk.get_primary_camera()
        local go=camera and camera:call('get_GameObject')
        local outline=go and go:call('getComponent(System.Type)',sdk.typeof('via.render.Outline'))
        if outline and outline:call('get_Enabled') and outline:call('get_OnlyDrawHiddenPart') then
            row.outline={scene=row.model.scene,id=go:get_address(),name=go:call('get_Name'),
                component=outline:get_address()}
            outline:call('set_Enabled',false)
        end
    elseif row.outline then
        local xf=resolve(row.outline)
        local go=xf and xf:call('get_GameObject')
        local outline=go and go:call('getComponent(System.Type)',sdk.typeof('via.render.Outline'))
        if outline and outline:get_address()==row.outline.component then outline:call('set_Enabled',true) end
        row.outline=nil
    end
end

function M.destroy(row)
    if not row.model then return end
    if row.outline then M.prop_outline(row,false) end
    for _,effect in ipairs(row.model.effects or {}) do destroy(effect) end
    for _,slot in ipairs(row.model.slots or {}) do release_slot(slot) end
    for _,wing in ipairs(row.model.wings or {}) do destroy(wing) end
    destroy(row.model)
    for _,resource in ipairs(row.model.resources) do resource:release() end
    row.model=nil
end

local function load_mesh(m,viewer,size,elapsed,row)
    if not m.id then
        local sc=scene()
        assert(sc and sc:get_address()==m.scene,'Scene loading')
        assert(not sc:call('findGameObject(System.String)',m.name),'Virtual dancer already present')
        local go=assert(sdk.find_type_definition('via.GameObject'):get_method('create(System.String)'):call(nil,m.name))
        m.id=go:get_address()
        go:call('set_DrawSelf',false)
        local p=viewer:call('get_Position')
        local xf=go:call('get_Transform')
        xf:call('set_Position',Vector3f.new(p.x,p.y,p.z))
        if m.spec then
            local s=m.spec.s
            xf:call('set_LocalScale',Vector3f.new(s.x*size,s.y*size,s.z*size))
        elseif size~=1 then xf:call('set_LocalScale',Vector3f.new(size,size,size)) end
        local mesh=assert(go:call('createComponent(System.Type)',sdk.typeof('via.render.Mesh')))
        m.renderer=mesh:get_address()
        mesh:call('setMesh',m.mesh)
        return false
    end
    local xf=assert(resolve(m),'Dancer unavailable')
    local mesh=xf:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
    assert(mesh and mesh:get_address()==m.renderer,'Dancer unavailable')
    if not mesh:call('get_MeshReady') then return false end
    local root=xf
    if row then
        if not mesh:call('get_HasJoint') then return false end
        root=xf:call('getJointByName','root')
        if not root or not (xf:call('getJointByName','Hip') or xf:call('getJointByName','Chest_2')) then return false end
    end
    -- A pending Mesh can report an inverted AABB. Require the requested
    -- mesh and the same built skeleton across updates before entering the
    -- native material setter. A Lua pcall cannot recover an access violation.
    if not m.bound then
        local active=mesh:call('getMesh')
        if not active then return false end
        assert(active:call('get_ResourcePath')==m.mesh:call('get_ResourcePath'),'Skeleton changed')
        local box=mesh:call('get_ModelLocalAABB')
        local lo,hi=box.minpos,box.maxpos
        if lo.x>hi.x or lo.y>hi.y or lo.z>hi.z or (row and (lo.x==hi.x or lo.y==hi.y or lo.z==hi.z)) then return false end
        if m.root~=root:get_address() then
            m.root,m.built=root:get_address(),elapsed
            return false
        end
        -- Keep the same settling period and mesh as the isolated Lagiacrus
        -- preflight. The old immediate setter crashed inside the renderer.
        if row and row.code=='Em0046_00_0' then
            if elapsed-m.built<.8 then return false end
            local count=0
            for _ in pairs(xf:call('get_Joints')) do count=count+1 end
            assert(count==313 and math.abs(hi.z-lo.z-row.asset.span)<.01,'Skeleton changed')
        end
        mesh:call('set_Material',m.material)
        m.bound=true
        return false
    end
    if not mesh:call('get_MaterialReady') or not mesh:call('get_MaterialLinked') or not mesh:call('get_ReadyToDraw')
        or mesh:call('get_MaterialNum')==0 then return false end
    local material=mesh:call('get_Material')
    assert(material and material:call('get_ResourcePath')==m.material:call('get_ResourcePath'),'Model unavailable')
    if row and row.code=='Em0046_00_0' then assert(mesh:call('get_MaterialNum')==11,'Model unavailable') end
    if m.spec and m.spec.right then
        for i=0,mesh:call('getMaterialVariableNum',0)-1 do
            if mesh:call('getMaterialVariableName',0,i)=='R_hane' then
                mesh:call('setMaterialFloat',0,i,m.spec.right+0.0)
                break
            end
        end
    end
    return xf
end

local function loading_viewer(m)
    local viewer=Rig.player()
    assert(viewer and viewer:get_address()==m.viewer,'Hunter changed')
    local elapsed=os.clock()-m.start
    assert(elapsed<9,'Model load timed out')
    if elapsed<.1 or sdk.call_native_func(sdk.get_native_singleton('via.ResourceManager'),
        sdk.find_type_definition('via.ResourceManager'),'get_Loading') then return false end
    return viewer,elapsed
end

-- A song can bring its own meshes even in the current scene. Share holders,
-- but create one renderer per independently animated transform and material.
function M.prepare_effects(row,path,parts)
    local prefix=row.alternate and 'WDS Concert B ' or 'WDS Concert '
    local m={scene=assert(scene()):get_address(),viewer=assert(Rig.player()):get_address(),
        name=prefix..'Root',start=os.clock(),resources={},effects=parts,indices={}}
    row.model=m
    local meshes,materials={},{}
    for i,part in ipairs(parts) do
        local kind,mat=part.kind,part.material or 'Concert'
        meshes[kind]=meshes[kind] or holder(m,'via.render.MeshResource',path..kind..'.mesh')
        materials[mat]=materials[mat] or holder(m,'via.render.MeshMaterialResource',path..mat..'.mdf2')
        part.name,part.scene=prefix..i,m.scene
        part.mesh,part.material=meshes[kind],materials[mat]
    end
end

function M.effects_ready(row,limit)
    local m=row.model
    local viewer,elapsed=loading_viewer(m)
    if not viewer then return false end
    if not m.id then
        local sc=M.effect_scene(row)
        assert(not sc:call('findGameObject(System.String)',m.name),'Concert already present')
        local go=assert(sdk.find_type_definition('via.GameObject'):get_method('create(System.String)'):call(nil,m.name))
        m.id=go:get_address()
    end
    local parent=assert(resolve(m),'Concert root unavailable')
    local ready,created=true,0
    -- New children go to the front. Put the frequently used slots first.
    for i=#m.effects,1,-1 do
        local part=m.effects[i]
        if not part.ready then
            if not part.id then
                if created>=(limit or 64) then return false end
                created=created+1
            end
            local xf=load_mesh(part,viewer,1,elapsed)
            if xf then
                xf:call('set_Parent',parent)
                m.indices[xf:get_address()]=i
                local mesh=xf:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
                Background.display_only(mesh)
                for i=0,mesh:call('getMaterialVariableNum',0)-1 do
                    local key=mesh:call('getMaterialVariableName',0,i)
                    if key=='VFX_Param1' or (key=='Ripple_Emit_Pos' and not part.params) then part.params=i end
                    if key=='VFX_Param2' or (key=='Ripple_Color' and not part.color) then part.color=i end
                    if key=='Emissive_Intensity' then part.gain=i end
                end
                assert(part.params and part.color and part.gain,'Concert material unavailable')
                part.ready=true
            else ready=false end
        end
    end
    return ready
end

M.resolve_effect=resolve

function M.effect_scene(row)
    local sc=scene()
    assert(sc and sc:get_address()==row.model.scene,'Scene loading')
    return sc
end

-- Resolve the group once per draw. Only numeric identities survive a frame.
-- Loading order can vary, so never assume sibling order equals score order.
function M.effect_transforms(row,count)
    local m=row.model
    local root=assert(resolve(m),'Concert root unavailable')
    local xf=root:call('get_Child')
    local nextChild=sdk.find_type_definition('via.Transform'):get_method('get_Next')
    local found,remaining={},count
    while remaining>0 do
        local i=assert(xf and m.indices[xf:get_address()],'Concert object unavailable')
        if i<=count then
            found[i]=xf
            remaining=remaining-1
        end
        if remaining>0 then xf=nextChild:call(xf) end
    end
    return found
end

-- A static shell follows the same hidden mesh / material sequence as wing parts.
function M.prepare_studio(row,viewer,members,step_slots)
    local path='Art/WildsDanceStudio/'..(row.theme and 'Scenes/'..row.theme or (row.night and 'Nocturne' or 'WhiteStudio'))..'/'
    local m={name=row.theme and 'WDS '..row.theme or row.night and 'WDS Nocturne' or 'WDS White Studio',scene=assert(scene()):get_address(),viewer=viewer,
        start=os.clock(),resources={}}
    row.model=m
    local shell=path..(row.theme and 'stage' or row.night and 'deck' or 'studio')
    m.plane=holder(m,'via.character.CollisionShapePresetResource','Art/WildsDanceStudio/Scenes/Shared/floor.clsp')
    m.mesh=holder(m,'via.render.MeshResource',shell..'.mesh')
    m.material=holder(m,'via.render.MeshMaterialResource',shell..'.mdf2')
    -- Feathered alpha keeps the underlying grain, seams and reflections visible.
    local shade,shade_material
    if (row.theme or not row.night) and (not row.preview or #members>1) then
        local shared='Art/WildsDanceStudio/Scenes/Shared/shade'
        shade=holder(m,'via.render.MeshResource',shared..'.mesh')
        shade_material=holder(m,'via.render.MeshMaterialResource',shared..'.mdf2')
    end
    if not row.night then row.clearance=5.9 end
    m.slots={}
    for i=1,#members do
        m.slots[i]={}
        if shade and (not row.preview or i>1) then
            m.slots[i].shade={name='WDS Studio Shade '..i,scene=m.scene,mesh=shade,material=shade_material,slot_name='Ambient'}
        end
    end
    -- Reserve only hidden foot effects. Shadows and lamps follow actual occupants.
    if row.night and step_slots then
        members={table.unpack(members)}
        for i=#members+1,step_slots do members[i]={} end
    end
    if row.preview then row.clearance=21
    elseif row.theme then Sets.prepare(row,path,holder,members)
    elseif row.night then Nocturne.prepare(m,path,holder,members) end
end

function M.studio_ready(row)
    local m=row.model
    local viewer,elapsed=loading_viewer(m)
    if not viewer then return false end
    local function prepare(part)
        local xf=load_mesh(part,viewer,1,elapsed)
        if not xf then return false end
        local mesh=xf:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
        local night=row.night and not row.theme and part==m
        local name=part.slot_name or row.theme and 'Ground' or part.effect=='vault' and 'Firmament' or part.effect and 'Electric' or night and 'Nocturne' or 'WhiteStudio'
        assert(mesh:call('getMaterialName',0)==name,'Studio unavailable')
        if night then row.banks=Nocturne.bind(mesh) end
        if row.night then
            Nocturne.bind_light(mesh,part)
            if row.preview and part==m then row.preview.bind(mesh,part) end
        elseif part==m then
            -- The gallery and its pendants share one mesh, with separate material slots.
            row.gallery={}
            for i=0,mesh:call('get_MaterialNum')-1 do
                local material=mesh:call('getMaterialName',i)
                local bank={slot=i,pendant=material=='Opal' or material=='Halo'}
                Nocturne.bind_light(mesh,bank)
                row.gallery[#row.gallery+1]=bank
            end
        end
        Background.display_only(mesh)
        part.ready=true
        return true
    end
    if not m.ready and not prepare(m) then return false end
    for _,slot in ipairs(m.slots) do
        local shade=slot.shade
        if shade and not shade.ready and not prepare(shade) then return false end
    end
    if m.effects then
        local ready=true
        for _,part in ipairs(m.effects) do
            if not part.ready and not prepare(part) then ready=false end
        end
        if not ready then return false end
    end
    row.ready=true
    return true
end

-- Linear RGB tints. Keep the two face lights close to white; the set
-- supplies the stronger colour along the silhouette.
local rims={
    Veranda={1,.50,.28},Garden={1,.56,.22},Rooftop={.33,.53,1},
    Dollhouse={.86,.55,1},Castle={1,.36,.09},Sundown={1,.62,.34},
    Moonlit={.38,.62,1},Festival={1,.39,.22},Dock={.16,.66,1},DanceStudio={.52,.90,1},
    Nocturne={.50,.32,1},['White studio']={.82,.91,1},
}
local lamps={
    {id='key',name='Key',gain=1,cone=65,spread=42,radius=.19,specular=.26},
    {id='fill',name='Fill',gain=.5,cone=76,spread=56,radius=.28,specular=.06},
    {id='rim',name='Rim',gain=.85,cone=48,spread=30,radius=.06,specular=.42},
}
local function studio_lights(row,slot,i,output)
    local m=row.model
    if not m.exposure then return end
    local theme=row.theme
    local cool=theme=='Rooftop' or theme=='Dock' or theme=='Moonlit' or row.night and not theme
    local warm=theme=='Garden' or theme=='Veranda' or theme=='Sundown' or theme=='Castle'
    local colors={
        key=warm and {1,.88,.78} or {1,.94,.88},
        fill=row.preview and {.59,.79,1} or cool and {.77,.87,1} or theme=='Dollhouse' and {1,.86,.95} or {.93,.96,1},
        rim=rims[theme or row.name],
    }
    local wide=slot.r>2.5 and (theme=='Dock' or theme=='Festival')
    local d=math.max(1.5,math.min(wide and 6.5 or 4,slot.h*1.37))
    local ev=m.exposure.fixed_ev
    if m.effects and m.exposure.auto~=m.exposure.mode then ev=ev-.85 end
    local power=slot.r>2.5 and 1.85 or 1.12
    if theme then power=power*(row.preview and .87 or theme=='Veranda' and 1.72 or theme=='Dock' and 1.61 or 1.56) end
    -- Use the actual lamp-to-torso distance so changing elevation does not
    -- also change exposure. Split the old frontal illumination across two lights.
    local base=2.0^ev*d*d*power*(row.night and 1.55 or 1)*.52
    local lights=m.slots[i]
    lights.distance=d
    for _,spec in ipairs(lamps) do
        local kind=spec.id
        local cone=spec.cone+(wide and 8.0 or 0.0)
        local lamp={scene=m.scene,name='WDS Studio '..spec.name..' '..i,width=d*math.tan(math.rad(cone*.5)),
            base=base*(kind=='rim' and not row.night and .42 or spec.gain)}
        assert(not scene():call('findGameObject(System.String)',lamp.name),'Studio unavailable')
        local go=assert(sdk.find_type_definition('via.GameObject'):get_method('create(System.String)'):call(nil,lamp.name))
        lamp.id=go:get_address()
        lights[kind]=lamp
        local light=assert(go:call('createComponent(System.Type)',sdk.typeof('via.render.SpotLight')))
        light:call('set_Cone',cone)
        light:call('set_Spread',spec.spread+(wide and 10.0 or 0.0))
        light:call('set_Falloff',1.0)
        light:call('set_ShadowEnable',false)
        light:call('set_VolumetricScatteringIntensity',0.0)
        light:call('set_Color',Vector3f.new(table.unpack(colors[kind])))
        light:call('set_SpecularScale',spec.specular)
        light:call('set_Radius',(kind=='rim' and 1.85 or 2.5)*d)
        light:call('set_SourceRadius',spec.radius*math.min(d,3))
        light:call('set_Unit',sdk.find_type_definition('via.render.LightPowerUnitType'):get_field('Candela'):get_data(nil))
        if output then light:call('set_RenderOutputID',output:call('get_RenderOutputID')) end
    end
end

-- Project the optical axis onto the stage. A vertical shot has no useful
-- azimuth, so keep the last one instead of swinging the rig overhead.
local function light_heading(row,group,eye,time,camera)
    local back=camera and Q.rotate(camera.q,{x=0,y=0,z=1}) or Q.sub(eye,group.origin)
    local last=row.light_yaw
    if back.x^2+back.z^2<.01 then
        if last then return last end
        back=Q.rotate(group.yaw,{x=0,y=0,z=1})
    end
    local yaw=math.atan(back.x,back.z)
    local dt=time and row.light_clock and time-row.light_clock
    if last and camera and camera.shot==row.shot and dt and dt>0 and dt<.15 then
        local delta=math.atan(math.sin(yaw-last),math.cos(yaw-last))
        if math.abs(delta)<math.rad(35) then yaw=yaw-delta*math.exp(-dt/.065) end
    end
    row.light_yaw,row.light_clock,row.shot=yaw,time,camera and camera.shot
    return yaw
end

local function direction(yaw,angle,elevation)
    local a,h=yaw+math.rad(angle),math.rad(elevation)
    return {x=math.sin(a)*math.cos(h),y=math.sin(h),z=math.cos(a)*math.cos(h)}
end

local function aim_lights(slots,yaw)
    -- Mirror the other lights continuously when the key crosses the lens.
    local side=math.max(-1,math.min(1,-prefs.key_angle/30))
    local directions={key=direction(yaw,prefs.key_angle,prefs.key_height),
        fill=direction(yaw,10*side,8),rim=direction(yaw,180-40*side,35)}
    for _,spec in ipairs(lamps) do
        local kind=spec.id
        local v=directions[kind]
        local q=IK.rotation_between({x=0,y=0,z=-1},{x=-v.x,y=-v.y,z=-v.z})
        local gain=prefs.dancer_light*prefs[kind..'_light']/10000
        for _,lights in ipairs(slots) do
            local p,d=lights.focus,lights.distance
            local lamp=lights[kind]
            local xf=assert(resolve(lamp),'Studio unavailable')
            xf:call('set_Position',Vector3f.new(p.x+d*v.x,p.y+d*v.y,p.z+d*v.z))
            xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
            -- Fade overlapping pools continuously. Coincident dancers share
            -- one lamp's worth of light, distant dancers keep their full key.
            local overlap=1
            for _,other in ipairs(slots) do
                if other~=lights then
                    local dx,dy,dz=other.focus.x-p.x,other.focus.y-p.y,other.focus.z-p.z
                    local along=dx*v.x+dy*v.y+dz*v.z
                    local width=other[kind].width
                    overlap=overlap+math.max(0,1-(dx*dx+dy*dy+dz*dz-.65*along*along)/(width*width))^2
                end
            end
            local brightness=gain/overlap
            if lamp.brightness~=brightness then
                local spot=xf:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('via.render.SpotLight'))
                spot:call('set_Intensity',lamp.base*brightness)
                lamp.brightness=brightness
            end
        end
    end
end

function M.show_studio(row,group,eye,offset,time,levels,camera_pose)
    local xf=assert(resolve(row.model),'Studio unavailable')
    local go=xf:call('get_GameObject')
    local camera=sdk.get_primary_camera():call('get_GameObject')
    Background.apply_exposure(row.model,camera)
    local clearance=row.clearance or (row.night and 14 or 26)
    -- Free followers arrive after the stage has loaded. Give each visible
    -- dancer a separate light rig without reloading the set or the song.
    local slots=row.model.slots
    for i=#slots,#group.points+1,-1 do
        release_slot(slots[i])
        slots[i]=nil
        row.light_time=nil
    end
    local output
    if not row.size or #slots<#group.points then
        output=camera:call('getComponent(System.Type)',sdk.typeof('via.render.RenderOutput'))
        for i=row.size and #slots+1 or 1,#group.points do
            slots[i]=slots[i] or {}
            studio_lights(row,group.points[i],i,output)
        end
    end
    if not row.size then
        local p=group.origin
        xf:call('set_Position',Vector3f.new(p.x,p.y,p.z))
        local q=group.yaw
        xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
        if output then
            local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
            mesh:call('set_RenderOutputID',output:call('get_RenderOutputID'))
        end
        -- Keep the walls nearby. Enlarging the shell for the floor inlay
        -- can put distant ridges inside the set.
        row.size=1
        for _,slot in ipairs(group.points) do
            row.size=math.max(row.size,(Q.distance(slot.origin,p)+slot.r+slot.h)/clearance)
        end
        xf:call('set_LocalScale',Vector3f.new(row.size,row.size,row.size))
        go:call('set_DrawSelf',true)
    end
    for i,lights in ipairs(row.model.slots) do
        local slot=group.points[i]
        -- A paused shot can lose or replace a partner without advancing time.
        if lights.plant~=slot.plant then lights.plant,row.light_time=slot.plant,nil end
        local move=Q.rotate(slot.yaw,slot.offset or offset)
        local p={x=slot.origin.x+move.x*slot.scale,y=slot.origin.y,z=slot.origin.z+move.z*slot.scale}
        if group.pose_delta then p=Q.add(p,group.pose_delta) end
        p.y=p.y+slot.h*.48+(slot.pose_lift or 0)
        lights.focus=p
        local shade=lights.shade
        if shade then
            local part=assert(resolve(shade),'Studio unavailable')
            part:call('set_Position',Vector3f.new(p.x,slot.origin.y+.002+i*.0003,p.z))
            if not shade.visible then
                local r=math.min(2.4,slot.r*(row.theme and 1.12 or .9))
                part:call('set_LocalScale',Vector3f.new(r,1,r))
                part:call('get_GameObject'):call('set_DrawSelf',true)
                shade.visible=true
            end
        end
    end
    if slots[1] and slots[1].key then aim_lights(slots,light_heading(row,group,eye,time,camera_pose)) end
    -- Leave clearance for the near plane even on a very wide camera cut.
    local depth=Q.distance(eye,group.origin)
    if depth>row.size*(row.clearance or row.night and 15 or 30) then
        row.size=depth/clearance
        xf:call('set_LocalScale',Vector3f.new(row.size,row.size,row.size))
    end
    if row.preview then row.preview.draw(row,go,group,prefs,eye,offset)
    elseif row.theme then Sets.draw(row,go,group,time,levels,resolve,prefs,eye)
    elseif row.night then Nocturne.draw(row,go,group,time,levels,resolve,prefs)
    elseif row.model.brightness~=prefs.stage_brightness or row.effects_level~=prefs.effect_brightness then
        local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
        assert(mesh and mesh:get_address()==row.model.renderer,'Studio unavailable')
        for _,bank in ipairs(row.gallery) do
            Nocturne.brightness(mesh,bank,bank.pendant and prefs.effect_brightness or prefs.stage_brightness)
        end
        row.model.brightness,row.effects_level=prefs.stage_brightness,prefs.effect_brightness
    end
end

-- All parts stay hidden until the rig and their materials are ready.
function M.ready(row)
    M.check_quest()
    local m=row.model
    local viewer,elapsed=loading_viewer(m)
    if not viewer then return false end
    local span=row.asset.span
    local size=math.max(1.2,math.min(span,10))/span
    local xf=load_mesh(m,viewer,size,elapsed,row)
    if not xf then return false end
    if m.fx==nil then
        local ok,fx=pcall(Secondary.request,row,xf,holder)
        if not ok then log.info('[WDS] Secondary motion unavailable: '..tostring(fx)) end
        m.fx=ok and fx or false
        if m.fx then return false end
    end
    if m.fx and not Secondary.ready(m.fx,xf:call('get_GameObject')) then return false end
    if m.wings then
        for _,wing in ipairs(m.wings) do
            if not wing.ready then
                assert(xf:call('getJointByName',wing.spec.joint),'Skeleton changed')
                if not load_mesh(wing,viewer,size,elapsed) then return false end
                wing.ready=true
            end
        end
    end
    if row.code=='Em0021_00_0' then rest(xf) end
    return true
end

function M.draw(row,xf,first)
    local wings=row.model.wings
    if wings then
        local scale=xf:call('get_Scale').y
        for _,wing in ipairs(wings) do
            local spec=wing.spec
            local bone=assert(xf:call('getJointByName',spec.joint),'Skeleton changed')
            local part=assert(resolve(wing),'Dancer unavailable')
            local q=Q.quat(bone:call('get_Rotation'))
            local d=Q.rotate(q,spec.p)
            local p=bone:call('get_Position')
            part:call('set_Position',Vector3f.new(p.x+d.x*scale,p.y+d.y*scale,p.z+d.z*scale))
            local r=Q.quat(Q.mul(q,spec.q))
            part:call('set_Rotation',Quaternion.new(r.w,r.x,r.y,r.z))
            if first then part:call('get_GameObject'):call('set_DrawSelf',true) end
        end
    end
    if first then xf:call('get_GameObject'):call('set_DrawSelf',true) end
end

function M.simulate(s,xf,render)
    -- Motion resets local transforms every frame. Give the constraints and
    -- hair our animated pose, then protect the authored channels at render.
    if s.dancer.code=='Em0021_00_0' then rest(xf) end
    render(s,xf)
    Secondary.update(s.secondary,xf:call('get_GameObject'),s.time)
end

return M
