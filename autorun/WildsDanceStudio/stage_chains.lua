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

-- Remember values only. Chains already frozen before the camera moves
-- (including unused costume slots) must stay under the game's control.
function M.capture(xf)
    local state={actor=xf:get_address(),parts={}}
    visit(xf,function(go,setting,chain)
        if eligible(go,setting,chain) and chain:call('get_FreezePose')==false then
            local hair=go:call('getComponent(System.Type)',sdk.typeof('app.HairAdjustController'))
            state.parts[setting:get_address()]={object=go:get_address(),chain=chain:get_address(),hair=not not hair}
        end
    end)
    if next(state.parts) then return state end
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
