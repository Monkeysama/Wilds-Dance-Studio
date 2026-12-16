-- Require explicit approval on both ends. No nickname lookup, lobby broadcasts
-- or global Steam callback pump.
local Roster=require('WildsDanceStudio.link_roster')
local Sync=require('WildsDanceStudio.link_sync')
local M={}

local function stage(p,phase,now,code)
    if p.phase==phase then return end
    if log and log.info then
        log.info(string.format('[VMD Link 8] %s %s -> %s %.2fs code=%d',
            p.wait and 'wait' or 'connect',p.phase or 'start',phase,now-p.since,code or 0))
    end
    p.phase=phase
end

function M.open(api,rows)
    if not rows or not rows.me then return nil,'lobby' end
    local id=api.self()
    if not id then return nil,'steam' end
    local s={api=api,me=rows.me,id=id,peers={},allowed={},seq=0,session=0,seen={},blocked={}}
    -- A peer can see our marker before its own marker reaches us.
    if api.advertise and api.listen then
        s.listening=api.listen() or false
        if log and log.info then
            log.info('[VMD Link 8] listener '..(s.listening and 'ready' or 'failed')..
                ' callbacks='..(api.steam_callbacks and 'steam' or 'socket'))
        end
    end
    return s
end

local function discovery(s,state)
    if state~=s.discovery and log and log.info then
        log.info('[VMD Link 8] discovery '..state)
    end
    s.discovery=state
end

-- Check opted-in lobby members even before the game streams their hunters.
function M.discover(s,rows,now)
    if not s.api.advertise or not Roster.same(s.me,rows.me) then return end
    if not s.refresh or now>=s.refresh then
        s.refresh=now+20
        s.public=s.api.advertise() or false
    end
    s.incoming={}
    for short,known in pairs(s.seen) do
        if not Roster.same_member(known.key,rows.members[short]) then s.seen[short]=nil end
    end
    local count=0
    for _ in pairs(s.peers) do count=count+1 end
    if count>=5 then return end
    local refreshed,started=false,nil
    local status=s.public and 'no-lobby-peer' or 'publish-failed'
    -- Rotate the one presence refresh per scan so large lobbies get a full pass.
    local first=s.cursor or 0
    for i=1,#rows.choices do
        local index=(first+i-1)%#rows.choices+1
        local key=rows.choices[index]
        if not s.blocked[key.hunter] then
            local item=s.seen[key.short]
            if not item then
                local profile,why=Roster.identify(s.api,rows.me,key)
                if profile then
                    item={id=profile.id,key=key,refresh=0,retry=0}
                    s.seen[key.short]=item
                else status=why or 'unavailable' end
            end
            -- Only the lower Steam ID dials. The listener needs no presence
            -- lookup and reserves a seat only on a request or an explicit click.
            if item and not s.peers[item.id] and item.id<s.id then
                if s.listening then s.incoming[item.id]=key end
                if s.public then status='waiting' end
            elseif item and not s.peers[item.id] and now>=item.retry then
                local request=not refreshed and now>=item.refresh
                if request then item.refresh=now+15;refreshed=true;s.cursor=index end
                if s.public then status='marker-missing' end
                if s.public and not started and s.api.available(item.id,request) then
                    local check,why=Roster.identify(s.api,rows.me,key)
                    if check and check.id==item.id then
                        item.retry=now+12
                        started,why=M.approve(s,rows,check)
                        status=started and 'marker-found' or why or 'dial'
                    else status=why or 'profile_failed' end
                end
            elseif item and s.peers[item.id] then status='active' end
        end
    end
    discovery(s,started and 'marker-found' or status)
    return started
end

-- A direct action names a specific player before the click. Never select
-- someone from a larger lobby just because they are currently nearest.
function M.duo(rows)
    if rows and rows.me and rows.count==2 and #rows.choices==1 then
        local member=rows.choices[1]
        return rows.peers[member.short] or member
    end
end

local function incoming(s,rows,id,h)
    local key=s.incoming and s.incoming[id]
    if key and not s.blocked[key.hunter] and Roster.same_member(key,rows.members[key.short]) then
        local profile=Roster.identify(s.api,rows.me,key)
        if profile and profile.id==id then
            local p=M.approve(s,rows,profile,h)
            if p then
                s.incoming[id]=nil
                discovery(s,'incoming')
                return true
            end
        end
    end
end

function M.approve(s,rows,profile,accepted)
    if not rows or not Roster.same(s.me,rows.me) then return nil,'lobby' end
    if not profile or not profile.key or math.type(profile.id)~='integer' then return nil,'unavailable' end
    local short,id=profile.key.short,profile.id
    local member=rows.members[short]
    if not Roster.same_member(member,profile.key) or id==s.id or id>>32~=0x01100001 or id&0xffffffff==0 then
        return nil,'unavailable'
    end
    local n=0
    for _,p in pairs(s.peers) do
        if p.key.short==short or p.id==id then return nil,'duplicate' end
        n=n+1
    end
    if n>=5 then return nil,'full' end
    local token=s.api.nonce()
    if not token then return nil,'steam' end
    local wait=id<s.id
    if accepted and not wait then return nil,'unavailable' end
    local p={key=rows.peers[short] or member,id=id,token=token,since=s.api.now(),wait=wait}
    if not rows.peers[short] then p.hidden_since=p.since end
    if accepted then
        p.handle=accepted
    elseif wait then
        if not s.listening then s.listening=s.api.listen() or false end
        if not s.listening then return nil,'listen' end
        s.allowed[id]=true
    else
        local err
        p.handle,err=s.api.dial(id)
        if not p.handle then return nil,err or 'dial' end
    end
    stage(p,p.handle and 'connecting' or 'waiting',p.since)
    s.peers[id]=p
    return p
end

function M.remove(s,p)
    if p.handle then s.api.close(p.handle) end
    p.play,p.auth,p.handle=nil,nil,nil
    s.peers[p.id],s.allowed[p.id]=nil,nil
end

function M.close(s)
    for _,p in pairs(s.peers) do M.remove(s,p) end
    s.api.stop()
end

local function pump(s,p,now,on_control)
    local api,h=s.api,p.handle
    if not h then return now-p.since<32,'timeout' end
    local state,id,reason=api.state(h)
    if state==1 or state==2 then
        stage(p,state==1 and 'connecting' or 'routing',now)
        return now-p.since<32,'timeout'
    end
    if state~=3 then return false,state==4 and 'remote' or state==5 and 'transport' or 'lost',reason end
    if id~=p.id then return false,'identity' end
    if not p.hello then
        stage(p,'verifying',now)
        if not api.send(h,'P6V'..p.token..string.pack('s1s1',s.me.short,p.key.short)) then return false,'send' end
        p.hello=now
    end
    for _=1,12 do
        local msg=api.receive(h)
        if not msg then break end
        if not p.auth then
            if not p.challenge then
                -- Confirm the selected hunter in both directions before playback.
                if msg:sub(1,3)~='P6V' or msg:sub(12)~=string.pack('s1s1',p.key.short,s.me.short) then return false,'identity' end
                if not api.send(h,'P6K'..msg:sub(4,11)) then return false,'send' end
                p.challenge=true
            elseif msg=='P6K'..p.token then p.auth=true;stage(p,'syncing',now)
            else return false,'identity' end
        else
            local pong=Sync.pong(msg,now)
            if pong then api.send(h,pong)
            elseif not Sync.measure(p,msg,now) and not Sync.receive(p,msg,now,s) then
                if on_control then on_control(p,msg,now) end
            end
        end
        p.last=now
    end
    if not p.auth then return now-p.hello<5,'timeout' end
    if p.offset then stage(p,'connected',now) end
    if not p.ping_at and (not p.next_ping or now>=p.next_ping) or p.ping_at and now-p.ping_at>=2 then
        if not api.send(h,Sync.ping(p,now)) then return false,'send' end
        p.next_ping=now+(p.offset and 1 or .15)
    end
    return now-p.last<=5,'timeout'
end

function M.poll(s,rows,on_control)
    if not rows or not Roster.same(s.me,rows.me) then M.close(s);return false end
    local now=s.api.now()
    local failure
    local function drop(p,why,code)
        failure={key=p.key,id=p.id,phase=p.phase,reason=why,code=code}
        local item=s.seen and s.seen[p.key.short]
        if item then item.retry=now+12;item.refresh=now+10 end
        stage(p,why,now,code)
        M.remove(s,p)
    end
    for _,p in pairs(s.peers) do
        local short=p.key.short
        local member,actor=rows.members[short],rows.peers[short]
        if not Roster.same_member(p.key,member) then
            drop(p,'unavailable')
        elseif not actor then
            p.hidden_since=p.hidden_since or now
            p.key=member
        elseif p.hidden_since or not Roster.same(p.key,actor) then
            -- Recheck the live Steam identity before binding a new local object.
            local check=Roster.identify(s.api,rows.me,actor)
            if check and check.id==p.id then
                p.key,p.hidden_since=actor,nil
                p.failed,p.retry_view,p.error=nil,nil,nil
            else drop(p,'identity') end
        else
            p.key=actor
        end
    end
    local allowed=s.allowed
    if s.incoming and next(s.incoming) then
        allowed={}
        for id in pairs(s.allowed) do allowed[id]=true end
        for id,key in pairs(s.incoming) do
            if not s.peers[id] and not s.blocked[key.hunter] and Roster.same_member(key,rows.members[key.short]) then
                allowed[id]=true
            end
        end
    end
    local requests,rejected=s.api.accept(allowed)
    if rejected and log and log.info then log.info('[VMD Link 8] incoming ignored: '..rejected) end
    for h,id in pairs(requests or {}) do
        local p=s.peers[id]
        if id>0 and log and log.info then log.info('[VMD Link 8] incoming accepted') end
        if id<0 then
            failure={phase='waiting',reason='accept',code=-id}
            if log and log.info then log.info('[VMD Link 8] accept failed code='..-id) end
        elseif p and p.wait and not p.handle then
            local check=Roster.identify(s.api,rows.me,rows.members[p.key.short])
            if check and check.id==id then
                p.handle,p.since=h,now
                s.allowed[id]=nil
            else
                s.api.close(h)
                drop(p,'identity')
            end
        elseif p or not incoming(s,rows,id,h) then s.api.close(h) end
    end
    for _,p in pairs(s.peers) do
        local ok,why,code=pump(s,p,now,on_control)
        if not ok then drop(p,why,code) end
    end
    return true,failure
end

function M.publish(s,source,play,target)
    local now=s.api.now()
    if source and play then
        if source~=s.source then s.session=s.session+1;s.seq=0 end
        if s.source==source and now<s.sent_at+.2 and s.paused==play.paused
            and s.speed==play.speed and s.loop==play.loop then
            -- Compare against the receiver's extrapolated clock, including at 2x.
            local expected=s.time+(s.paused and 0 or (now-s.sent_at)*s.speed)
            if math.abs(play.time-expected)<=.06 then return end
        end
        s.sent_at,s.time,s.paused,s.speed,s.loop=now,play.time,play.paused,play.speed,play.loop
    elseif not s.source then return
    else target=s.target end
    if source~=s.source then
        for _,peer in pairs(s.peers) do
            if peer.play and peer.play.leader then peer.play=nil end
        end
    end
    s.target=source and target or nil
    s.source=source
    s.seq=s.seq+1
    local packet=Sync.packet(s.session,s.seq,now,play)
    for _,peer in pairs(s.peers) do
        if peer.auth and (not target or target(peer)) then s.api.send(peer.handle,packet) end
    end
end
return M
