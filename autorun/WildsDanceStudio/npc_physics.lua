-- Immutable resource holders may be shared. Solvers, layers and joint caches may not.
local P={}
local chain='via.motion.Chain2'
local cloth='via.dynamics.GpuCloth'
local preset='via.character.CollisionShapePreset'
local graph='via.motion.JointExprGraph'
local motion='via.motion.Motion'
local child='via.motion.ChildSecondary'
local function get(go,t)
    return go:call('getComponent(System.Type)',sdk.typeof(t))
end
local function ensure(go,t)
    return get(go,t) or assert(go:call('createComponent(System.Type)',sdk.typeof(t)),t)
end
local function new(t)
    return assert(sdk.create_instance(t,true),t):add_ref()
end
local function try(label,fn,...)
    local ok,result=pcall(fn,...)
    if ok then return result end
    log.error('[WDS physics] '..label..' '..tostring(result))
end
local function props(c,names)
    local data={}
    for k in names:gmatch('%S+') do data[k]=c:call('get_'..k) end
    return data
end
local function apply(c,data)
    for k,v in pairs(data) do c:call('set_'..k,v) end
end
local slots={
    [preset]={'CollisionShapePresetInfos','via.character.CollisionShapePresetInfo','Resource','Global Enabled','Priority UseGlobalShape'},
    [graph]={'Layer','via.motion.JointExprGraphLayer','JointExprGraph','BlendRate EnabledOverrideUpdateTiming OverrideUpdateTiming Pause','UpdateTiming'}
}
local function readSlots(c,a)
    local d={enabled=c:call('get_Enabled'),settings=props(c,a[5])}
    for i=0,c:call('get'..a[1]..'Count')-1 do
        local item=c:call('get'..a[1],i)
        local asset=item and item:call('get_'..a[3])
        if asset then d[#d+1]={asset=asset:add_ref(),settings=props(item,a[4])} end
    end
    if #d>0 then return d end
end
local function bindSlots(go,t,d)
    local a=slots[t]
    local c=ensure(go,t)
    local n=c:call('get'..a[1]..'Count')
    -- Only append to populated slots, never replace an existing resource.
    while n>0 do
        local last=c:call('get'..a[1],n-1)
        if last and last:call('get_'..a[3]) then break end
        n=n-1
    end
    apply(c,d.settings)
    c:call('set'..a[1]..'Count',n+#d)
    for i,r in ipairs(d) do
        local j=n+i-1
        local item=c:call('get'..a[1],j)
        if not item then
            item=new(a[2])
            c:call('set'..a[1],j,item)
        end
        item:call('set_'..a[3],r.asset)
        apply(item,r.settings)
        assert(c:call('get'..a[1],j):call('get_'..a[3]),'empty slot')
    end
    c:call('set_Enabled',d.enabled)
    return true
end
local function readChain(c)
    local asset=c:call('get_ChainAsset')
    if not asset then return end
    return {asset=asset:add_ref(),enabled=c:call('get_Enabled'),
        settings=props(c,[[UpdateTiming StabilaizeNum BlendRate EnabledCollision EnabledAngleLimit
            EnabledVirtualFloor EnabledNoise AutoMotionBlendEnabled EnableWindStabilizing
            EnabledDynamicScaling EnabledStrictScale UpdateInterval]])}
end
local function bindChain(go,d)
    local c=ensure(go,chain)
    assert(not c:call('get_ChainAsset'),'chain already present')
    c:call('set_ChainAsset',d.asset)
    apply(c,d.settings)
    c:call('set_Enabled',d.enabled)
end
local function readCloth(c)
    local asset=c:call('get_Resource')
    if not asset then return end
    local d={asset=asset:add_ref(),enabled=c:call('get_Enabled'),
        settings=props(c,[[CalculateMode LoopCount IterationCount CollisionSolverIterationCount
            ConstraintSolverIterationCount RootJointName UpdateTiming SimulationContinuousType
            AutoReset AutoResetThreshold AutoResetRotationThreshold BlendWeight]])}
    local w=c:call('get_Wind')
    if w and w:get_type_definition():get_full_name()=='via.dynamics.cloth.CurveWind' then
        d.wind=props(w,'Period ScaleCurveX ScaleCurveY ScaleCurveZ')
        for axis in ('XYZ'):gmatch('.') do
            local curve=w:call('get_Curve'..axis)
            if curve then d[axis]=curve:add_ref() end -- read-only animation data
        end
    end
    return d
end
local function bindCloth(go,d,external)
    local w=new('via.dynamics.cloth.CurveWind')
    for axis in ('XYZ'):gmatch('.') do
        w:call('set_Curve'..axis,d[axis] or new('via.AnimationCurve'))
        assert(w:call('get_Curve'..axis),'missing wind curve')
    end
    apply(w,d.wind or {Period=1.0,ScaleCurveX=1.0,ScaleCurveY=1.0,ScaleCurveZ=1.0})
    local c=ensure(go,cloth)
    assert(not c:call('get_Resource'),'cloth already present')
    c:call('set_Wind',w)
    assert(c:call('get_Wind'),'no wind')
    c:call('setCollisionTarget',external and 1 or 0)
    apply(c,d.settings)
    c:call('set_Resource',d.asset)
    c:call('set_Enabled',d.enabled)
end

local readers={[chain]=readChain,[cloth]=readCloth,[preset]=readSlots,[graph]=readSlots}
function P.capture(go)
    local data={}
    for t,read in pairs(readers) do
        local c=get(go,t)
        if c then data[t]=try(t,read,c,slots[t]) end
    end
    if not next(data) then return end
    data.motion=get(go,motion)~=nil
    return data
end
-- The first mesh doubles as the root. Keep nonempty root layers too.
function P.merge(body,root)
    if not root then return body end
    if not body then return root end
    for t in pairs(readers) do
        if not body[t] then body[t]=root[t]
        elseif root[t] then
            if slots[t] then
                for _,r in ipairs(root[t]) do body[t][#body[t]+1]=r end
            else
                log.error('[WDS physics] duplicate root '..t..', keeping body')
            end
        end
    end
    return body
end
function P.skeleton(go,d,root)
    if root or (d and d.motion) then
        local m=get(go,motion)
        if not m then ensure(go,motion);return false end
        return m:call('get_JointsConstructed')
    end
    return true
end
function P.prepare(go,d,root)
    if not d then return end
    if not root and not d.motion and (d[chain] or d[graph] or d[cloth]) then ensure(go,child) end
    if d[preset] then try(preset,bindSlots,go,preset,d[preset]) end
end
function P.bind(go,d)
    if not d then return end
    if d[graph] then try(graph,bindSlots,go,graph,d[graph]) end
    if d[chain] then try(chain,bindChain,go,d[chain]) end
    if d[cloth] then try(cloth,bindCloth,go,d[cloth],get(go,preset)~=nil) end
end
-- First placement can move a performer several dozen metres into the studio.
-- Drop that displacement once, then let the native update timing drive simulation.
function P.placed(go,d)
    if not d then return end
    if d[chain] and d[chain].enabled then
        try(chain,function()
            local c=get(go,chain)
            if c and c:call('get_ChainAsset') then
                if not c:call('get_Setuped') then c:call('setupSecondary') end
                if c:call('get_ValidSecondary') then c:call('resetInertia') end
            end
        end)
    end
    if d[cloth] and d[cloth].enabled then
        try(cloth,function()
            local c=get(go,cloth)
            if c and c:call('get_Initialized') then c:call('reset') end
        end)
    end
end
return P
