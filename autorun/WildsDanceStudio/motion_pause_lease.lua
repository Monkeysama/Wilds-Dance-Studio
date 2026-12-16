-- Bounded native Motion ownership. Never owns or writes a bone/Transform.
-- Traversal/array access follows the validated BODY probe, not Lua pairs on SDK arrays.
local M={}
local function call(object,method,...)
    if object==nil then return nil end
    local ok,value=pcall(object.call,object,method,...)
    if ok then return value end
end
local function identity(object)
    local ok,address=pcall(function()return object:get_address() end)
    return ok and address or object
end
local function kind(object)
    local ok,name=pcall(function()return object:get_type_definition():get_full_name() end)
    return ok and name or nil
end
local function items(components)
    if components==nil then return nil,'component array unavailable' end
    local ok,size=pcall(function()return components:get_size() end)
    if not ok or type(size)~='number' then size=call(components,'get_Length') end
    if type(size)~='number' then size=call(components,'get_Count') end
    if size~=nil and (type(size)~='number' or size~=size or size<0 or size>512 or size%1~=0) then
        return nil,'invalid component array size'
    end
    local function dense(value)
        if type(value)~='table' then return nil end
        local count=0
        for key in pairs(value) do
            if type(key)~='number' or key<1 or key>512 or key%1~=0 then return nil end
            count=count+1
        end
        if size and size~=count then return nil end
        for index=1,count do if value[index]==nil then return nil end end
        return value
    end
    local elements_ok,elements=pcall(function()return components:get_elements() end)
    local result=elements_ok and dense(elements) or nil
    result=result or dense(components)
    if result then return result end
    if size==nil then return nil,'component array size unavailable' end
    result={}
    for index=0,size-1 do
        local read_ok,item=pcall(function()return components:get_element(index) end)
        if not read_ok or item==nil then item=call(components,'get_Item(System.Int32)',index) end
        if item==nil then return nil,'component index unavailable '..index end
        result[#result+1]=item
    end
    return result
end
local function getter(item)
    return item.kind=='via.motion.Motion' and 'get_PlayState' or 'get_Paused'
end
local function target(item)
    return item.kind=='via.motion.Motion' and 1 or true
end
local function write(item,value)
    local method=item.kind=='via.motion.Motion' and 'set_PlayState' or 'set_Paused'
    local ok,result=pcall(item.component.call,item.component,method,value)
    return ok and result~=false and call(item.component,getter(item))==value
end

local function scan(transform,allow_paused)
    local found,visited,seen={},{},{}
    local nodes,root_motion,motion_count,fsm_count=0,0,0,0
    local function summary(complete)
        return {nodes=nodes,root_motion=root_motion,motion_count=motion_count,
            fsm_count=fsm_count,traversal_complete=complete}
    end
    local function walk(current,depth)
        if not current or depth>16 or nodes>=512 then return nil,'Motion traversal limit' end
        local key=identity(current)
        if visited[key] then return nil,'Motion transform cycle' end
        visited[key]=true;nodes=nodes+1
        local components,err=items(call(call(current,'get_GameObject'),'get_Components'))
        if not components then return nil,err end
        for _,component in ipairs(components) do
            local name=kind(component)
            if type(name)~='string' then return nil,'component type unavailable' end
            if name=='via.motion.Motion' or name=='via.motion.MotionFsm2' then
                key=identity(component)
                if not seen[key] then
                    seen[key]=true
                    local item={component=component,kind=name,touched=false}
                    item.saved=call(component,getter(item))
                    if (name=='via.motion.Motion' and (type(item.saved)~='number'
                        or item.saved~=item.saved or math.abs(item.saved)==math.huge))
                        or (name=='via.motion.MotionFsm2' and type(item.saved)~='boolean') then
                        return nil,'native Motion state unavailable'
                    end
                    if not allow_paused and item.saved==target(item) then return nil,'native Motion already paused; no state acquired' end
                    if name=='via.motion.Motion' and depth==0 then root_motion=root_motion+1 end
                    if name=='via.motion.Motion' then motion_count=motion_count+1 end
                    if name=='via.motion.MotionFsm2' then fsm_count=fsm_count+1 end
                    found[#found+1]=item
                end
            end
        end
        local child_ok,child=pcall(current.call,current,'get_Child')
        if not child_ok then return nil,'Motion child getter failed' end
        while child do
            local complete,err=walk(child,depth+1)
            if not complete then return nil,err end
            child_ok,child=pcall(child.call,child,'get_Next')
            if not child_ok then return nil,'Motion sibling getter failed' end
        end
        return true
    end
    local complete,err=walk(transform,0)
    if not complete then return nil,err,summary(false) end
    if root_motion==0 then return nil,'Player root Motion missing',summary(true) end
    -- Current hunter trees can contain Motion without any MotionFsm2. Pause
    -- every discovered driver; actual settled-pose checks remain mandatory.
    local lease=summary(true)
    lease.items=found;lease.acquired=false;lease.pause_attempted=false
    return lease
end

function M.prepare(transform)return scan(transform,false) end

-- Reacquire live components on stop, without retaining game objects across frames.
function M.current(transform)return scan(transform,true) end

function M.verify_identity(lease,transform)
    local observed,err=scan(transform,true)
    if not observed then return nil,err end
    if #observed.items~=#lease.items then return nil,'native Motion component set changed' end
    local expected={}
    for _,item in ipairs(lease.items) do expected[identity(item.component)]=item.kind end
    for _,item in ipairs(observed.items) do
        if expected[identity(item.component)]~=item.kind then return nil,'native Motion component replaced' end
    end
    return true
end

function M.pause(lease)
    -- Check the complete captured set before the first setter, so rejection
    -- never resumes somebody else's pre-existing pause.
    if not lease.acquired then
        for _,item in ipairs(lease.items) do
            if call(item.component,getter(item))~=item.saved then return nil,'Motion changed before acquisition' end
        end
        lease.acquired=true
    end
    for _,item in ipairs(lease.items) do
        lease.pause_attempted=true
        item.touched=true -- A setter may mutate and then throw; rollback must still attempt it.
        if not write(item,target(item)) then return nil,'native pause readback failed' end
    end
    return true
end

function M.verify(lease)
    if not lease.acquired then return nil,'native Motion not acquired' end
    for _,item in ipairs(lease.items) do
        if call(item.component,getter(item))~=target(item) then return nil,'native pause overwritten' end
    end
    return true
end

function M.restore(lease)
    local warnings={}
    for index=#lease.items,1,-1 do
        local item=lease.items[index]
        if item.touched then
            local restored=call(item.component,getter(item))==item.saved or write(item,item.saved)
            if restored then item.touched=false
            else warnings[#warnings+1]=item.kind..' restore readback failed' end
        end
    end
    if #warnings>0 then return nil,table.concat(warnings,'; ') end
    lease.acquired=false
    return true
end

return M
