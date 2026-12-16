local M={}
local owner='Wilds Dance Studio'
local lease={ttl=.25}
local channel_aliases={
    ['あ']={{'v_aa'},{'vrc.v_aa'},{'jawOpen'}},
    ['い']={{'v_ih'},{'vrc.v_ih'},{'mouthStretchLeft','mouthStretchRight'}},
    ['い２']={{'い2'},{'い'},{'v_ih'},{'vrc.v_ih'},{'mouthStretchLeft','mouthStretchRight'}},
    ['ワ']={{'あ','口角上げ'},{'jawOpen','mouthSmileLeft','mouthSmileRight'},{'あ'},{'v_aa'},{'vrc.v_aa'},{'jawOpen'}},
    ['う']={{'v_ou'},{'vrc.v_ou'},{'mouthPucker'}},
    ['え']={{'v_ee'},{'vrc.v_e'},{'mouthStretchLeft','mouthStretchRight'}},
    ['お']={{'v_oh'},{'vrc.v_oh'},{'mouthFunnel'}},
    ['まばたき']={{'eyeBlinkLeft','eyeBlinkRight'},{'vrc.Blink'},{'eye_mabataki'},{'eye_mabataki_L','eye_mabataki_R'}},
    ['ウィンク']={{'ウィンク２'},{'eyeBlinkLeft'},{'eye_mabataki_L'}},
    ['ウィンク右']={{'ｳｨﾝｸ２右'},{'eyeBlinkRight'},{'eye_mabataki_R'}},
    ['笑い']={{'eyeSquintLeft','eyeSquintRight'},{'eye_warai'},{'eyeBlinkLeft','eyeBlinkRight'}},
    ['にやり']={{'mouthSmileLeft','mouthSmileRight'}},
    ['口角上げ']={{'mouthSmileLeft','mouthSmileRight'}},
    ['口角下げ']={{'mouthFrownLeft','mouthFrownRight'}},
    ['困る']={{'browInnerUp'}},
    ['怒り']={{'browDownLeft','browDownRight'}},
}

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

local function normalize(name) return name:lower():gsub('[%s_.-]','') end

local function resolve(s,api,now)
    s.next_scan=now+1
    if s.api and s.api~=api then
        M.restore(s)
        s.applied={}
    end
    s.api=api
    s.bindings={}
    if not api then s.status='ShapeKeySystem channels unavailable';return end
    local candidates={}
    for _,channel in ipairs(api.channels()) do
        local key=normalize(channel.name)
        if candidates[key]==nil then candidates[key]=channel.name else candidates[key]=false end
    end
    local missing={}
    for _,track in ipairs(s.tracks) do
        local alternatives={{track.name}}
        for _,group in ipairs(channel_aliases[track.name] or {}) do alternatives[#alternatives+1]=group end
        local found
        for _,group in ipairs(alternatives) do
            local names={}
            for _,alias in ipairs(group) do
                local name=candidates[normalize(alias)]
                if not name then break end
                names[#names+1]=name
            end
            if #names==#group then found=names;break end
        end
        if found then s.bindings[#s.bindings+1]={names=found,keys=track.keys,source=track.name}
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

function M.apply(s,time,now)
    local api=M.available()
    if api~=s.api or now>=s.next_scan then resolve(s,api,now) end
    if not api then return end
    local desired={}
    for _,track in ipairs(s.bindings) do
        local weight=math.max(0,math.min(1,M.sample(track.keys,time)))
        for _,name in ipairs(track.names) do desired[name]=math.max(desired[name] or 0,weight) end
    end
    local applied={}
    local rejected=0
    for name in pairs(s.applied or {}) do
        if not desired[name] then api.release(owner,name) end
    end
    for name,weight in pairs(desired) do
        local _,controller=api.get(name)
        -- Leave another extension's active lease alone.
        if not controller or not controller:match('^external:') or controller=='external:'..owner then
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
