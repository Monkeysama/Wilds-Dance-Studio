-- Discovery runs on the game update thread. Rows contain values only.
local Rig=require('WildsDanceStudio.implementer_rig')
local Q=require('WildsDanceStudio.body_foot_orientation')
local Walk=require('WildsDanceStudio.return_walk')
local Cat=require('WildsDanceStudio.felyne')
local Monster=require('WildsDanceStudio.monsters')
local prefs=require('WildsDanceStudio.playback_controls').global
local Double=require('WildsDanceStudio.npc_double')
local Virtual=require('WildsDanceStudio.virtual_dancer')
local M={kinds={'All','Hunter','Human NPC','Palico','Felyne NPC','Small monster','Large monster','Wildlife','Other NPC'}}
local function singleton(name)return sdk.get_managed_singleton('app.'..name) end
local function method(name,sig)return sdk.find_type_definition(name):get_method(sig) end

-- The two sessions are separate. Solo lobbies can still join multiplayer quests.
function M.solo()
    local net=singleton('NetworkManager')
    local service=net and net:call('get_SessionService')
    if not service or service:call('isVisualLobbyScene_Online')~=false then return false end
    local no_lobby
    for _,key in ipairs({'get_LobbySession','get_QuestSession'}) do
        local slot=service:call(key)
        if not slot or slot:call('get_IsCreateSession')~=false then return false end
        local session=slot:call('get_GetSession')
        if key=='get_LobbySession' then no_lobby=session==nil end
        if session and (session:call('get_Join')~=false or session:call('get_P2pConnectNum')~=0) then return false end
    end
    -- Offline solo can still allow connections and retain an idle Steam quest session.
    return service:call('isSoloOnline') or net:call('get_IsEnableConnectSession')==false
        or (no_lobby and service:call('isJoinSession',true)==false)
end

local function compatible(xf)
    for _,pair in ipairs(Walk.bones) do
        local joint=xf:call('getJointByName',pair[1])
        local parent=joint and joint:call('get_Parent')
        if not parent or parent:call('get_Name')~=pair[2] then return false end
    end
    for _,name in ipairs({'Spine_0','Spine_1','Head','L_UpperArm','R_UpperArm','L_Forearm','R_Forearm','L_Hand','R_Hand'}) do
        if not xf:call('getJointByName',name) then return false end
    end
    return true
end

local function busy(context,palico)
    if palico then return context:call('get_IsBindingTalk') or context:call('get_IsBindingCutscene') end
    local scene=context:call('get_CutsceneInfo')
    local talk=context:call('get_DialogueInfo')
    return scene and (scene:call('get_IsPlayCutscene') or scene:call('get_IsBinding'))
        or talk and talk:call('get_IsTalkingPl')
end

local function palico(restoring)
    local manager=singleton('OtomoManager')
    local info=manager and manager:call('getMasterOtomoInfo')
    if not info or not restoring and not info:call('get_CharacterValid') then return end
    local cat=info:call('get_Character')
    if not cat or not cat:call('get_Valid') or not cat:call('get_IsMasterMyOtomo') then return end
    local go=cat:call('get_GameObject')
    if go and go:call('get_Valid') then return go:call('get_Transform'),cat end
end

local function unavailable(go,context,alone,own)
    if not alone then return 'Solo only' end
    if busy(context,own) or not go:call('get_DrawSelf') or not go:call('get_UpdateSelf')
        or go:call('get_TimeScale')==0 then return 'Busy' end
end

local function npc_at(list,slot,restoring)
    if not list or slot<0 or slot>=list:get_size() then return end
    local info=list:get_element(slot)
    if not info or not restoring and not info:call('get_CharacterValid') then return end
    local go=info:call('get_Object')
    local holder=info:call('get_ContextHolder')
    local context=holder and holder:call('get_Npc')
    if go and context and go:call('get_Valid') then return go:call('get_Transform'),context end
end

local function npc_list()
    local manager=singleton('NpcManager')
    return manager and manager:get_field('_NpcList'),manager
end

local function scan_npcs(add,alone)
    local list,manager=npc_list()
    if not list then return end
    local active=manager:get_field('_NpcIDList_CharacterValid')
    local ids=active:get_field('_Array')
    local getname=method('app.NpcUtil','getNpcName(app.NpcDef.ID)')
    for i=0,active:call('get_Count')-1 do
        -- This collection's indexer returns a reference. The array boxes the actual Int32.
        local slot=ids:get_element(i):get_field('m_value')
        local xf,context=npc_at(list,slot)
        if xf then
            local go=xf:call('get_GameObject')
            local name=getname and getname:call(nil,context:get_field('NpcID'))
            local kind,reason='Human NPC',nil
            if xf:call('getJointByName','L_Thigh_Sub') and xf:call('getJointByName','Tail_00') then
                kind='Felyne NPC'
                if not Cat.compatible(xf) then reason='Not supported' end
            elseif not compatible(xf) then kind,reason='Other NPC','Not supported' end
            local row=add(kind,xf,name,reason or unavailable(go,context,alone))
            row.cat=kind=='Felyne NPC'
            row.slot,row.context=slot,context:get_address()
            if kind=='Human NPC' then
                if alone and prefs.standins then row.standin_reason=Double.reason(xf) end
                local hip=xf:call('getJointByName','Hip'):call('get_Position')
                row.low=hip.y-xf:call('get_Position').y<.75
            end
        end
    end
end

local function enemy_list()
    local manager=singleton('EnemyManager')
    if not manager then return end
    local live=manager:get_field('_EnemyCharacterValidList')
    return live:get_field('_Array'),live:call('get_Count')
end

local function enemy_kind(b)
    if b:call('get_IsBoss') then return 'Large monster' end
    if b:call('get_IsZako') then return 'Small monster' end
    if b:call('get_IsAnimal') then return 'Wildlife' end
end

local function enemy_busy(b)
    return b:call('get_IsDie') or b:call('get_IsCombatPl') or b:call('get_IsCombatEm')
        or b:call('get_IsRide') or b:call('get_IsFly')
end

local function enemy_at(row)
    local list,n=enemy_list()
    if not list then return end
    -- The live array compacts on despawn. Its slot is only a lookup hint.
    for step=0,n-1 do
        local i=(row.slot+step)%n
        local info=list:get_element(i)
        if info and info:call('get_CharacterValid') then
            local b=info:call('get_Browser')
            if b and b:get_address()==row.context and b:call('get_UniqueIndex')==row.unique
                and enemy_kind(b)==row.kind then
                local go=info:call('get_Object')
                row.slot=i
                if go and go:call('get_Valid') then return go:call('get_Transform'),b end
            end
        end
    end
end

local function scan_enemies(add,alone)
    local list,n=enemy_list()
    if not list then return end
    local label=method('app.EnemyDef','EnemyName(app.EnemyDef.ID)')
    local localize=method('via.gui.message','get(System.Guid)')
    for i=0,n-1 do
        local info=list:get_element(i)
        local go=info and info:call('get_CharacterValid') and info:call('get_Object')
        local browser=go and info:call('get_Browser')
        if browser then
            local kind=enemy_kind(browser)
            if kind then
                local enemy_id=browser:call('get_EmID')
                local id=label and label:call(nil,enemy_id)
                local xf=go:call('get_Transform')
                local row=add(kind,xf,id and localize and localize:call(nil,id))
                row.enemy_id=enemy_id
                row.monster,row.slot,row.context,row.unique=true,i,browser:get_address(),browser:call('get_UniqueIndex')
                row.family=Monster.classify(xf)
                if not row.family then row.reason='Not supported'
                elseif not alone then row.reason='Solo only'
                elseif enemy_busy(browser) or not go:call('get_DrawSelf') or not go:call('get_UpdateSelf') then
                    row.reason='Busy'
                end
            end
        end
    end
end

function M.scan()
    local rows={}
    local hunter=Rig.player()
    if not hunter then return rows end
    local origin=hunter:call('get_Position')
    local function add(kind,xf,name,reason)
        local code=xf:call('get_GameObject'):call('get_Name')
        local row={kind=kind,id=xf:get_address(),code=code,name=name and name~='' and name or code,
            distance=Q.distance(xf:call('get_Position'),origin),reason=reason}
        rows[#rows+1]=row
        return row
    end
    local net=singleton('NetworkManager')
    add('Hunter',hunter,net and net:call('SelfUserName'))
    local alone=M.solo()
    local xf,cat=palico()
    if xf then
        local reason=not Cat.compatible(xf) and 'Not supported' or unavailable(xf:call('get_GameObject'),cat,alone,true)
        local row=add('Palico',xf,net and net:call('SelfOtomoName'),reason)
        row.cat,row.context=true,cat:get_address()
    end
    scan_npcs(add,alone)
    scan_enemies(add,alone)
    table.sort(rows,function(a,b)
        if a.distance==b.distance then return a.code<b.code end
        return a.distance<b.distance
    end)
    return rows
end

function M.filter(rows,kind,radius,query)
    local out={}
    local search=query:lower()
    for _,row in ipairs(rows) do
        if (kind=='All' or kind==row.kind) and row.distance<=radius
            and (row.name:lower():find(search,1,true) or row.code:lower():find(search,1,true)) then
            out[#out+1]=row
        end
    end
    return out
end

function M.reason(row,standins)
    if standins and row.kind=='Human NPC' and (not row.reason or row.reason=='Busy') then
        return row.standin_reason
    end
    return row.reason
end

function M.resolve(row,restoring)
    if not row then return Rig.player() end
    if row.double then return Double.resolve(row) end
    if row.virtual then return Virtual.resolve(row) end
    local xf,context
    if row.monster then xf,context=enemy_at(row)
    elseif row.kind=='Palico' then xf,context=palico(restoring)
    else xf,context=npc_at(npc_list(),row.slot,restoring) end
    if xf and xf:get_address()==row.id and context:get_address()==row.context
        and xf:call('get_GameObject'):call('get_Name')==row.code then return xf,context end
end

local requested,next_scan=false,0
function M.request(refresh)
    requested=true
    if refresh then next_scan=0 end
end

function M.update(loading)
    if not requested then return end
    requested=false
    if loading() then M.rows=nil;next_scan=0;return end
    if os.clock()<next_scan then return end
    next_scan=os.clock()+1
    local ok,rows=pcall(M.scan)
    if not ok and not M.error then log.error('[WDS] Dancers: '..tostring(rows)) end
    M.rows=ok and rows or nil
    M.error=not ok and 'Scan failed' or nil
end

-- Only the selected actor is held. Never stop world time, write a world
-- transform or change AI tasks. A native takeover ends the performance.
local function check(xf,context,row,local_stage)
    assert((not row and local_stage) or M.solo(),'Solo only')
    local go=xf:call('get_GameObject')
    if not row or row.double then return go end
    if row.virtual then Virtual.check_quest();return go end
    if row.monster then
        assert(go:call('get_DrawSelf') and go:call('get_UpdateSelf') and not enemy_busy(context),'Monster busy')
    else
        assert(go:call('get_DrawSelf') and go:call('get_UpdateSelf') and not busy(context,row.kind=='Palico'),'NPC busy')
    end
    return go
end

local function rotate_stage(yaw,angle)
    if not angle or angle==0 then return yaw end
    local half=math.rad(angle)*.5
    return Q.mul(yaw,{x=0,y=math.sin(half),z=0,w=math.cos(half)})
end

-- Work and seated animations can put the body far from the actor root.
-- Rotate the dance about that body, freezing the viewer direction at start.
function M.stage(anchor,facing,rig,viewer,angle)
    local center=Q.add(anchor,Q.rotate(facing,rig.cog.position))
    local half=.5*math.atan(center.x-viewer.x,center.z-viewer.z)
    local yaw=rotate_stage({x=0,y=math.sin(half),z=0,w=math.cos(half)},angle)
    local origin=Q.add(center,Q.rotate(yaw,rig.hip))
    origin.y=anchor.y
    return {turn=Q.mul(Q.inverse(facing),yaw),yaw=yaw,origin=origin}
end

local function local_offset(xf,facing,delta)
    local offset=Q.rotate(Q.inverse(facing),delta)
    local scale=xf:call('get_Scale')
    assert(scale and scale.x>0 and scale.y>0 and scale.z>0,'NPC pose unavailable')
    return {x=offset.x/scale.x,y=offset.y/scale.y,z=offset.z/scale.z}
end

-- Offset the visual skeleton only. The original COG is still owned by Rig.restore.
function M.place(s,xf,origin,yaw)
    local turn=Q.mul(Q.inverse(s.facing),yaw)
    if not s.rig.monster then
        local offset=local_offset(xf,s.facing,Q.sub(origin,s.anchor))
        local hip=Q.rotate(turn,s.rig.hip)
        local cog=s.rig.cog
        cog.stage={x=offset.x-hip.x,y=offset.y+cog.position.y,z=offset.z-hip.z}
    end
    s.stage={origin=origin,yaw=yaw,turn=turn}
    s.plant.ground.base_y=origin.y
    s.plant.ground.return_stance=nil
end

local function place_at_hunter(s,viewer,xf,place)
    s.center=Q.vec(viewer:call('get_Position'))
    local q=viewer:call('get_Rotation')
    local yaw=place and place.yaw or rotate_stage(Q.quat({x=0,y=q.y,z=0,w=q.w}),s.dancer.angle)
    M.place(s,xf,place and place.origin or s.center,yaw)
    if not place then M.hide_viewer(s,viewer) end
end

function M.move_pose(s,xf,delta)
    if s.pose_lift and s.pose_lift~=0 then
        delta={x=delta and delta.x or 0,y=(delta and delta.y or 0)+s.pose_lift,z=delta and delta.z or 0}
    end
    if s.rig.monster then
        s.pose_delta=delta
        return
    end
    local cog=s.rig.cog
    if not delta then cog.stage=s.pose_home;return end
    local facing=Q.quat(xf:call('get_Rotation'))
    cog.stage=Q.add(s.pose_home or cog.position,local_offset(xf,facing,delta))
end

function M.hide_viewer(s,viewer)
    local go=viewer:call('get_GameObject')
    if go:call('get_DrawSelf') then
        s.hidden=true
        go:call('set_DrawSelf',false)
        assert(go:call('get_DrawSelf')==false,'Hunter visibility unavailable')
    end
end

function M.restore_viewer(s)
    if not s.hidden then return end
    local viewer=Rig.player()
    if viewer and viewer:get_address()==s.viewer then
        local go=viewer:call('get_GameObject')
        go:call('set_DrawSelf',true)
        assert(go:call('get_DrawSelf'),'Hunter visibility unavailable')
    end
    s.hidden=nil
end

-- Alma uses HunterCharacter even though her identity comes from NpcManager.
-- Let the engine choose a fresh LOD again as soon as the stage is released.
function M.stage_lod(s,go,restore,remote)
    if not s.lod and (not remote or restore) then return end
    local kind=s.lod and s.lod.type or sdk.typeof('app.HunterCharacter')
    local actor=go:call('getComponent(System.Type)',kind)
    local lod=actor and actor:call('get_AnimationLod')
    if not lod then return end
    if not s.lod then s.lod={type=kind,id=lod:get_address()} end
    if lod:get_address()~=s.lod.id then return end
    if restore then
        if s.lod.changed then lod:call('requestApply') end
    elseif lod:call('get_Level')~=0 then
        s.lod.changed=true
        lod:call('applyLodSafe',0)
    end
end

-- Distance fades and visibility triggers still use the actor's original position.
local function stage_mesh(s,go,mesh,restore)
    local id=mesh:get_address()
    local saved=s.drawn and s.drawn[id]
    if restore and not saved then return end
    if not restore and not go:call('get_Draw') then return end
    local setting=go:call('getComponent(System.Type)',sdk.typeof('app.MeshSetting'))
    if not setting then return end
    if restore then
        if saved.id~=setting:get_address() then return end
        if saved.alpha then
            setting:call('set_AlphaOverall',saved.alpha+0.0)
            setting:call('updateAlpha')
        end
        mesh:call('set_Enabled',saved.enabled)
        return
    end
    local enabled=mesh:call('get_Enabled')
    local alpha=setting:call('get_AlphaOverall')
    local faded=alpha and alpha<1
    -- A staged NPC can lose all its meshes while VisibleOffTrigger is clear.
    -- Only borrow such parts when the NPC's own visibility state is still on.
    if not faded then
        if enabled then return end
        if not setting:call('get_VisibleOffTrigger') and not (s.dancer and setting:call('get_IsVisibleState')) then return end
    end
    if not (setting:call('get_Visible') and setting:call('get_VisibleOverall')
        and setting:call('get_VisibleManager')) then return end
    s.drawn=s.drawn or {}
    s.drawn[id]=saved or {id=setting:get_address(),enabled=enabled,alpha=faded and alpha}
    if faded then
        setting:call('set_AlphaOverall',1.0)
        setting:call('updateAlpha')
    end
    if not enabled then mesh:call('set_Enabled',true) end
end

local function stage_parts(s,xf,restore)
    local child=xf:call('get_Child')
    while child do
        local go=child:call('get_GameObject')
        if go:call('get_Name'):match('^ch%d+_') then
            local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
            if mesh then stage_mesh(s,go,mesh,restore) end
            stage_parts(s,child,restore)
        end
        child=child:call('get_Next')
    end
end

function M.stage_parts(s,xf,restore)
    if restore and not s.drawn then return end
    stage_parts(s,xf,restore)
    if restore then s.drawn=nil end
end

-- Work accessories can move between the hand and a costume slot.
-- Only borrow visible items attached directly to a hand.
local function hand_props(s,xf,restore)
    local child=xf:call('get_Child')
    while child do
        local go=child:call('get_GameObject')
        local id=go:get_address()
        local name=go:call('get_Name')
        if restore then
            if s.props[id]==name then
                go:call('set_DrawSelf',true)
                assert(go:call('get_DrawSelf'),'NPC prop restore failed')
                s.props[id]=nil
            end
        elseif name:match('^Acc%d+_%d+$') and go:call('get_DrawSelf') then
            local parent=child:call('get_ParentJoint')
            if parent=='L_Wep' or parent=='R_Wep' then
                s.props=s.props or {}
                s.props[id]=name
                go:call('set_DrawSelf',false)
            end
        end
        child=child:call('get_Next')
    end
end

function M.hold(s,xf,context,place)
    local go=check(xf,context,s.dancer,s.link_stage)
    s.anchor=Q.vec(xf:call('get_Position'))
    s.facing=Q.quat(xf:call('get_Rotation'))
    local viewer=assert(Rig.player(),'Dancer unavailable')
    s.viewer=viewer:get_address()
    if s.rig.monster then
        if place or s.dancer.virtual or s.options.npc_at_hunter then place_at_hunter(s,viewer,xf,place)
        elseif s.plant.tiny then
            -- Use the original local up for small creatures on walls.
            s.stage={origin=s.anchor,yaw=rotate_stage(s.facing,s.dancer.angle),surface=true}
        else
            local v=viewer:call('get_Position')
            local half=.5*math.atan(v.x-s.anchor.x,v.z-s.anchor.z)
            s.stage={origin=s.anchor,yaw=rotate_stage({x=0,y=math.sin(half),z=0,w=math.cos(half)},s.dancer.angle)}
        end
        s.plant.ground.base_y=s.stage.origin.y
        return
    end
    if not s.dancer or s.dancer.double then
        assert(s.plant and s.rig.cog,'Hunter pose unavailable')
        place_at_hunter(s,viewer,xf,place)
        return
    end
    local rate=go:call('get_TimeScale')
    assert(rate and rate~=0,'NPC busy')
    assert(s.plant and (s.dancer.cat and Cat.compatible(xf) or not s.dancer.cat and compatible(xf)),'NPC pose unavailable')
    if place or s.options.npc_at_hunter then
        place_at_hunter(s,viewer,xf,place)
        for _,name in ipairs({'app.NpcCharacter','app.HunterCharacter','app.OtomoCharacter'}) do
            local kind=sdk.typeof(name)
            local actor=go:call('getComponent(System.Type)',kind)
            local lod=actor and actor:call('get_AnimationLod')
            if lod then s.lod={type=kind,id=lod:get_address()};break end
        end
    else s.stage=M.stage(s.anchor,s.facing,s.rig,viewer:call('get_Position'),s.dancer.angle) end
    s.npc_rate=rate
    go:call('set_TimeScale',0.0)
    assert(go:call('get_TimeScale')==0,'NPC pause failed')
end

function M.watch(s,xf,context)
    local go=check(xf,context,s.dancer,s.link_stage)
    local viewer=Rig.player()
    assert(viewer and viewer:get_address()==s.viewer,'Hunter changed')
    if s.center then assert(Q.distance(viewer:call('get_Position'),s.center)<.2,'Hunter moved') end
    if s.dancer and s.dancer.double then return end
    if not s.dancer then
        assert(Q.angle(Q.quat(xf:call('get_Rotation')),s.facing)<5,'Hunter moved')
        return
    end
    if s.rig.monster then
        if not s.center then
            assert(Q.distance(xf:call('get_Position'),s.anchor)<(s.plant.tiny and .05 or .2),'Monster moved')
        end
        return
    end
    if s.rig.cog.stage then
        M.stage_lod(s,go,false)
        M.stage_parts(s,xf,false)
    end
    assert(go:call('get_TimeScale')==0,'NPC animation changed')
    assert(Q.distance(xf:call('get_Position'),s.anchor)<.05 and
        Q.angle(Q.quat(xf:call('get_Rotation')),s.facing)<5,'NPC moved')
    -- A pending work animation can finish attaching its prop after the first pose.
    if s.dancer.kind~='Palico' and (s.render<=1 or os.clock()>=s.next_props) then
        hand_props(s,xf,false)
        s.next_props=os.clock()+.25
    end
end

function M.release(s,xf)
    if not s.npc_rate then return end
    local go=xf:call('get_GameObject')
    if go:call('get_TimeScale')==0 then
        go:call('set_TimeScale',s.npc_rate)
        assert(go:call('get_TimeScale')==s.npc_rate,'NPC time scale restore failed')
    end
    M.stage_parts(s,xf,true)
    M.stage_lod(s,go,true)
    if s.props then hand_props(s,xf,true);s.props=nil end
    s.npc_rate=nil
end

return M
