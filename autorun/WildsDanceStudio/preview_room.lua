-- DanceStudio stage.mesh and room.mmtr share the floor and backdrop.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Light=require('WildsDanceStudio.nocturne')
local M={}

-- The opaque preset leaves its ripple and detail layers disabled.
local uniforms={Ripple_Emit_Pos='room',Ripple_Color='hips',Detail_Color_R='left',
    Detail_Color_G='left_toe',Detail_Color_B='right',Detail_Color_A='right_toe'}

function M.bind(mesh,part)
    local ids={}
    for j=0,mesh:call('getMaterialVariableNum',0)-1 do
        local name=uniforms[mesh:call('getMaterialVariableName',0,j)]
        if name then ids[name]=j end
    end
    for _,key in pairs(uniforms) do assert(ids[key],'DanceStudio material unavailable') end
    part.params=ids
end

-- Only replace the single front view authored by the Fortnite converter.
-- Custom camera tracks, fixed shots and the formation camera keep their framing.
function M.frame(row,plan,raw)
    if not raw or raw.source~='unity' or not raw.frames or #raw.frames~=1 then return end
    local key=raw.frames[1]
    local rot=key.rot
    if key.time~=0 or not key.pos or key.pos[1]~=0 or not rot or rot[1]~=0 or rot[2]~=1 or rot[4]~=0 then return end
    if not ((key.pos[2]==1.24 and key.fov==36 and rot[3]==-.022)
        or (key.pos[2]==1.04 and key.fov==35 and rot[3]==-.01)) then return end
    local tilt=math.rad(6)
    local radius=math.max(row.name=='Dark stage' and 6.05 or row.has_fx and 5.35 or 4.4,key.pos[3])
    -- Studio auto-framing zooms in on the dancer, cutting into the front arc.
    plan.studio_height=nil
    local frame=plan.frames[1]
    frame.q={w=math.cos(tilt/2),x=-math.sin(tilt/2),y=0,z=0}
    frame.p={x=0,y=.96+radius*math.sin(tilt),z=radius*math.cos(tilt)}
    frame.fov=32
end

function M.draw(row,go,group,prefs,eye,offset)
    local m=row.model
    local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
    assert(mesh and mesh:get_address()==m.renderer,'Studio unavailable')
    local blue=row.name=='Blue preview'
    local level=blue and (row.has_fx and prefs.effect_brightness>0 and .84 or 1) or 0
    Light.brightness(mesh,m,prefs.stage_brightness*(blue and .94 or 1.98))
    mesh:call('setMaterialFloat4',0,m.params.room,
        Vector4f.new(row.size,prefs.effect_brightness/100,level,(eye.y-group.origin.y)/(32*row.size)))

    local slot=group.points[1]
    local plan=slot.plant
    local inv=Q.inverse(group.yaw)
    local turn=Q.mul(inv,slot.yaw)
    local center=Q.rotate(inv,Q.sub(slot.origin,group.origin))
    if group.pose_delta then center=Q.add(center,Q.rotate(inv,group.pose_delta)) end
    local function write(name,p,height)
        local point=Q.rotate(turn,p)
        mesh:call('setMaterialFloat4',0,m.params[name],Vector4f.new(
            center.x+point.x*slot.scale,height,center.z+point.z*slot.scale,0))
    end
    local hip=slot.offset or offset or {x=0,y=0,z=0}
    write('hips',hip,(plan and plan.originY or slot.h*.48)+hip.y)
    local function foot(i,name)
        local leg=plan and plan.contacts and plan.contacts[i]
        local p=leg and leg.contact
        if p and leg.target and leg.toe_pos and leg.ankle then
            -- Preserve the foot's direction after IK and use sole clearance
            -- instead of the character's heel height to fade contact on jumps.
            local delta=Q.sub(leg.toe_pos,leg.ankle)
            local h=p.y*slot.scale
            local tilt=delta.y*slot.scale+.037
            write(name,leg.target,h+.085+math.max(0,-tilt))
            write(name..'_toe',Q.add(leg.target,delta),h+.048+math.max(0,tilt))
        else
            local h=p and math.max(0,p.y*slot.scale) or 3
            write(name,p or hip,h+.085)
            write(name..'_toe',p or hip,h+.048)
        end
    end
    foot(1,'left')
    foot(2,'right')
end

return M
