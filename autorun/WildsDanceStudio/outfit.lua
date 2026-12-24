-- Re-evaluate pose constraints after the final bone write. Never tick physics
-- here or retain equipment objects when an outfit can be swapped in game.
local function refresh(xf,npc)
    local constraints=sdk.typeof('via.motion.JointConstraints')
    local skirt=npc and sdk.typeof('app.SkirtBatchProcessing')
    local function update(go)
        if not go:call('get_UpdateSelf') then return end
        local jc=go:call('getComponent(System.Type)',constraints)
        if jc and jc:call('get_Enabled') then jc:call('update()') end
        local batch=skirt and go:call('getComponent(System.Type)',skirt)
        if batch and batch:call('get_Enabled') and batch:call('isValidJoint()') then batch:call('update()') end
    end
    local function parts(parent)
        local child=parent:call('get_Child')
        while child do
            local go=child:call('get_GameObject')
            local name=go and go:call('get_Name')
            if name and (name:match('^ch03_') or npc and (name:match('^ch%d+_') or name:match('^WDS_Double_'))) then
                update(go)
                if npc then parts(child) end
            end
            child=child:call('get_Next')
        end
    end
    if npc then update(xf:call('get_GameObject')) end
    parts(xf)
end

return function(s,xf)
    if s.rig.cat or s.rig.monster or s.outfit_error then return end
    local ok,why=pcall(refresh,xf,s.dancer~=nil)
    if not ok then
        s.outfit_error=true
        log.error('[WDS] Outfit: '..tostring(why))
    end
end
