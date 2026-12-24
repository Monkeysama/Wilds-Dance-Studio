local Eyes=require('WildsDanceStudio.eye_follow')
local cfg=require('WildsDanceStudio.playback_controls').global
local M={}
local owner='Wilds Dance Studio'
local lease={ttl=.25}
local direct={
    ['あ']={'v_aa','vrc.v_aa','mouth_a1','mouth_a','jawOpen'},
    ['い']={'v_ih','vrc.v_ih','mouth_i1','mouth_i'},
    ['う']={'v_ou','vrc.v_ou','mouth_u1','mouth_u'},
    ['え']={'v_ee','vrc.v_e','mouth_e1','mouth_e'},
    ['お']={'v_oh','vrc.v_oh','mouth_o1','mouth_o'},
    ['ウィンク']={'ウィンク２'},['ウィンク右']={'ｳｨﾝｸ２右'},
    ['笑い']={'eye_warai'},
}

-- Each component is a signal from the active SKS profile and a peak weight.
-- Dedicated visemes take priority over these approximations.
local shapes={
    ['あ']={jawOpen=1},
    ['い']={stretch=.95,jawOpen=.22},
    ['う']={funnel=1},
    ['え']={stretch=.72,jawOpen=.48},
    ['お']={funnel=.72,jawOpen=.62,funnelTogether=.32},
    ['ん']={lipsTogether=1,press=.65},
    ['ワ']={jawOpen=1,smile=.8},
    ['まばたき']={blink=1},
    ['ウィンク']={['blink.L']=1},['ウィンク右']={['blink.R']=1},
    ['笑い']={blink=.88,cheekSquint=.65,eyeSquint=.35},
    ['びっくり']={eyeWide=1},['じと目']={eyeSquint=1},
    ['にやり']={smile=1},['口角上げ']={smile=1},['口角下げ']={frown=1},
    ['困る']={browInnerUp=1},['怒り']={browBring=1},
    ['真面目']={browBring=.65,browDown=.55},['にこり']={browInnerUp=.55,browOuterUp=.35},
    ['上']={browOuterUp=1},['下']={browDown=1},
}
-- ARKit separates the jaw from lip rounding. A funnel alone can leave
-- the lips closed, unlike a dedicated U shape on a Japanese avatar.
local arkit_vowels={
    ['あ']={jawOpen=1},
    ['い']={jawOpen=.38,stretch=.72},
    ['う']={jawOpen=.5,funnel=.52,funnelTogether=.38},
    ['え']={jawOpen=.68,stretch=.58},
    ['お']={jawOpen=.81,funnel=.45,funnelTogether=.49},
}
local variants={
    ['い２']='い',['い2']='い',['にやり２']='にやり',['にやり2']='にやり',['にっこり']='にやり',
    ['ウィンク２']='ウィンク',['ウィンク2']='ウィンク',
    ['ｳｨﾝｸ２右']='ウィンク右',['ウィンク２右']='ウィンク右',['ウィンク2右']='ウィンク右',
}
-- These have no single corresponding SKS signal. Keep dedicated poses
-- ahead of approximations made by mixing several signals.
local dedicated={
    ['い']=true,['え']=true,['お']=true,['ん']=true,['ワ']=true,
    ['笑い']=true,['真面目']=true,['にこり']=true,
}

shapes.jaw_open_pose={jawOpen=1}
shapes.c_glabella_down_pose={browBring=1}
shapes.c_glabella_up_pose={browInnerUp=1}
shapes.mouth_up_pose={['mouthMove.up']=1}
shapes.mouth_down_pose={['mouthMove.down']=1}
shapes.jaw_up_pose={chinRaise=1}
shapes.jaw_left_pose={['mouthMove.left']=1}
shapes.jaw_right_pose={['mouthMove.right']=1}
shapes.jaw_forward_pose={jawForward=1}
shapes.tongue_forward_pose={tongueOut=1}
shapes.c_nose_wrinkler_pose={sneer=1}
shapes.phoneme_mbp_pose={press=1,lipsTogether=1}
shapes.phoneme_ch_pose={funnel=.6,stretch=.3}
shapes.phoneme_fv_pose={lowerLipRoll=.65,upperLipUp=.35}
shapes.phoneme_oo_pose={funnel=1,funnelTogether=.65}
shapes.look_left_pose={eyeLookOutLeft=1,eyeLookInRight=1}
shapes.look_right_pose={eyeLookInLeft=1,eyeLookOutRight=1}
shapes.look_up_pose={eyeLookUpLeft=1,eyeLookUpRight=1}
shapes.look_down_pose={eyeLookDownLeft=1,eyeLookDownRight=1}
shapes.eye_convergence_pose={eyeLookInLeft=1,eyeLookInRight=1}
for _,side in ipairs({'L','R'}) do
    for key,signal in pairs({blink='blink',wide='eyeWide',brow_down='browDown',brow_up='browOuterUp',
        smile='smile',frown='frown',lip_corner_narrow='funnel',lip_corner_wide='stretch',
        lower_lip_down='lowerLipDown',lower_lip_up='press',upper_lip_lower='lipsTogether',
        upper_lip_raiser='upperLipUp',squint_inner='eyeSquint',squeeze='eyeSquint',
        upperliddown='blink',brow_squeeze_in='browBring',brow_inner='browInnerUp',
        cheek_up='cheekSquint',sneer='sneer',dimple='dimple',puff='puff'}) do
        shapes[side:lower()..'_'..key..'_pose']={[signal..'.'..side]=1}
    end
    local suffix=side=='L' and 'Left' or 'Right'
    for _,dir in ipairs({'Up','Down','Left','Right'}) do
        local eye=dir
        if dir=='Left' or dir=='Right' then eye=dir==suffix and 'Out' or 'In' end
        shapes[side:lower()..'_look_'..dir:lower()..'_pose']={['eyeLook'..eye..suffix]=1}
    end
end

local function normalize(name) return name:lower():gsub('[%s_.-]','') end

local function index_channels(api)
    local keys,signals,aliases,parts={},{},{},{}
    for _,channel in ipairs(api.channels()) do
        parts[channel.name]=channel.parts
        local key=normalize(channel.name)
        if keys[key]==nil then keys[key]=channel.name else keys[key]=false end
    end
    -- Only use the loaded SKS profile for channels present in the public API.
    local core=package.loaded['ShapeKeySystem_Core.API']
    local state=type(core)=='table' and core.public==api and core.state
    local nodes=state and state.mapping and state.mapping.nodes
    local function index(node,name,primary)
        if not node or (tonumber(node.k) or 1)<=0 then return end
        -- A dedicated control wins over a secondary input to a composite.
        if node.s and (primary or not signals[node.s]) then signals[node.s]=name end
        if node.eye then
            -- SKS gaze nodes use signed eye angles. Positive yaw is actor left.
            local positive=(node.sign or 1)>0
            local left=node.eye=='L'
            local direction=node.axis=='pitch' and (positive and 'Up' or 'Down')
                or (positive==left and 'Out' or 'In')
            local key='eyeLook'..direction..(left and 'Left' or 'Right')
            signals[key]=name
        end
        -- Ignore conditional products and differences (e.g. 1 - blink).
        for _,child in ipairs(node.sum or node.min or node.max or {}) do index(child,name) end
    end
    if state and state.expression then
        local resolved={}
        for _,c in ipairs(state.expression.channels or {}) do
            if c.present and c.canonical then
                local short=c.name:match('([^.]+)$') or c.name
                local name=keys[normalize(c.name)] or keys[normalize(short:gsub('_[Ll][Oo][Dd]%d+$',''))]
                if name then
                    -- SKS can accept a lease on a display name (v_aa) without
                    -- resolving its expression slot (vrc.v_aa).
                    if normalize(name)~=normalize(c.canonical) then aliases[c.canonical]=name end
                    resolved[normalize(name)]=c.canonical
                    resolved[normalize(c.canonical)]=c.canonical
                    if nodes then index(nodes[c.canonical],c.canonical,true) end
                end
            end
        end
        for key,name in pairs(resolved) do keys[key]=name end
    end
    return keys,signals,aliases,parts
end

local function fallback_signals(keys)
    local signals={}
    local function pair(signal,left,right)
        local l,r=keys[normalize(left)],keys[normalize(right)]
        if l then signals[signal..'.L']=signals[signal..'.L'] or l end
        if r then signals[signal..'.R']=signals[signal..'.R'] or r end
    end
    pair('blink','eyeBlinkLeft','eyeBlinkRight')
    pair('blink','eye_mabataki_L','eye_mabataki_R')
    pair('eyeSquint','eyeSquintLeft','eyeSquintRight')
    pair('eyeWide','eyeWideLeft','eyeWideRight')
    pair('stretch','mouthStretchLeft','mouthStretchRight')
    pair('smile','mouthSmileLeft','mouthSmileRight')
    pair('frown','mouthFrownLeft','mouthFrownRight')
    pair('browBring','browDownLeft','browDownRight')
    pair('browDown','browDownLeft','browDownRight')
    pair('browOuterUp','browOuterUpLeft','browOuterUpRight')
    pair('lowerLipDown','mouthLowerDownLeft','mouthLowerDownRight')
    pair('press','mouthPressLeft','mouthPressRight')
    pair('upperLipUp','mouthUpperUpLeft','mouthUpperUpRight')
    pair('cheekSquint','cheekSquintLeft','cheekSquintRight')
    pair('sneer','noseSneerLeft','noseSneerRight')
    pair('dimple','mouthDimpleLeft','mouthDimpleRight')
    signals['mouthMove.left']=keys.jawleft or keys.mouthleft
    signals['mouthMove.right']=keys.jawright or keys.mouthright
    signals.jawForward=keys.jawforward
    signals.tongueOut=keys.tongueout
    signals.lowerLipRoll=keys.mouthrolllower
    for _,direction in ipairs({'In','Out','Up','Down'}) do
        for _,side in ipairs({'Left','Right'}) do
            local name='eyeLook'..direction..side
            signals[name]=keys[name:lower()]
        end
    end
    signals.browInnerUp=keys.browinnerup
    signals.blink=keys.vrcblink or keys.eyemabataki
    signals.funnel=keys.mouthfunnel or keys.mouthpucker or keys.mouthu1 or keys.mouthu
    signals.funnelTogether=keys.mouthpucker
    signals.jawOpen=keys.jawopen or keys['あ'] or keys.vaa or keys.vrcvaa
        or keys.moutha1 or keys.moutha
    signals.smile=keys['口角上げ']
    return signals
end

local function targets(source,keys,profile,fallback,arkit)
    -- A shared horizontal iris control cannot drive the eyes toward each other.
    if source=='eye_convergence_pose' and profile.eyeLookInLeft
        and profile.eyeLookInLeft==profile.eyeLookOutRight then return end
    local exact=keys[normalize(source)]
    if source=='い２' then exact=exact or keys['い2'] end
    source=variants[source] or source
    exact=exact or keys[normalize(source)]
    for _,alias in ipairs(direct[source] or {}) do exact=exact or keys[normalize(alias)] end
    local vowel=arkit and arkit_vowels[source]
    -- Some profiles use a vowel key as their only jaw opening control.
    if exact and (dedicated[source] or vowel) and exact~=(profile.jawOpen or fallback.jawOpen) then
        return {[exact]=1}
    end
    local result,bound={},false
    local function add(name,gain)
        result[name]=math.max(result[name] or 0,gain)
    end
    for signal,gain in pairs(vowel or shapes[source] or {}) do
        local left,right=profile[signal..'.L'],profile[signal..'.R']
        local signals=profile
        if profile[signal] or left and right then
            bound=true
        else
            signals=fallback
            if signal=='funnel.L' or signal=='funnel.R' then
                if fallback.funnel then add(fallback.funnel,gain) end
            end
            left,right=fallback[signal..'.L'],fallback[signal..'.R']
        end
        if left and right then
            add(left,gain)
            add(right,gain)
        elseif signals[signal] then
            local name=signals[signal]
            -- A shared blink cannot wink on just one side.
            if not (signal=='blink.L' and name==signals['blink.R']
                or signal=='blink.R' and name==signals['blink.L']) then add(name,gain) end
        end
    end
    if exact and not bound and not vowel then return {[exact]=1} end
    if vowel then
        -- A held idle pose can keep pressing the lips through every syllable.
        -- An explicit closing track still wins over these neutral values.
        if keys.mouthclose then add(keys.mouthclose,0) end
        if keys.mouthpressleft then add(keys.mouthpressleft,0) end
        if keys.mouthpressright then add(keys.mouthpressright,0) end
    end
    if next(result) then return result,vowel~=nil end
end

function M.open(raw)
    assert(raw and type(raw.tracks)=='table','Invalid expression companion')
    local tracks={}
    for name,keys in pairs(raw.tracks) do
        local track={name=name,keys=keys}
        if #keys>0 then tracks[#tracks+1]=track end
        for i,key in ipairs(keys) do
            assert(type(key[2])=='number' and key[2]==key[2] and key[1]>=0
                and (i==1 or key[1]>keys[i-1][1]),'Invalid expression key: '..name)
            if key[2]>.001 then track.active=true end
        end
    end
    table.sort(tracks,function(a,b)return a.name<b.name end)
    return {tracks=tracks,next_scan=0,bindings={},status='Starting'}
end

function M.available()
    local api=rawget(_G,'ShapeKeySystemAPI')
    return api and api.is_ready and api.is_ready() and api
end

-- Model replacements often share a skeleton. Prefer the worn face part.
function M.model()
    local api=M.available()
    if not api then return end
    for _,channel in ipairs(api.channels()) do
        local name=normalize(channel.name)
        if name:find('eye') or name:find('mouth') or name=='jawopen' then
            local part=channel.parts and channel.parts[1]
            if part then return tostring(part) end
        end
    end
end

local ef_sources={['あ']='jawopen',['あ２']='jawopen',['あ2']='jawopen',
    ['い']='efi',['い２']='efi',['い2']='efi',['う']='efu',['え']='efe',['お']='efo',['ワ']='jawopen'}

local function resolve(s,api,now)
    s.next_scan=now+1
    if s.api and s.api~=api then
        M.restore(s)
        s.applied={}
    end
    s.api=api
    s.bindings={}
    s.ef,s.gaze_keys,s.eyes=nil,nil,nil
    s.eye_poses,s.ef_mouth=cfg.eye_poses,cfg.ef_mouth
    if not api then s.gaze=nil;s.status='ShapeKeySystem channels unavailable';return end
    local keys,signals,aliases,parts=index_channels(api)
    local ef=cfg.ef_mouth and keys.jawopen and keys.efi and keys.efu and keys.efe and keys.efo
    local fallback=fallback_signals(keys)
    Eyes.resolve(s,keys,signals,fallback,parts,aliases)
    local arkit=keys.jawopen and keys.mouthfunnel and keys.mouthpucker
        and keys.mouthstretchleft and keys.mouthstretchright
    s.aliases=aliases
    local missing={}
    for _,track in ipairs(s.tracks) do
        local weights,vowel=targets(track.name,keys,signals,fallback,arkit)
        if s.eyes then weights=Eyes.bind(keys,track.name,weights) end
        local viseme=ef and ef_sources[track.name]
        if viseme then
            s.ef=keys
            weights,vowel={[keys[viseme]]=1},true
        end
        if weights and track.active and s.gaze_keys then
            for key in pairs(weights) do
                if s.gaze_keys[key] then s.has_gaze=true;break end
            end
        end
        if weights then s.bindings[#s.bindings+1]={weights=weights,keys=track.keys,source=track.name,vowel=vowel}
        else missing[#missing+1]=track.name end
    end
    s.status=string.format('%d/%d tracks',#s.bindings,#s.tracks)
    if #missing>0 then s.status=s.status..' | unsupported: '..table.concat(missing,', ') end
end

-- A missing actor mapping must never route NPC weights to the hunter.
local function actor_api(xf)
    local root=rawget(_G,'ShapeKeySystemAPI')
    if root and root.actor_of and root.actor_expression then
        local id=root.actor_of(xf)
        if id and id~='' and id~='hunter' then return root.actor_expression(id) end
    end
end

function M.actor(xf)
    local ok,api=pcall(actor_api,xf)
    if ok then return api end
end

function M.npc(track,dancer,xf)
    if dancer.kind~='Human NPC' then return false end
    local api=dancer.faceApi or M.actor(xf)
    if not api then return false end
    local ok=pcall(resolve,track,api,os.clock())
    if ok and #track.bindings>0 then track.scoped=api;return true end
    return false
end

function M.supported(track)
    local api=M.available()
    if not api then return false end
    resolve(track,api,os.clock())
    return #track.bindings>0
end

function M.sample(keys,time)
    local lo,hi=1,#keys
    while hi-lo>1 do
        local mid=(lo+hi)//2
        if keys[mid][1]<=time then lo=mid else hi=mid end
    end
    local a,b=keys[lo],keys[hi]
    if time<a[1] then return 0 end
    if time>=b[1] then return b[2] end
    return a[2]+(b[2]-a[2])*(time-a[1])/(b[1]-a[1])
end

local function occupied(api,name)
    local _,controller=api.get(name)
    return controller and controller:match('^external:') and controller~='external:'..owner
end

function M.apply(s,time,now)
    local api=s.scoped or M.available()
    if api~=s.api or now>=s.next_scan or s.eye_poses~=cfg.eye_poses or s.ef_mouth~=cfg.ef_mouth then resolve(s,api,now) end
    if not api then return end
    local desired,vowels,total={},nil,0
    for _,track in ipairs(s.bindings) do
        local weight=math.max(0,math.min(1,M.sample(track.keys,time)))
        if track.vowel then
            vowels=vowels or {}
            total=total+weight
            for name,gain in pairs(track.weights) do vowels[name]=(vowels[name] or 0)+weight*gain end
        else
            for name,gain in pairs(track.weights) do desired[name]=math.max(desired[name] or 0,weight*gain) end
        end
    end
    -- Crossfading vowels share one jaw. Preserve quiet syllables and cap
    -- overlapping full-strength keys without attenuating other expressions.
    if vowels then
        local scale=math.max(1,total)
        for name,value in pairs(vowels) do desired[name]=math.max(desired[name] or 0,value/scale) end
    end
    local ef=s.ef
    if ef and vowels then
        -- Reserve the mouth for singing, including silent frames. Round O
        -- with A + U as in the shared profile, never layer full O over U.
        local a,i,u,e,o=ef.jawopen,ef.efi,ef.efu,ef.efe,ef.efo
        local ov=desired[o] or 0
        desired[a]=(desired[a] or 0)+.62*ov
        desired[i]=desired[i] or 0
        desired[e]=desired[e] or 0
        desired[u]=math.min(.9,(desired[u] or 0)+.38*ov)
        desired[o]=0
        local room=math.max(0,1-desired[a]-desired[i]-desired[e]-desired[u])
        if ef.mouthsmileleft and ef.mouthsmileright then
            local l,r=ef.mouthsmileleft,ef.mouthsmileright
            desired[l],desired[r]=math.min(room,desired[l] or 0),math.min(room,desired[r] or 0)
            room=room-math.max(desired[l],desired[r])
        end
        if ef.mouthfrownleft and ef.mouthfrownright then
            local l,r=ef.mouthfrownleft,ef.mouthfrownright
            desired[l],desired[r]=math.min(room,desired[l] or 0),math.min(room,desired[r] or 0)
        end
    end
    local vertical=Eyes.look(s,desired)
    if s.eyes and (#s.bindings>0 or vertical) then Eyes.mix(s.eyes,desired,vertical)
    else Eyes.lids(s,desired,vertical) end
    local applied={}
    local rejected=0
    for name in pairs(s.applied or {}) do
        if not desired[name] then api.release(owner,name) end
    end
    for name,weight in pairs(desired) do
        local alias=s.aliases[name]
        if occupied(api,name) or alias and occupied(api,alias) then
            if s.applied and s.applied[name] then api.release(owner,name) end
        else
            if api.set(owner,name,weight,lease) then applied[name]=weight else rejected=rejected+1 end
        end
    end
    s.applied=applied
    s.rejected=rejected
end

function M.restore(s)
    if s.scoped then s.scoped.release_all(owner);return end
    local api=rawget(_G,'ShapeKeySystemAPI')
    if api and api==s.api then api.release_all(owner) end
end

return M
