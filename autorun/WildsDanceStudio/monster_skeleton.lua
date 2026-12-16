-- Describe only the chains used by a solver. Enemy names and list categories
-- identify individuals in the UI, not their joint conventions.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}
local sides={'L_','R_'}
local zero={x=0,y=0,z=0}
local function length(v)return Q.distance(v,zero) end

function M.read(xf,live)
    local base,rest,channels={},{},{}
    local s={base=base,rest=rest,channels=channels,bind={}}
    local function joint(name)return xf:call('getJointByName',name) end
    local function add(name,parent)
        local j=joint(name)
        local up=j and j:call('get_Parent')
        if not up or up:call('get_Name')~=parent then return end
        local p=Q.vec(j:call('get_BaseLocalPosition'))
        local q=Q.quat(j:call('get_BaseLocalRotation'))
        if not p or not q then return end
        s.bind[name]=p
        -- Local bone lengths include model-specific retargeting. Never use
        -- the moving Hip, carrier or split spine as the standing reference.
        if live and parent~='root' and name~='Hip' and parent~='root_1' then
            p=Q.vec(j:call('get_LocalPosition')) or p
        end
        rest[name],base[name]=q,p
        channels[#channels+1]={name=name,id=j:get_address(),parent=parent}
        return name
    end
    local function chain(parent,k,keys)
        for suffix in keys:gmatch('%S+') do
            parent=add(k..suffix,parent)
            if not parent then return end
        end
        return parent
    end
    local function series(parent,key)
        local n=0
        while joint(key..n) do
            parent=add(key..n,parent)
            if not parent then return end
            n=n+1
        end
        return n,parent
    end
    local function tail()
        if joint('Tail0') then s.tail,s.nextTail='Tail0','Tail1'
        elseif joint('Tail_00') then s.tail,s.nextTail='Tail_00','Tail_01'
        else s.tail='Tail' end
        return add(s.tail,'Hip') and (not s.nextTail or add(s.nextTail,s.tail))
    end
    s.split=joint('root_2')~=nil
    if s.split then
        if not chain('root','','root_2 Hip') or not chain('root','','root_1 Chest') then return end
        local n=0
        while joint('Spine'..n) do
            if not add('Spine'..n,'root') then return end
            n=n+1
        end
        if n==0 or base.root_2.z>=base.root_1.z then return end
        s.spines,s.span=n,base.root_1.z-base.root_2.z
    elseif not add('Hip','root') then return end

    if joint('L_Multi0_Leg0') then
        if s.split or not add('Head','Hip') or not tail() or base.Hip.y<=0 or base.Head.z<=0 then return end
        for _,k in ipairs(sides) do
            if not chain('Hip',k,'Arm0 Arm1 Arm2 Arm3 Arm4 Arm5 Arm6') then return end
            local n=0
            while joint(k..'Multi'..n..'_Leg0') do
                local prefix=k..'Multi'..n..'_'
                local last=chain('Hip',prefix,'Leg0 Leg1 Leg2 Leg3 Leg4 Leg5')
                -- Multi0_MiddleF1 belongs to Multi1_Leg5 on the measured rig.
                if not last or not add(k..'Multi0_MiddleF'..n,last) or joint(prefix..'Leg6') then return end
                if length(base[prefix..'Leg3'])==0 or length(base[prefix..'Leg4'])==0 then return end
                n=n+1
            end
            if n<2 or s.pairs and n~=s.pairs then return end
            s.pairs=n
        end
        s.family='Multi-legged'
        return s
    end

    if not s.split then
        if joint('Spine') then
            if not chain('Hip','','Spine Chest Head') or not tail() or not s.nextTail then return end
            for _,k in ipairs(sides) do
                if not add(k..'ArmU0','Chest') or not add(k..'LegU0','Hip')
                    or joint(k..'LegL0') or joint(k..'ArmL0') then return end
            end
            if base.Hip.y<=0 or base.Head.z<=0 or base.L_LegU0.x<=base.R_LegU0.x or base[s.tail].z>=0 then return end
            s.family='Lizard'
            return s
        end
        local n,last=series('Hip','Spine')
        if not n or n==0 then return end
        s.spines=n
        if not joint('Chest') then
            if not add('Head',last) or not tail() or base.Hip.y<=0 or base.Head.z<=0 or base[s.tail].z>=0 then return end
            for _,k in ipairs(sides) do
                if joint(k..'LegU0') or joint(k..'ArmU0') or joint(k..'WingU0') then return end
            end
            s.family='Segmented'
            return s
        end
        if not add('Chest',last) then return end
        s.span=base.Chest.z
        for i=0,n-1 do s.span=s.span+base['Spine'..i].z end
        if s.span<=0 then return end
    end
    local n,last=series('Chest','Neck')
    if not n or n==0 or not add('Head',last) or base.Head.z<=0 or not tail() or not s.nextTail then return end
    s.necks=n
    s.reach=length(base.Head)
    for i=0,n-1 do s.reach=s.reach+length(base['Neck'..i]) end

    for _,k in ipairs(sides) do
        local sign=k=='L_' and 1 or -1
        local function limb(parent,stem,tip)
            local u=k..stem..'U'
            if not add(u..'0',parent) then return end
            local pivot=u..'0'
            if joint(u..'1') then pivot=add(u..'1',pivot) end
            return pivot and chain(pivot,k,stem..'L0 '..tip..'0 '..tip..'1')
        end
        local function digits(parent,stem)
            local key=k..'Middle'..stem
            return chain(parent,k,'Middle'..stem..'0 Middle'..stem..'1') and
                (not joint(key..'2') or add(key..'2',key..'1')) and length(base[key..'1'])>0
        end
        local function down(name)return base[k..name].y<-.95*length(base[k..name]) end
        if not limb('Hip','Leg','Foot') or not add(k..'Foot2',k..'Foot1')
            or not digits(k..'Foot2','F') or sign*base[k..'LegU0'].x<=0
            or not down('LegL0') or not down('Foot0') or not down('Foot1')
            or base[k..'LegU1'] and not down('LegU1') then return end
        local family
        if joint(k..'WingU0') then
            if not chain('Chest',k,'ScapulaW WingU0 WingU1 WingL0 HandW0') then return end
            for _,key in ipairs({'WingU1','WingL0','HandW0'}) do
                if sign*base[k..key].x<.95*length(base[k..key]) or sign*base[k..key].x<=0 then return end
            end
            family='Winged'
        else
            local parent='Chest'
            if joint(k..'Scapula_sub') then parent=add(k..'Scapula_sub',parent) end
            if not parent or not add(k..'Scapula',parent) or not limb(k..'Scapula','Arm','Hand') then return end
            local arm,hand=base[k..'ArmL0'],base[k..'Hand0']
            if sign*arm.x>.95*length(arm) and sign*hand.x>.95*length(hand) then
                if not base[k..'ArmU1'] or sign*base[k..'ArmU1'].x<=0 then return end
                family='Primate'
            elseif down('ArmL0') and down('Hand0') and (not base[k..'ArmU1'] or down('ArmU1')) then
                local upper=Q.add(base[k..'ArmU1'] or zero,arm)
                local lower=Q.add(base[k..'LegU1'] or zero,base[k..'LegL0'])
                if not s.split and length(upper)+length(hand)<.65*(length(lower)+length(base[k..'Foot0'])) then
                    family='Biped'
                elseif digits(k..'Hand1','H') then family='Quadruped' end
            end
        end
        if not family or s.family and family~=s.family then return end
        if family~='Quadruped' and (s.split or not down('Foot2')) then return end
        if family~='Biped' and base.Hip.y<=0 then return end
        s.family=family
    end
    return s
end

return M
