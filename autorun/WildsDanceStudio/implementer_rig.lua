local Q=require('WildsDanceStudio.body_foot_orientation')
local Motion=require('WildsDanceStudio.motion_pause_lease')
local Terrain=require('WildsDanceStudio.foot_terrain_probe')
local Shoe=require('WildsDanceStudio.shoe_contact')
local M={}

function M.player()
    local manager=sdk.get_managed_singleton('app.PlayerManager')
    local master=manager and manager:call('getMasterPlayer')
    local object=master and master:call('get_Object')
    return object and object:call('get_Transform')
end

local function lookup(transform,name)
    return transform:call('getJointByName',name)
end

function M.active_material(transform,profile)
    if not profile then return end
    local node=transform:call('get_Child')
    while node do
        local go=node:call('get_GameObject')
        if go:call('get_Name')==profile.part then
            local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
            if mesh then
                for i=0,mesh:call('get_MaterialNum')-1 do
                    local name=mesh:call('getMaterialName',i)
                    if (name==profile.material or name==profile.alternate) and mesh:call('getMaterialsEnable',i) then
                        return profile
                    end
                end
            end
        end
        node=node:call('get_Next')
    end
end

-- An outfit rebuild can keep the actor and joint addresses. Retain only values.
function M.target(transform)
    local go=transform:call('get_GameObject')
    local function component(name)
        return go:call('getComponent(System.Type)',sdk.typeof('via.motion.'..name))
    end
    local function resource(name,method)
        local c=component(name)
        local holder=c and c:call(method)
        return holder and holder:get_ResourcePath()
    end
    local motion=component('Motion')
    local skeleton=resource('CustomSkeleton','get_SkeletonResourceHandle')
    return {actor=transform:get_address(),skeleton=skeleton,
        model=skeleton and skeleton:match('([^/\\]+)%.fbxskel$'),
        retarget=resource('RetargetRig','get_RetargetRigAsset'),
        build=motion and motion:call('get_SkeletonConstructCount')}
end

function M.matches(transform,target)
    local now=M.target(transform)
    return now.actor==target.actor and now.skeleton==target.skeleton
        and now.retarget==target.retarget and now.build==target.build
end

-- Sample in pre-LockScene while standing. Retain numbers only, never live joints.
function M.measure_ground(transform,ground,target)
    local initial=not ground
    local base=ground and ground.base_y or transform:call('get_Position').y
    if initial then
        ground={id=transform:get_address(),read=Terrain.ground_reader(),geometry={}}
        if target and target.model then
            local ok,shoe=pcall(function()
                local profiles=json.load_file('WildsDanceStudio/target_shoes.json')
                local profile=profiles and profiles[target.model]
                if not profile or profile.part then return M.active_material(transform,profile) end
                for _,variant in ipairs(profile) do
                    if M.active_material(transform,variant) then return variant end
                end
            end)
            if ok then ground.shoe=shoe end
        end
    end
    for _,side in ipairs({'L','R'}) do
        if initial then
            local links={}
            for _,bone in ipairs({'Thigh','Knee','Shin','Foot','Instep','Toe'}) do
                local j=assert(lookup(transform,side..'_'..bone))
                links[bone]=assert(Q.vec(j:call('get_LocalPosition')))
            end
            ground.geometry[side]=links
            ground[side]={}
        end
        local ref=ground[side]
        for _,bone in ipairs({'Foot','Toe'}) do
            local joint=lookup(transform,side..'_'..bone)
            local p=assert(Q.vec(joint:call('get_Position')))
            local y=ground.read({x=p.x,y=math.max(base,p.y),z=p.z})
            if initial then ref[bone:lower()]=p.y-assert(y,'No standing terrain') end
            if y then ref['floor'..bone]=y-base end
            if bone=='Foot' and ground.shoe and (initial or ref.sole) then
                ref.sole=ground.shoe[side]
                local q=assert(Q.quat(joint:call('get_Rotation')))
                ref.rear,ref.front=Shoe.sample(ref,p,q,ground.read,base)
                if initial then
                    if ref.rear and ref.front then
                        ref.bias=Shoe.calibrate(ref,{y=p.y-base},q,ref.rear,ref.front)
                    else ref.sole=nil end
                end
            end
        end
    end
    return ground
end

function M.bind(transform,clip,cat)
    local rig={id=transform:get_address(),target=M.target(transform),channels={},mapped=0,motion={},cat=cat}
    local tracks,visited={},{}
    for _,key in ipairs(clip.keys) do
        local name=key:gsub('^spine_', 'Spine_')
        if cat and key==(clip.inverse.Neck_1 and 'Neck_1' or 'Neck_0') then name='Neck' end
        local joint=lookup(transform,name)
        if joint then
            tracks[joint:call('get_Name')]=key
            rig.mapped=rig.mapped+1
        end
    end
    for _,name in ipairs({'Hip','Spine_0','Spine_1','Head','L_UpperArm','R_UpperArm',
        'L_Forearm','R_Forearm','L_Hand','R_Hand','L_Thigh','R_Thigh','L_Shin','R_Shin','L_Foot','R_Foot'}) do
        assert(tracks[name],'Missing hunter joint or track: '..name)
    end
    -- Walk the live hierarchy. Wilds inserts Spine_2, Knee, Instep and palm joints.
    local function visit(joint)
        local name=joint:call('get_Name')
        if name=='root' then return nil end
        if visited[name] then return visited[name].ancestor end
        local parent=joint:call('get_Parent')
        local ancestor=parent and visit(parent)
        local q=joint:call('get_LocalRotation')
        assert(Q.quat(q),'Invalid initial rotation: '..name)
        local c={name=name,key=tracks[name],parent=ancestor,id=joint:get_address(),
            saved={w=q.w,x=q.x,y=q.y,z=q.z},ancestor=tracks[name] or ancestor}
        if not cat and (name=='L_Thigh' or name=='R_Thigh') then c.thigh=true end
        if name=='Hip' or name=='COG' then
            c.position=assert(Q.vec(joint:call('get_LocalPosition')),'Invalid position: '..name)
            if name=='Hip' then rig.hip=c.position else rig.cog=c end
        end
        visited[name]=c
        rig.channels[#rig.channels+1]=c
        return c.ancestor
    end
    for name in pairs(tracks) do visit(lookup(transform,name)) end
    return rig
end

function M.return_stance(transform,bones)
    local root,hip=lookup(transform,'root'),lookup(transform,'Hip')
    if not root or not hip then return nil end
    local rotation=Q.quat(root:call('get_Rotation'))
    local position=Q.rotate(Q.inverse(rotation),Q.sub(hip:call('get_Position'),root:call('get_Position')))
    local pose={}
    for _,row in ipairs(bones) do
        local joint=lookup(transform,row[1])
        local q=joint and Q.quat(joint:call('get_LocalRotation'))
        if not q then return nil end
        pose[row[1]]=q
    end
    return {hip=position,pose=pose}
end

function M.return_model(rig,transform,bones,stance)
    local root=lookup(transform,'root')
    if not root or not stance then return nil end
    local model={root={p=Q.vec(root:call('get_Position')),q=Q.quat(root:call('get_Rotation'))},
        offset={},initial={},stand={},stand_hip=rig.hip,actor=Q.vec(transform:call('get_Position'))}
    if not model.root.p or not model.root.q or not model.actor then return nil end
    for _,c in ipairs(rig.channels) do
        local joint=lookup(transform,c.name)
        if not joint or joint:get_address()~=c.id then return nil end
        local rotation=Q.quat(joint:call('get_LocalRotation'))
        if not rotation then return nil end
        model.initial[c.name],model.stand[c.name]=rotation,stance.pose[c.name] or c.saved
    end
    for _,row in ipairs(bones) do
        local name,parent=row[1],row[2]
        local joint=lookup(transform,name)
        if not joint or not model.initial[name] or joint:call('get_Parent'):call('get_Name')~=parent then return nil end
        model.offset[name]=Q.vec(joint:call('get_LocalPosition'))
        if not model.offset[name] then return nil end
    end
    model.initial_hip=model.offset.Hip
    -- Keep the leased COG position and reconstruct the rendered standing Hip under it.
    local target=Q.sub(stance.hip,model.offset.COG)
    model.stand_hip=Q.rotate(Q.inverse(model.stand.COG),target)
    return model
end

function M.pause(rig,transform)
    local lease=assert(Motion.prepare(transform))
    local ok,err=Motion.pause(lease)
    for _,item in ipairs(lease.items) do
        if item.touched then rig.motion[item.component:get_address()]=item.saved end
    end
    assert(ok,err)
end

local function set_rotation(joint,q,thigh)
    -- Wilds hip and thigh helpers distinguish q from -q. Use the short local
    -- rotation after IK, leaving the sampled pose and saved native sign intact.
    if thigh and q.w<0 then
        return joint:call('set_LocalRotation',Quaternion.new(-q.w,-q.x,-q.y,-q.z))~=false
    end
    return joint:call('set_LocalRotation',Quaternion.new(q.w,q.x,q.y,q.z))~=false
end
local function set_position(joint,p)
    return joint:call('set_LocalPosition',Vector3f.new(p.x,p.y,p.z))~=false
end

-- Native leg constraints translate the parent of Hip even while Motion is paused.
function M.hold_cog(rig,transform)
    local c=rig.cog
    if not c or not c.touched then return end
    local j=lookup(transform,c.name)
    assert(j and j:get_address()==c.id,'COG changed')
    assert(set_position(j,c.position),'COG write failed')
end

function M.apply(rig,transform,pose,position,render,joints)
    for i,c in ipairs(rig.channels) do
        local j=joints and joints[i] or lookup(transform,c.name)
        assert(j and j:get_address()==c.id,'Joint changed: '..c.name)
        c.touched=true
        assert(set_rotation(j,pose[c.name],c.thigh),'Rotation write failed: '..c.name)
        if c.position then
            assert(set_position(j,c.name=='Hip' and position or render and c.stage or c.position),c.name..' write failed')
        end
    end
end

local function restore_joint(c,j)
    set_rotation(j,c.saved)
    if c.position then
        set_position(j,c.position)
        assert(Q.distance(j:call('get_LocalPosition'),c.position)<.001,c.name..' restore failed')
    end
    assert(Q.angle(Q.quat(j:call('get_LocalRotation')),Q.quat(c.saved))<.1,'Restore failed: '..c.name)
    c.touched=false
end

local function restart_leg_ik(transform,cog,cat)
    local joint=lookup(transform,cog.name)
    if not joint or joint:get_address()~=cog.id then return end
    if cat then
        local spine=transform:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('via.motion.IkLegSpine'))
        if spine and spine:call('get_Enabled') and spine:call('get_CogJointHash')==joint:call('get_NameHash') then
            spine:call('restart')
        end
        return
    end
    local leg=transform:call('get_GameObject'):call('getComponent(System.Type)',sdk.typeof('via.motion.IkLeg2'))
    if leg and leg:call('get_Enabled') and leg:call('get_EnableGroundAdjust')
        and leg:call('get_CenterJointNameHash')==joint:call('get_NameHash') then
        leg:call('restart')
    end
end

-- A song change needs the original joint transforms for calibration, but the
-- native animation and leg IK must remain suspended until the final stop.
function M.restore_pose(rig,transform)
    local same_target=M.matches(transform,rig.target)
    if not same_target then rig.replaced=true end
    rig.restart_leg_ik=rig.restart_leg_ik or (rig.cog and rig.cog.touched)
    local failure
    for i=#rig.channels,1,-1 do
        local c=rig.channels[i]
        if c.touched and same_target then
            local j=lookup(transform,c.name)
            if j and j:get_address()==c.id then
                local ok,err=pcall(restore_joint,c,j)
                if not ok then failure=err end
            else
                rig.replaced=true
            end
        end
    end
    -- Do not resume native animation over an incompletely restored live pose.
    if failure then error(failure,0) end
end

function M.restore(rig,transform)
    M.restore_pose(rig,transform)
    if next(rig.motion) then
        local live=assert(Motion.current(transform))
        for _,item in ipairs(live.items) do
            local saved=rig.motion[item.component:get_address()]
            if saved~=nil then item.touched=true;item.saved=saved end
        end
        assert(Motion.restore(live))
    end
    -- Ground adjustment remembers the dance pose even when its COG write was overridden.
    if rig.restart_leg_ik and not rig.replaced then
        rig.restart_leg_ik=nil
        local ok,err=pcall(restart_leg_ik,transform,rig.cog,rig.cat)
        if not ok then log.error('[WDS] Ground IK restart failed: '..tostring(err)) end
    end
end

return M
