-- Borrow the selected actor's facial inputs before the engine evaluates them.
local M={}
local NpcFace=require('WildsDanceStudio.npc_face')
local active,installed={}
local maps={
    ['まばたき']={{1,1},{2,1}},
    ['ウィンク']={{1,1}},
    ['ウィンク右']={{2,1}},
    ['笑い']={{1,.82},{2,.82},{31,.35},{32,.35}},
    ['にこり']={{19,.55},{20,.55}},
    ['にっこり']={{33,.55},{34,.55}},
    ['にやり']={{33,.8},{34,.8}},
    ['口角上げ']={{33,1},{34,1}},
    ['口角下げ']={{39,1},{40,1}},
    ['困る']={{19,.8},{20,.8}},
    ['怒り']={{17,.8},{18,.8}},
    ['真面目']={{17,.55},{18,.55}},
    ['下']={{17,.8},{18,.8}},
    ['上']={{21,.8},{22,.8}},
    ['あ']={{52,1}},
    -- Stretch and funnel alone leave the native jaw shut on sung I and U.
    ['い']={{37,.45},{38,.45},{52,.22}},
    ['ワ']={{52,1},{33,.8},{34,.8}},
    ['う']={{43,.55},{44,.55},{52,.29}},
    ['え']={{37,.45},{38,.45},{52,.38}},
    ['お']={{43,.62},{44,.62},{52,.5}},
}
maps['い２']=maps['い']
maps['い2']=maps['い']
maps['にやり２']=maps['にやり']
maps['ウィンク２']=maps['ウィンク']
maps['ｳｨﾝｸ２右']=maps['ウィンク右']
local vowels={['あ']=true,['い']=true,['い２']=true,['い2']=true,['う']=true,['え']=true,['お']=true}

-- Fortnite frequently combines a full smile with lip stretch and closure.
-- Both native face rigs add these movements. In the NPC profile, full closure
-- alone raises the lower lip by 22 mm. Keep blinks at full travel.
maps.jaw_open_pose={{52,.55}}
maps.c_glabella_down_pose={{15,.48},{16,.48}}
maps.c_glabella_up_pose={{19,.55},{20,.55}}
maps.eye_convergence_pose={{9,.12},{10,.12}}
maps.mouth_up_pose={{49,.25}}
maps.mouth_down_pose={{50,.25}}
maps.jaw_up_pose={{51,.32}}
maps.jaw_left_pose={{47,.27}}
maps.jaw_right_pose={{48,.27}}
maps.c_nose_wrinkler_pose={{23,.32},{24,.32}}
maps.phoneme_mbp_pose={{45,.28},{46,.28},{177,.19},{178,.19}}
maps.phoneme_ch_pose={{43,.24},{44,.24},{37,.12},{38,.12}}
maps.phoneme_fv_pose={{59,.3},{29,.16},{30,.16}}
maps.phoneme_oo_pose={{43,.42},{44,.42},{175,.27},{176,.27}}

-- 7/8 turn each eye outward, 9/10 turn it inward. Use the same directions
-- for combined and per-eye tracks. Native vertical gaze also moves the lids.
local function gaze(name,left,right,gain)
    maps[name]={{left,gain},{right,gain}}
    maps['l_'..name]={{left,gain}}
    maps['r_'..name]={{right,gain}}
end
gaze('look_left_pose',7,10,.48)
gaze('look_right_pose',9,8,.48)
gaze('look_down_pose',11,12,.4)
gaze('look_up_pose',13,14,.4)

for key,target in pairs({
    blink={1,1},wide={3,.42},squint_inner={5,.36},squeeze={5,.36},upperliddown={1,.55},
    brow_squeeze_in={15,.48},brow_down={17,.58},brow_inner={19,.55},brow_up={21,.6},
    sneer={23,.32},upper_lip_raiser={29,.33},smile={33,.55},dimple={35,.4},
    lip_corner_wide={37,.28},frown={39,.44},lower_lip_down={41,.27},lip_corner_narrow={43,.39},
    lower_lip_up={45,.32},puff={78,.55},cheek_up={109,.45},upper_lip_lower={177,.19},
}) do
    maps['l_'..key..'_pose']={target}
    maps['r_'..key..'_pose']={{target[1]+1,target[2]}}
end

-- On OtomoFace, 31/32 lift the corners, 33/34 widen the muzzle and
-- 37/38 lower the corners. A full jaw input opens by about 39 degrees.
-- The upper lids still expose the iris at the native input maximum.
local palico_maps={
    ['まばたき']={{1,1.28},{2,1.28}},
    ['ウィンク']={{1,1.28}},
    ['ウィンク右']={{2,1.28}},
    ['怒り']=maps['怒り'],['困る']=maps['困る'],
    ['笑い']={{1,.92},{2,.92},{31,.5},{32,.5}},
    ['にやり']={{31,.45},{32,.45},{33,.25},{34,.25}},
    ['口角上げ']={{31,.65},{32,.65}},
    ['口角下げ']={{37,.55},{38,.55}},
    ['あ']={{52,.68}},
    ['い']={{33,.48},{34,.48},{52,.14}},
    ['う']={{43,.42},{44,.42},{52,.11}},
    ['え']={{33,.32},{34,.32},{52,.34}},
    ['お']={{43,.32},{44,.32},{52,.48}},
    ['ワ']={{52,.68},{31,.45},{32,.45}},
}
palico_maps['い２']=palico_maps['い']

local function locate(actor,allow_demo,kind,face_id)
    if not actor then return end
    if face_id then
        -- A stand-in owns a face mesh but no NPC controller or animation layer.
        local child=actor:call('get_Child')
        while child do
            if child:call('get_GameObject'):get_address()==face_id then return child end
            child=child:call('get_Next')
        end
        return
    end
    local demo=sdk.get_managed_singleton('app.DemoMediator')
    if not allow_demo and demo and (demo:call('get_IsBusy') or demo:call('get_IsBusyLoad')) then return end
    -- Wilds Makeover Project forwards this NPC's face slot to its visible model.
    local source
    if kind and kind~='Palico' then
        local root=actor:call('get_GameObject')
        local edit=root:call('getComponent(System.Type)',sdk.typeof('app.CharacterEditRegionRoot'))
        source=edit and edit:call('getPartsObject',935285574)
        if not source then return end
    end
    local face=actor:call('get_Child')
    while face do
        local go=face:call('get_GameObject')
        if source and go:get_address()==source:get_address()
            or kind=='Palico' and go:call('get_Name')=='OtomoFace'
                and face:call('getJointByName','C_Jaw_LOD0')
                and face:call('getJointByName','L_UpEyeLid_02_LOD1')
                and face:call('getJointByName','R_UpEyeLid_02_LOD1')
            or not kind and go:call('get_Name'):match('^Player_Face') then
            local ctrl=go:call('getComponent(System.Type)',sdk.typeof('app.FacialController'))
            local motion=go:call('getComponent(System.Type)',sdk.typeof('via.motion.Motion'))
            if ctrl and motion and motion:call('getLayerCount')>0 then
                return face,ctrl,motion:call('getLayer(System.UInt32)',0)
            end
        end
        face=face:call('get_Next')
    end
end

function M.available(actor,kind)
    local face,_,layer=locate(actor,false,kind)
    return face and layer and true or false
end

local function attach()
    if installed then return end
    local type=sdk.find_type_definition('app.FacialController')
    local method=type and type:get_method('updateAfterMotion(via.motion.Motion, via.motion.TreeLayer)')
    assert(method,'Native facial animation callback unavailable')
    sdk.hook(method,function(args)
        if not next(active) then return end
        local s
        local ok,err=pcall(function()
            local controller=sdk.to_managed_object(args[2])
            s=controller and active[controller:get_address()]
            if not s or not s.weights or s.error then return end
            local layer=sdk.to_managed_object(args[4])
            if not layer or layer:get_address()~=s.layer then return end
            for _,slot in pairs(s.slots) do
                local index=layer:call('getValueIndexByNameHash(System.UInt32)',slot.hash)
                assert(index==slot.index,'Facial channel changed')
                local native=layer:call('getExtraValue(System.Int32)',index)
                if not slot.written or math.abs(native-slot.written)>.00001 then slot.native=native end
            end
            for id,slot in pairs(s.slots) do
                local value=(s.weights[id] or 0)*.01
                slot.written=value
                layer:call('setExtraValue(System.Int32, System.Single)',slot.index,value+0.0)
            end
            s.writes=s.writes+1
            s.last_write=os.clock()
        end)
        if not ok and s then s.error=tostring(err) end
    end)
    installed=true
end

function M.bind(tracks,actor,kind,face_id)
    local face,ctrl,layer=locate(actor,false,kind,face_id)
    local palico=kind=='Palico'
    if kind and not face then return nil,palico and 'Palico face unavailable' or 'NPC face unavailable' end
    assert(face and (face_id or ctrl and layer),'Hunter face animation unavailable')
    -- A paused NPC can skip updateAfterMotion even with IsJointFacial off.
    -- Its face slot still exposes the same eyelid and mouth joints.
    local hashes,profile={}
    if palico then
        profile=assert(json.load_file('WildsDanceStudio/palico_face.json'),'Palico face unavailable')
    elseif kind then
        profile=assert(json.load_file('WildsDanceStudio/npc_face.json'),'NPC face unavailable')
    else
        local raw=json.load_file('ShapeKeySystem/builtin/mhwilds/recording_catalog.json')
        assert(raw and raw.game=='mhwilds' and raw.params,'Wilds facial channel catalog unavailable')
        for _,p in ipairs(raw.params) do hashes[p.param]=p.hash end
    end
    local count=not profile and layer:call('get_ValueCount')
    local slots,bindings,missing={},{},{}
    for _,track in ipairs(tracks) do
        local map=(palico and palico_maps or maps)[track.name]
        local bound={}
        for _,target in ipairs(map or {}) do
            local id=target[1]
            if profile and profile[tostring(id)] then
                bound[#bound+1]={id=id,gain=target[2]}
            elseif not profile then
                local joint=string.format('fcParam_%03d',id)
                local hash=hashes[id]
                local index=hash and layer:call('getValueIndexByNameHash(System.UInt32)',hash)
                if index and index>=0 and index<count and face:call('getJointByName(System.String)',joint) then
                    bound[#bound+1]={id=id,index=index,hash=hash,gain=target[2],joint=joint}
                end
            end
        end
        if map and #bound==#map then
            for _,slot in ipairs(bound) do slots[slot.id]=slot end
            bindings[#bindings+1]={keys=track.keys,targets=bound,source=track.name,
                vowel=not palico and vowels[track.name]}
        else missing[#missing+1]=track.name end
    end
    if #bindings==0 then return nil,'No compatible facial inputs' end
    local s={actor=actor:get_address(),face=face:get_address(),face_id=face_id,
        ctrl=ctrl and ctrl:get_address(),layer=layer and layer:get_address(),
        slots=slots,bindings=bindings,missing=missing,writes=0,kind=kind}
    if profile then
        s.joints=NpcFace.bind(face,slots,profile)
    else
        attach()
        assert(not active[s.ctrl],'Facial controller already in use')
        active[s.ctrl]=s
    end
    return s
end

function M.apply(s,time,sample)
    if s.error then error(s.error) end
    local weights={}
    local jaw,total=0,0
    for _,binding in ipairs(s.bindings) do
        local value=math.max(0,math.min(1,sample(binding.keys,time)))
        for _,slot in ipairs(binding.targets) do
            if binding.vowel and slot.id==52 then
                -- A crossfade must not close the jaw halfway between two vowels.
                jaw,total=jaw+value*slot.gain,total+value
            else
                weights[slot.id]=math.max(weights[slot.id] or 0,value*slot.gain)
            end
        end
    end
    if total>0 then weights[52]=math.max(weights[52] or 0,jaw/math.max(1,total)) end
    s.weights=weights
end

function M.pose(s,actor)
    local face,ctrl=locate(actor,false,s.kind,s.face_id)
    assert(face and face:get_address()==s.face and (s.face_id or ctrl:get_address()==s.ctrl),
        s.kind=='Palico' and 'Palico face unavailable' or 'NPC face unavailable')
    NpcFace.apply(s.joints,face,s.weights)
    s.writes=s.writes+1
end

function M.restore(s,actor)
    if active[s.ctrl]==s then active[s.ctrl]=nil end
    if not actor or actor:get_address()~=s.actor then return end
    local face,ctrl,layer=locate(actor,true,s.kind,s.face_id)
    if s.joints then
        if face and face:get_address()==s.face then NpcFace.restore(s.joints,face) end
        return
    end
    if not face or not layer or face:get_address()~=s.face or ctrl:get_address()~=s.ctrl or layer:get_address()~=s.layer then return end
    for _,slot in pairs(s.slots) do
        local index=layer:call('getValueIndexByNameHash(System.UInt32)',slot.hash)
        if index==slot.index and slot.written then
            layer:call('setExtraValue(System.Int32, System.Single)',index,slot.native+0.0)
        end
    end
end

function M.readback(s,actor)
    if s.joints then return end
    local face,ctrl,layer=locate(actor,false,s.kind,s.face_id)
    if not face or not layer or face:get_address()~=s.face or ctrl:get_address()~=s.ctrl or layer:get_address()~=s.layer then return end
    local result={}
    for id,slot in pairs(s.slots) do
        local j=face:call('getJointByName(System.String)',slot.joint)
        if j then result[tostring(id)]={raw=layer:call('getExtraValue(System.Int32)',slot.index),z=j:call('get_LocalPosition').z} end
    end
    return result
end

return M
