-- Studio cameras are 60/96 m above the actor. Some outfit parts cull their
-- own Chain2 at the actor's original position, independently of animation LOD.
local M={}

local function visit(xf,fn)
    local child=xf:call('get_Child')
    while child do
        local go=child:call('get_GameObject')
        if go and go:call('get_Name'):match('^ch%d+_') then
            local setting=go:call('getComponent(System.Type)',sdk.typeof('app.ChainSetting'))
            local chain=setting and setting:call('get_Chain2')
            if chain then fn(go,setting,chain) end
        end
        child=child:call('get_Next')
    end
end

local function eligible(go,setting,chain)
    return go:call('get_DrawSelf') and go:call('get_UpdateSelf')
        and setting:call('get_IsUpdateSelf') and setting:call('get_IsEnable')
        and setting:call('get_IsCullingEnable')
        and setting:call('get_IsForceFreezePose')==false
        and setting:call('get_IsForceFreezePoseCulling')==false
        and chain:call('get_Enabled') and chain:call('get_Setuped')
end

-- Multiple outfit slots can supply a ground plane. Only borrow the active,
-- actor-local one. Re-resolve it on each render, including after an outfit swap.
local function ground(xf,id)
    local child=xf:call('get_Child')
    while child do
        if not id or child:get_address()==id then
            local go=child:call('get_GameObject')
            if go and go:call('get_Name')=='CLSP_Ground' then
                local preset=go:call('getComponent(System.Type)',sdk.typeof('via.character.CollisionShapePreset'))
                if preset and preset:call('getCollisionShapePresetInfosCount')==1 then
                    local info=preset:call('getCollisionShapePresetInfos',0)
                    if info and (id or info:call('get_Enabled') and not info:call('get_Global')) then
                        return child,info
                    end
                end
            end
        end
        child=child:call('get_Next')
    end
end

-- Chains already frozen before the camera moves (including unused
-- costume slots) must stay under the game's control.
function M.capture(xf,formation)
    local state={actor=xf:get_address(),parts={}}
    visit(xf,function(go,setting,chain)
        if eligible(go,setting,chain) and chain:call('get_FreezePose')==false then
            local hair=go:call('getComponent(System.Type)',sdk.typeof('app.HairAdjustController'))
            state.parts[setting:get_address()]={object=go:get_address(),chain=chain:get_address(),hair=not not hair}
        end
    end)
    if formation and formation.plane then
        local child=ground(xf)
        if child then state.floor={id=child:get_address(),y=formation.origin.y,plane=formation.plane} end
    end
    if state.floor or next(state.parts) then return state end
end

-- The game fits CLSP_Ground to the map every frame. Set it level only
-- alongside the raised render skeleton, before the outfit simulation.
function M.align_floor(state,xf)
    local floor=state and state.floor
    if not floor or state.actor~=xf:get_address() then return end
    local child,info=ground(xf,floor.id)
    if not child or not info:call('get_Enabled') then return end
    if not floor.original then
        local h=info:call('get_Resource')
        if not h or not h:call('get_ResourcePath'):lower():match('/common_root_plane%.clsp$') then
            state.floor=nil
            return
        end
        floor.p,floor.q=child:call('get_LocalPosition'),child:call('get_LocalRotation')
        floor.original=h:add_ref()
        info:call('set_Resource',floor.plane)
    end
    local p=child:call('get_Position')
    child:call('set_Position',Vector3f.new(p.x,floor.y,p.z))
    child:call('set_Rotation',Quaternion.new(1,0,0,0))
end

local function match(state,go,setting,chain)
    local part=state.parts[setting:get_address()]
    if part and go:get_address()==part.object and chain:get_address()==part.chain then return part end
end

function M.update(state,xf)
    if not state or state.actor~=xf:get_address() then return end
    local now=os.clock()
    if state.next_check and state.next_check>now then return end
    state.next_check=now+.2
    visit(xf,function(go,setting,chain)
        local part=match(state,go,setting,chain)
        -- Hair can freeze on the very first camera cut. Other active parts
        -- keep their normal culling unless the stage actually freezes them.
        if part and (part.hair or chain:call('get_FreezePose')) and eligible(go,setting,chain) then
            part.changed=true
            setting:call('set_IsCullingEnable',false)
        end
    end)
end

function M.restore(state,xf)
    if not state or not xf or state.actor~=xf:get_address() then return end
    local floor=state.floor
    if floor and floor.original then
        local child,info=ground(xf,floor.id)
        if child then
            local h=info:call('get_Resource')
            if h and h:call('get_ResourcePath')==floor.plane:call('get_ResourcePath') then
                info:call('set_Resource',floor.original)
                child:call('set_LocalPosition',floor.p)
                child:call('set_LocalRotation',floor.q)
            end
        end
        -- Resource holders are managed by REFramework, unlike raw resources.
        floor.original=nil
    end
    visit(xf,function(go,setting,chain)
        local part=match(state,go,setting,chain)
        if part and part.changed then
            if setting:call('get_IsCullingEnable')==false then
                setting:call('set_IsCullingEnable',true)
            end
            part.changed=nil
        end
    end)
end
return M
