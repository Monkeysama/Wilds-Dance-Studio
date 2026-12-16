local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}

local function rotated(q,rx,ry,rz)
    local angle=math.sqrt(rx*rx+ry*ry+rz*rz)
    local scale=angle>0 and math.sin(angle*.5)/angle or 0
    return Q.mul(q,{w=math.cos(angle*.5),x=rx*scale,y=ry*scale,z=rz*scale})
end

-- Joint-driven NPCs use a baked facial pose. Sample the source slot before
-- the game's character parts and Wilds Makeover Project copy those joints.
function M.bind(face,slots,deltas)
    local joints={}
    for id in pairs(slots) do
        for name,change in pairs(deltas[tostring(id)] or {}) do
            local j=face:call('getJointByName',name)
            if j then
                local bone=joints[name]
                if not bone then
                    bone={id=j:get_address(),p=Q.vec(j:call('get_BaseLocalPosition')),q=Q.quat(j:call('get_BaseLocalRotation')),
                        saved_p=Q.vec(j:call('get_LocalPosition')),saved_q=Q.quat(j:call('get_LocalRotation')),changes={}}
                    local rest=deltas.rest and deltas.rest[name]
                    if rest then
                        bone.p=Q.add(bone.p,{x=rest[1],y=rest[2],z=rest[3]})
                        bone.q=rotated(bone.q,rest[4],rest[5],rest[6])
                    end
                    joints[name]=bone
                end
                bone.changes[id]=change
            end
        end
    end
    assert(next(joints),'NPC face unavailable')
    return joints
end

local function write(j,p,q)
    j:call('set_LocalPosition',Vector3f.new(p.x,p.y,p.z))
    j:call('set_LocalRotation',Quaternion.new(q.w,q.x,q.y,q.z))
end

function M.apply(joints,face,weights)
    for name,bone in pairs(joints) do
        local j=face:call('getJointByName',name)
        assert(j and j:get_address()==bone.id,'Facial joint changed')
        local x,y,z=bone.p.x,bone.p.y,bone.p.z
        local rx,ry,rz=0,0,0
        for id,d in pairs(bone.changes) do
            local v=weights[id] or 0
            x,y,z=x+d[1]*v,y+d[2]*v,z+d[3]*v
            rx,ry,rz=rx+d[4]*v,ry+d[5]*v,rz+d[6]*v
        end
        local q=rotated(bone.q,rx,ry,rz)
        bone.touched=true
        write(j,{x=x,y=y,z=z},q)
    end
end

function M.restore(joints,face)
    for name,bone in pairs(joints) do
        local j=face:call('getJointByName',name)
        if bone.touched and j and j:get_address()==bone.id then
            write(j,bone.saved_p,bone.saved_q)
            bone.touched=false
        end
    end
end

return M
