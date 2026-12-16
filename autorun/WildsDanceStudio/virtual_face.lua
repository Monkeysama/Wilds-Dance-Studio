-- Virtual dancers have no facial controller. Add only their own render
-- joints. The hunter, native enemies and ShapeKeySystem keep their inputs.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Expression=require('WildsDanceStudio.implementer_expression')
local lids=require('WildsDanceStudio.virtual_eyelids')
local M={}
local mouth={
    ['あ']=1,['い']=.26,['い２']=.26,['い2']=.26,['う']=.36,['え']=.55,['お']=.78,['ワ']=1,
    jawOpen=1,v_aa=1,v_ih=.26,v_ou=.36,v_ee=.55,v_oh=.78,
}
local eyes={
    ['まばたき']='both',['笑い']='both',['ウィンク']='L',['ウィンク２']='L',
    ['ウィンク右']='R',['ｳｨﾝｸ２右']='R',eyeBlinkLeft='L',eyeBlinkRight='R',Blink='both',
}
local function pitch(degrees)
    local a=math.rad(degrees)*.5
    return {w=math.cos(a),x=math.sin(a),y=0,z=0}
end
local function parent(j)
    local up=j and j:call('get_Parent')
    return up and up:call('get_Name')
end

-- Local opening arcs measured from the 00 motion banks. The two halves
-- hinge outwards as well as down. Preserve the resting cant of each jaw.
local function mirrored(x,y,z)
    return Q.quat({x=x,y=y,z=z,w=math.sqrt(1-x*x-y*y-z*z)})
end

local function paired(code,joint,link)
    local function pair(key,leftParent,rightParent,closed,open)
        local left,right=joint('L_'..key),joint('R_'..key)
        if parent(left)~=leftParent or parent(right)~=rightParent then return end
        local function mirror(q)return {w=q.w,x=q.x,y=-q.y,z=-q.z} end
        link(left,'jaw',closed,open)
        link(right,'jaw',mirror(closed),mirror(open))
        return true
    end
    if code=='Em0151_00_0' then
        return pair('Jaw','L_Jaw_sub','R_Jaw_sub',mirrored(.034,-.005,0),mirrored(.249,.137,.024))
    elseif code=='Em0161_00_0' then
        return pair('Jaw','L_Jaw_sub','R_Jaw_sub',mirrored(.031,-.081,.186),mirrored(.276,-.032,.20))
    elseif code=='Em0162_00_0' then
        return pair('Jaw_ReSu_off00','L_Jaw1','R_Jaw1',pitch(3.7),pitch(31))
    elseif code=='Em0154_00_0' or code=='Em0070_00_0' then
        return pair('JawFang','Jaw','Jaw',mirrored(0,-.19,0),mirrored(0,.018,0))
    elseif code=='Em0158_00_0' then
        local a,b=joint('Beak_upper'),joint('Beak_lower')
        if parent(a)=='Jaw' and parent(b)=='Jaw' then
            link(a,'jaw',pitch(-1),pitch(-19))
            link(b,'jaw',pitch(1),pitch(22))
            return true
        end
    end
end

function M.bind(xf,rig,asset,track)
    local face={links={},inputs={}}
    local function joint(k)return xf:call('getJointByName',k) end
    local function link(j,driver,rest,full)
        local key=j:call('get_Name')
        face.links[#face.links+1]={name=key,driver=driver,rest=rest,full=full}
        rig.channels[#rig.channels+1]={name=key,id=j:get_address(),parent=parent(j)}
    end

    -- A wyvern mesh is bound with the jaw wide open. An X rotation of
    -- zero is nearly closed in the native pose, not an additive offset.
    local jaw=joint('Jaw')
    face.jaw=paired(asset.code,joint,link)
    local up=parent(jaw)
    if up=='Head' or (up=='Jaw_sub' or up=='Jaw_Sub' or up=='Head_Const') and parent(joint(up))=='Head' then
        local q=Q.quat(jaw:call('get_BaseLocalRotation'))
        local angle=math.deg(2*math.atan(q.x,q.w))
        local tongue=joint('Tongue0') or joint('Tongue')
        local neutral=angle<=1 and (asset.kind=='Fish' or parent(tongue)=='Jaw')
        if math.abs(q.y)+math.abs(q.z)<.02 and (angle>=8 and angle<=56 or neutral and angle>=-12) then
            local low=neutral and angle or 1.5
            local high=neutral and low+13 or math.min(34.5,.86*angle)
            link(jaw,'jaw',pitch(low),pitch(high))
            face.jaw=true
            if parent(tongue)=='Jaw' then
                local base=Q.quat(tongue:call('get_BaseLocalRotation'))
                if math.abs(base.y)+math.abs(base.z)<.02 then
                    local rest=asset.code=='Em0021_00_0' and 5 or 0
                    link(tongue,'jaw',pitch(rest),pitch(rest-5))
                    face.tongue=true
                end
            end
        end
    end

    for key,v in pairs(lids[asset.code] or {}) do
        local j=joint(key)
        if j then
            local rest=Q.quat(j:call('get_BaseLocalRotation'))
            local delta=Q.quat({w=v[1],x=v[2],y=v[3],z=v[4]})
            link(j,key:sub(1,1),rest,Q.mul(rest,delta))
            face.blink=true
        end
    end
    if #face.links==0 then return nil,'Virtual face unavailable' end
    for _,t in ipairs(track and track.tracks or {}) do
        local name=t.name:gsub('^vrc%.','')
        local driver=face.jaw and mouth[name] and 'jaw' or face.blink and eyes[name]
        if driver then
            face.inputs[#face.inputs+1]={keys=t.keys,driver=driver,gain=mouth[name] or (name=='笑い' and .72 or 1)}
            if driver=='jaw' then face.has_lips=true else face.has_eyes=true end
        end
    end
    local status=face.jaw and (face.blink and 'Jaw and blink' or 'Jaw motion') or 'Blink'
    return face,status..' | '..(#face.inputs==0 and 'Idle face' or 'Expression track')
end

function M.apply(face,p,time)
    -- Absent channels get a small breathing cycle and occasional blink.
    -- An authored zero stays zero, even during instrumental sections.
    local value={jaw=0,L=0,R=0,both=0}
    if not face.has_lips then value.jaw=.18+.15*math.sin(2.45*time)+.03*math.sin(6.1*time) end
    if not face.has_eyes then
        local phase=(time+.24*math.sin(.91*time)+1.8)%4.1
        local t=math.max(0,1-math.abs(phase-3.5)/.10)
        value.both=t*t*(3-2*t)
    end
    for _,input in ipairs(face.inputs) do
        local weight=Expression.sample(input.keys,time)*input.gain
        value[input.driver]=math.max(value[input.driver],math.min(1,weight))
    end
    value.L,value.R=math.max(value.L,value.both),math.max(value.R,value.both)
    for _,link in ipairs(face.links) do
        p[link.name]=Q.slerp(link.rest,link.full,value[link.driver])
    end
end

return M
