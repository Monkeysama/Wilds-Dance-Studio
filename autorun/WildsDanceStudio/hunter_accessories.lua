-- The two costume mounts are siblings of the skeleton. Move their display
-- transforms only for the render pass, then give the game back its own pose.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}
local mounts={Wp_Parent=true,WpSub_Parent=true}

local function spine(xf)
    local p={x=0,y=0,z=0}
    local q={x=0,y=0,z=0,w=1}
    for _,name in ipairs({'root','COG','Hip','Spine_0','Spine_1','Spine_2'}) do
        local j=xf:call('getJointByName',name)
        if not j then return end
        p=Q.add(p,Q.rotate(q,Q.vec(j:call('get_LocalPosition'))))
        q=Q.mul(q,Q.quat(j:call('get_LocalRotation')))
    end
    return p,q
end

local function each(xf,visit)
    local node=xf:call('get_Child')
    while node do
        local parent=node:call('get_GameObject')
        if mounts[parent:call('get_Name')] then
            local model=node:call('get_Child')
            if model then visit(node,model:call('get_GameObject')) end
        end
        node=node:call('get_Next')
    end
end

function M.bind(xf)
    local p,q=spine(xf)
    if not p then return end
    local inv=Q.inverse(q)
    local parts={}
    each(xf,function(node,go)
        parts[node:get_address()]={model=go:get_address(),
            p=Q.rotate(inv,Q.sub(Q.vec(node:call('get_LocalPosition')),p)),
            q=Q.mul(inv,Q.quat(node:call('get_LocalRotation')))}
    end)
    if next(parts) then return parts end
end

local function place(node,p,q)
    node:call('set_LocalRotation',Quaternion.new(q.w,q.x,q.y,q.z))
    node:call('set_LocalPosition',Vector3f.new(p.x,p.y,p.z))
end

function M.draw(parts,xf,hidden)
    if not parts or parts.applied then return end
    local p,q
    if not hidden then p,q=spine(xf) end
    parts.applied=true
    each(xf,function(node,go)
        local v=parts[node:get_address()]
        if not v or v.model~=go:get_address() or not go:call('get_DrawSelf') then return end
        if hidden then
            v.hidden=true
            go:call('set_DrawSelf',false)
        elseif p then
            v.pos=Q.vec(node:call('get_LocalPosition'))
            v.rot=Q.quat(node:call('get_LocalRotation'))
            place(node,Q.add(p,Q.rotate(q,v.p)),Q.mul(q,v.q))
        end
    end)
end

function M.restore(parts,xf)
    if not parts or not parts.applied or not xf then return end
    each(xf,function(node,go)
        local v=parts[node:get_address()]
        if not v or v.model~=go:get_address() then return end
        if v.hidden then go:call('set_DrawSelf',true);v.hidden=nil end
        if v.pos then place(node,v.pos,v.rot);v.pos,v.rot=nil,nil end
    end)
    parts.applied=nil
end
return M
