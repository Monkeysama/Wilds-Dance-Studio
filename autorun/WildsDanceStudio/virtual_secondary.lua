-- Only the display object gets a Motion skeleton. There is no motion bank,
-- behavior, character prefab or world collision component.
local assets=require('WildsDanceStudio.virtual_secondary_assets')
local M={}

function M.request(row,xf,load)
    local spec=assets[row.code]
    if not spec then return end
    local count=0
    for _ in pairs(xf:call('get_Joints')) do count=count+1 end
    if count~=spec.joints then return end
    local fx={spec=spec,layers={}}
    if spec.chain then fx.chain=load(row.model,'via.motion.Chain2Resource',spec.chain) end
    for i,path in ipairs(spec.layers or {}) do
        fx.layers[i]=load(row.model,'via.motion.JointConstraintsResource',path)
    end
    return fx
end

local function component(go,kind,create)
    return assert(go:call(create and 'createComponent(System.Type)' or 'getComponent(System.Type)',
        sdk.typeof('via.motion.'..kind)),'Skeleton changed')
end

-- ByBehavior lets us evaluate the native layers after sampling the dance.
-- A bare Mesh will accept a ChainAsset but never set up its groups.
function M.ready(fx,go)
    if not fx.motion then
        component(go,'Motion',true)
        fx.motion=true
        return false
    end
    local motion=component(go,'Motion')
    if not motion:call('get_JointsConstructed') then return false end
    assert(motion:call('get_JointCount')==fx.spec.joints,'Skeleton changed')
    if not fx.bound then
        if #fx.layers>0 then
            local jc=component(go,'JointConstraints',true)
            jc:call('set_UpdateTiming',3)
            jc:call('setLayerCount',#fx.layers)
            for i,h in ipairs(fx.layers) do
                local layer=jc:call('getLayer',i-1)
                if not layer then
                    layer=assert(sdk.create_instance('via.motion.JointConstraintsLayer',true)):add_ref()
                    jc:call('setLayer',i-1,layer)
                end
                layer:call('set_JointConstraintsAsset',h)
                layer:call('set_BlendRate',1.0)
            end
        end
        if fx.chain then
            local c=component(go,'Chain2',true)
            c:call('set_UpdateTiming',5)
            c:call('set_EnabledCollision',false)
            c:call('set_AutoMotionBlendEnabled',false)
            c:call('set_EnableWindStabilizing',false)
            c:call('set_BlendRate',.55)
            c:call('set_ChainAsset',fx.chain)
        end
        fx.bound=true
        return false
    end
    if fx.chain then
        local c=component(go,'Chain2')
        if not c:call('get_Setuped') and not c:call('setupSecondary') then return false end
        if not c:call('get_ValidSecondary') then return false end
        assert(c:call('getGroupCount')==fx.spec.groups,'Skeleton changed')
    end
    return true
end

function M.update(fx,go,time)
    if #fx.layers>0 then component(go,'JointConstraints'):call('update()') end
    if not fx.chain then return end
    local chain=component(go,'Chain2')
    local dt=fx.last and time-fx.last
    local hold=dt==0
    if fx.frozen~=hold then
        chain:call('set_FreezePose',hold)
        fx.frozen=hold
    end
    if not dt or dt<0 or dt>.2 then chain:call('resetInertia') end
    chain:call('update()')
    fx.last=time
end

return M
