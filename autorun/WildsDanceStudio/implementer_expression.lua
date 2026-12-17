local M={}
local owner='Wilds Dance Studio'
local lease={ttl=.25}
local direct={
    ['あ']={'v_aa','vrc.v_aa','mouth_a1','mouth_a','jawOpen'},
    ['い']={'v_ih','vrc.v_ih','mouth_i1','mouth_i'},
    ['い２']={'い2','い','v_ih','vrc.v_ih','mouth_i1','mouth_i'},
    ['う']={'v_ou','vrc.v_ou','mouth_u1','mouth_u','mouthPucker'},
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
shapes['い２']=shapes['い']

local function normalize(name) return name:lower():gsub('[%s_.-]','') end

local function index_channels(api)
    local keys,signals,aliases={},{},{}
    for _,channel in ipairs(api.channels()) do
        local key=normalize(channel.name)
        if keys[key]==nil then keys[key]=channel.name else keys[key]=false end
    end
    -- Only use the loaded SKS profile for channels present in the public API.
    local core=package.loaded['ShapeKeySystem_Core.API']
    local state=type(core)=='table' and core.public==api and core.state
    local nodes=state and state.mapping and state.mapping.nodes
    local function index(node,name)
        if not node or (tonumber(node.k) or 1)<=0 then return end
        if node.s then signals[node.s]=signals[node.s] or name end
        -- Ignore conditional products and differences (e.g. 1 - blink).
        for _,child in ipairs(node.sum or node.min or node.max or {}) do index(child,name) end
    end
    if state and state.expression then
        for _,c in ipairs(state.expression.channels or {}) do
            if c.present then
                local short=c.name:match('([^.]+)$') or c.name
                local name=keys[normalize(c.name)] or keys[normalize(short:gsub('_[Ll][Oo][Dd]%d+$',''))]
                if name and c.canonical then
                    -- SKS can accept a lease on a display name (v_aa) without
                    -- resolving its expression slot (vrc.v_aa).
                    if normalize(name)~=normalize(c.canonical) then
                        aliases[c.canonical]=name
                        keys[normalize(name)]=c.canonical
                        name=c.canonical
                    end
                    if nodes then index(nodes[c.canonical],name) end
                end
            end
        end
    end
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
    signals.browInnerUp=signals.browInnerUp or keys.browinnerup
    signals.blink=signals.blink or keys.vrcblink or keys.eyemabataki
    signals.funnel=signals.funnel or keys.mouthfunnel or keys.mouthpucker or keys.mouthu1 or keys.mouthu
    signals.jawOpen=signals.jawOpen or keys.jawopen or keys['あ'] or keys.vaa or keys.vrcvaa
        or keys.moutha1 or keys.moutha
    signals.smile=signals.smile or keys['口角上げ']
    return keys,signals,aliases
end

local function targets(source,keys,signals)
    local exact=keys[normalize(source)]
    for _,alias in ipairs(direct[source] or {}) do exact=exact or keys[normalize(alias)] end
    if exact then return {[exact]=1} end
    local result={}
    local function add(name,gain)
        result[name]=math.max(result[name] or 0,gain)
    end
    for signal,gain in pairs(shapes[source] or {}) do
        local left,right=signals[signal..'.L'],signals[signal..'.R']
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
    if next(result) then return result end
end

function M.open(raw)
    assert(raw and type(raw.tracks)=='table','Invalid expression companion')
    local tracks={}
    for name,keys in pairs(raw.tracks) do
        if #keys>0 then tracks[#tracks+1]={name=name,keys=keys} end
        for i,key in ipairs(keys) do
            assert(type(key[2])=='number' and key[2]==key[2] and key[1]>=0
                and (i==1 or key[1]>keys[i-1][1]),'Invalid expression key: '..name)
        end
    end
    table.sort(tracks,function(a,b)return a.name<b.name end)
    return {tracks=tracks,next_scan=0,bindings={},status='Starting'}
end

function M.available()
    local api=rawget(_G,'ShapeKeySystemAPI')
    return api and api.is_ready and api.is_ready() and api
end

local function resolve(s,api,now)
    s.next_scan=now+1
    if s.api and s.api~=api then
        M.restore(s)
        s.applied={}
    end
    s.api=api
    s.bindings={}
    if not api then s.status='ShapeKeySystem channels unavailable';return end
    local keys,signals,aliases=index_channels(api)
    s.aliases=aliases
    local missing={}
    for _,track in ipairs(s.tracks) do
        local weights=targets(track.name,keys,signals)
        if weights then s.bindings[#s.bindings+1]={weights=weights,keys=track.keys,source=track.name}
        else missing[#missing+1]=track.name end
    end
    s.status=string.format('%d/%d tracks',#s.bindings,#s.tracks)
    if #missing>0 then s.status=s.status..' | unsupported: '..table.concat(missing,', ') end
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
    local api=M.available()
    if api~=s.api or now>=s.next_scan then resolve(s,api,now) end
    if not api then return end
    local desired={}
    for _,track in ipairs(s.bindings) do
        local weight=math.max(0,math.min(1,M.sample(track.keys,time)))
        for name,gain in pairs(track.weights) do desired[name]=math.max(desired[name] or 0,weight*gain) end
    end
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
    local api=rawget(_G,'ShapeKeySystemAPI')
    if api and api==s.api then api.release_all(owner) end
end

return M
