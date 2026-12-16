-- A spectator never acquires the remote player's Motion, input, AI or world transform.
local Roster=require('WildsDanceStudio.link_roster')
local Sync=require('WildsDanceStudio.link_sync')
local Rig=require('WildsDanceStudio.implementer_rig')
local Dancers=require('WildsDanceStudio.dancers')
local Gear=require('WildsDanceStudio.hunter_accessories')
local StageChains=require('WildsDanceStudio.stage_chains')
local Feet=require('WildsDanceStudio.foot_plant')
local Room=require('WildsDanceStudio.link_room')
local Face=require('WildsDanceStudio.implementer_native_face')
local Expression=require('WildsDanceStudio.implementer_expression')
local prefs=require('WildsDanceStudio.playback_controls').global
local Clip=require('WildsDanceStudio.implementer_clip')
local Cache=require('WildsDanceStudio.motion_cache')
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}

local function resolve(v,restoring)
    local xf=Roster.resolve(v.key,restoring)
    if xf and Rig.matches(xf,v.rig.target) then return xf end
end

function M.open(key,follow)
    local entry=follow.entry
    local row=entry.tracks and entry.tracks[follow.track] or entry
    if not Cache.ready(row.path) then return end
    local raw=Cache.read(row.path)
    local xf=assert(Roster.resolve(key),'Hunter not visible')
    local clip=Clip.open(raw)
    local rig=Rig.bind(xf,clip)
    local v={key=key,follow=follow,clip=clip,rig=rig,gear=Gear.bind(xf)}
    if raw.expression and prefs.expression then
        local ok,f=pcall(function()return Face.bind(Expression.open(raw.expression).tracks,xf)end)
        if ok then v.face=f end
    end
    return v
end

function M.expression(v,now)
    if not v.face then return end
    local t=Sync.target(v.follow,now)
    if not t or not resolve(v) or not pcall(Face.apply,v.face,t,Expression.sample) then
        Face.restore(v.face,resolve(v,true))
        v.face=nil
    end
end

-- LOD and distance fades use the gameplay position, even on a raised set.
function M.refresh_lod(v,point)
    local active=v.key.distant or point and point.lift and point.lift>0
    if not active and not v.lod then return end
    local xf
    if active then xf=resolve(v) else xf=Roster.resolve(v.key,true) end
    if xf then
        Dancers.stage_lod(v,xf:call('get_GameObject'),not active,true)
        if active and v.follow then Dancers.stage_parts(v,xf,false) end
    end
    if not active then v.lod=nil end
end

-- Terrain sampling is restricted to LockScene. Remote tracks can arrive after
-- the stage is already visible, so bind each set of footsteps independently.
function M.prepare_floor(v,point)
    if v.floor_point==point then return end
    if v.preparing~=point then v.work=nil end
    if not v.work then
        local xf=resolve(v)
        if not xf or not v.rig.cog then return end
        local ground=Rig.measure_ground(xf,nil,v.rig.target)
        for _,side in ipairs({'L','R'}) do
            local ref=ground[side]
            ref.floorFoot,ref.floorToe=0,0
            if ref.sole then ref.rear,ref.front=0,0 end
        end
        local origin=v.rig.cog.position.y+v.rig.hip.y
        v.preparing=point
        v.work=coroutine.create(function(step)return Feet.prepare(v.clip,ground.geometry,ground,origin,step)end)
    end
    local done,plan=Cache.advance(v)
    if not done then return end
    v.preparing=nil
    plan.contacts={plan.L,plan.R}
    point.plant=plan
    v.floor_point=point
end

function M.sample(v,now,point)
    local time=Sync.target(v.follow,now)
    if not time then return end
    local pose,delta,index,world,f=Clip.sample(v.clip,time,v.rig.channels)
    if point and point.plant then Feet.apply(point.plant,pose,delta,world,index,f) end
    return pose,Q.add(v.rig.hip,delta),index,delta
end

-- Capture freshly animated locals before each display pass. Never send these to the network.
function M.draw(v,now,point)
    if v.applied then return end
    local xf=resolve(v)
    if not xf then return end
    local pose,hip,frame,delta=M.sample(v,now,point)
    if not pose then return end
    v.offset=delta
    local chains=point and point.stage_chains
    if v.stage_chains~=chains then
        StageChains.restore(v.stage_chains,xf)
        v.stage_chains=chains
    end
    if chains then StageChains.update(chains,xf) end
    -- Keep the validated joints only for this render pass.
    local joints={}
    for i,c in ipairs(v.rig.channels) do
        local joint=xf:call('getJointByName',c.name)
        if not joint or joint:get_address()~=c.id then return end
        joints[i]=joint
        local q=joint:call('get_LocalRotation')
        local saved=c.saved
        saved.x,saved.y,saved.z,saved.w=q.x,q.y,q.z,q.w
        if c.position then c.position=assert(Q.vec(joint:call('get_LocalPosition'))) end
    end
    if point then
        point.offset=delta
        pose.COG=Q.mul(Room.place(v.rig,xf,point),pose.COG)
    elseif v.rig.cog then v.rig.cog.stage=nil end
    v.applied=true
    if v.key.distant or point or v.follow.peer.play and v.follow.peer.play.leader then
        Dancers.stage_parts(v,xf,false)
    end
    Rig.apply(v.rig,xf,pose,hip,true,joints)
    StageChains.align_floor(chains,xf)
    Gear.draw(v.gear,xf,prefs.hide_equipment)
    return frame
end

function M.restore(v)
    if not v.applied and not v.drawn then return end
    local xf=Roster.resolve(v.key,true)
    if xf then Dancers.stage_parts(v,xf,true) end
    if not v.applied then return end
    Gear.restore(v.gear,xf)
    local failed=false
    if xf and Rig.matches(xf,v.rig.target) then
        for _,c in ipairs(v.rig.channels) do
            if c.touched then
                local joint=xf:call('getJointByName',c.name)
                if joint and joint:get_address()==c.id then
                    local q,p=c.saved,c.position
                    local ok=joint:call('set_LocalRotation',Quaternion.new(q.w,q.x,q.y,q.z))~=false
                    if p and joint:call('set_LocalPosition',Vector3f.new(p.x,p.y,p.z))==false then ok=false end
                    c.touched=not ok
                    if not ok then failed=true end
                end
            end
        end
    end
    v.applied=failed
    assert(not failed,'Viewer restore pending')
end

function M.close(v)
    if v.floor_point then v.floor_point.plant=nil;v.floor_point=nil end
    if v.lod then
        local xf=Roster.resolve(v.key,true)
        if xf then Dancers.stage_lod(v,xf:call('get_GameObject'),true,true) end
        v.lod=nil
    end
    if v.stage_chains then StageChains.restore(v.stage_chains,Roster.resolve(v.key,true));v.stage_chains=nil end
    if v.face then
        local ok,xf=pcall(resolve,v,true)
        Face.restore(v.face,ok and xf or nil)
        v.face=nil
    end
    M.restore(v)
end
return M
