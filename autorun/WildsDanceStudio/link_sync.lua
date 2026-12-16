-- Raw audio and the viewer's playback clock stay local. All times here are seconds.
local Formation=require('WildsDanceStudio.formation')
local M={}
local function valid_id(id)
    return type(id)=='string' and #id==66 and id:match('^2%-%x+$')~=nil
end

function M.track(entry,n)
    local row=entry.tracks and entry.tracks[n] or (n==1 and entry.import)
    if not entry.pose and row and valid_id(row.motionId) then return row.motionId end
end

-- Library.scan replaces the catalog on refresh. Index only installed motions,
-- so a missing partner track is also a constant-time lookup on subsequent frames.
local indexes=setmetatable({},{__mode='k'})
local function index_tracks(catalog)
    local by_id={}
    for _,entry in ipairs(catalog) do
        for n=1,entry.tracks and #entry.tracks or 1 do
            local id=M.track(entry,n)
            if id then
                local matches=by_id[id] or {}
                by_id[id]=matches
                matches[n]=matches[n] or entry
                matches.entry,matches.track=entry,n
            end
        end
    end
    indexes[catalog]=by_id
    return by_id
end

function M.find(catalog,id,preferred)
    local matches=(indexes[catalog] or index_tracks(catalog))[id]
    if not matches then return end
    if matches[preferred] then return matches[preferred],preferred end
    return matches.entry,matches.track
end

-- Use only locally issued pings. Choose the least delayed sample of a recent window.
function M.ping(peer,now)
    if peer.ping_at and now-peer.ping_at<2 then return end
    peer.ping_at=now
    return 'P6?'..string.pack('<d',now)
end

function M.pong(msg,now)
    if #msg==11 and msg:sub(1,3)=='P6?' then return 'P6!'..msg:sub(4)..string.pack('<d',now) end
end

function M.measure(peer,msg,now)
    if #msg~=19 or msg:sub(1,3)~='P6!' then return end
    local sent,there=string.unpack('<dd',msg,4)
    if sent~=peer.ping_at or not (math.abs(there)<1e10) or now<sent or now-sent>2 then return end
    peer.ping_at=nil
    local sample={delay=now-sent,offset=there-(sent+now)*.5}
    local window=peer.samples or {}
    window[#window+1]=sample
    if #window>8 then table.remove(window,1) end
    peer.samples=window
    local best=window[1]
    for _,v in ipairs(window) do if v.delay<best.delay then best=v end end
    peer.offset,peer.delay=best.offset,best.delay
    return true
end

-- One ordered stream per verified peer. A stop is a tombstone for the whole performance.
local layout='<I4I4BBdddddc66'
local size=3+string.packsize(layout)
function M.packet(session,seq,stamp,play)
    if not play then return 'P6X'..string.pack('<I4I4',session,seq) end
    assert(valid_id(play.id))
    -- Leave the original scene encoded as zero. Only a leader selects a set.
    local flags=(play.paused and 1 or 0)+(play.loop and 2 or 0)+4*((play.stage or 1)-1)
    local data=string.pack(layout,session,seq,play.track,flags,stamp,play.time,play.speed,
        play.first,play.last,play.id)
    -- A free follower reports back to the original leader only. An older
    -- receiver ignores this packet instead of advertising a second leader.
    if play.leader then return 'P8F'..data..string.pack('<I4',play.leader) end
    return 'P6D'..data
end

function M.receive(peer,msg,now,local_session)
    local kind=msg:sub(1,3)
    if not ((kind=='P6D' and #msg==size) or (kind=='P8F' and #msg==size+4)
        or (kind=='P6X' and #msg==11)) then return end
    local session,seq=string.unpack('<I4I4',msg,4)
    if session==0 or seq==0 or session<(peer.session or 0)
        or (session==peer.session and (seq<=peer.seq or not peer.play)) then return end
    local play
    if kind~='P6X' then
        local _,_,track,flags,stamp,time,speed,first,last,id=string.unpack(layout,msg,4)
        if peer.offset and (now+peer.offset-stamp>3 or stamp-now-peer.offset>5) then return end
        local stage=1+(flags>>2)
        if not (valid_id(id) and track>=1 and track<=6 and Formation.stages[stage] and math.abs(stamp)<1e10
            and speed>=.25 and speed<=2 and first>=0 and first<last and last<=86400
            and time>=first and time<=last) then return end
        local leader
        if kind=='P8F' then
            leader=string.unpack('<I4',msg,size+1)
            local source=local_session and local_session.source
            if stage~=1 or not source or source.follow or source.link_room or local_session.session~=leader
                or M.track(source.entry,source.track)~=id then return end
        end
        if session==peer.session and (peer.play.id~=id or peer.play.track~=track
            or peer.play.leader~=leader or peer.play.stage~=stage) then return end
        play={id=id,track=track,stage=stage,stamp=stamp,time=time,speed=speed,first=first,last=last,
            paused=flags&1~=0,loop=flags&2~=0,leader=leader}
    end
    if peer.received and now-peer.received>3 then peer.gap=(peer.gap or 0)+1 end
    peer.session,peer.seq,peer.play,peer.received=session,seq,play,now
    return true
end

function M.sample(peer,now)
    local p=peer.play
    if not p or not peer.offset or now-peer.received>3 then return end
    local elapsed=now+peer.offset-p.stamp
    if elapsed>4 or elapsed< -5 then return end
    if elapsed<0 then return p.time,true end
    if p.paused then return p.time,true end
    local t=p.time+elapsed*p.speed
    if t>=p.last then
        if not p.loop then return p.last,true end
        t=p.first+(t-p.first)%(p.last-p.first)
    end
    return t,false
end

function M.follow(peer,catalog,now)
    local time,paused=M.sample(peer,now)
    if not time then return nil,'Waiting for clock or leader' end
    local p=peer.play
    local entry,track=M.find(catalog,p.id,p.track)
    if not entry then return nil,'Missing motion' end
    return {peer=peer,session=peer.session,entry=entry,track=track,gap=peer.gap}
end

function M.target(follow,now)
    local peer=follow.peer
    if follow.invite and (peer.invite~=follow.invite or not follow.invite.ready) then return end
    if peer.session~=follow.session or peer.gap~=follow.gap then return end
    return M.sample(peer,now)
end

-- Local audio may lag or be absent. The leader's timestamp still drives the pose.
function M.drive(s,now,sample_clock)
    local f=s.follow
    local t,paused=M.target(f,f.now())
    if not t then return end
    local p=f.peer.play
    s.options.speed,s.options.loop=p.speed,p.loop
    local prediction=(f.sample_time or s.time)+(s.held and 0 or math.max(0,now-s.last_clock)*p.speed)
    if not f.started or s.paused~=paused or math.abs(prediction-t)>.06 or f.resync then
        s.seek=t
        f.resync=nil
    end
    s.paused=paused
    f.started,f.sample_time=true,t
    local audio_time=sample_clock(s,now)
    if s.audio and math.abs(audio_time-t)>.08 and (not f.retry or now>f.retry) then
        f.resync,f.retry=true,now+1
    end
    return t
end
return M
