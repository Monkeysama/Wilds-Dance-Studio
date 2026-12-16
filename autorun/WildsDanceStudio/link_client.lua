local Roster=require('WildsDanceStudio.link_roster')
local Sync=require('WildsDanceStudio.link_sync')
local Peers=require('WildsDanceStudio.link_peers')
local View=require('WildsDanceStudio.link_view')
local Room=require('WildsDanceStudio.link_room')
local Cache=require('WildsDanceStudio.motion_cache')
local Formation=require('WildsDanceStudio.formation')
local Q=require('WildsDanceStudio.body_foot_orientation')
local StageChains=require('WildsDanceStudio.stage_chains')
local L=require('WildsDanceStudio.player_text')
local W=require('WildsDanceStudio.player_widgets')
local prefs=require('WildsDanceStudio.playback_controls').global
local M={views={}}
local api=wds_link

function M.restore()
    for id,v in pairs(M.views) do
        if M.session then View.restore(v) else View.close(v);M.views[id]=nil end
    end
end

function M.stop(reason)
    for id,v in pairs(M.views) do
        if pcall(View.close,v) then M.views[id]=nil end
    end
    if M.session then Peers.close(M.session) end
    M.session,M.rows,M.next_scan,M.manual=nil,nil,nil,nil
    M.room,M.joined,M.failure=nil,nil,nil
    M.profile,M.choice,M.notice=nil,nil,reason
    M.preview,M.preview_at=nil,nil
end

function M.open(target)
    if not api.symmetric or not api.advertise then M.notice='update';return end
    local rows=Roster.scan()
    if target and not Roster.same(target,Peers.duo(rows)) then
        M.preview,M.preview_at,M.notice=nil,nil,'unavailable'
        return
    end
    local session,why=Peers.open(api,rows)
    M.session,M.rows,M.notice=session,rows,why
    if session and target then M.direct(target,rows) end
end

function M.preview_pair()
    local now=api.now()
    if not M.preview_until or now>M.preview_until then
        M.preview,M.preview_at,M.preview_until=nil,nil,nil
        return
    end
    if M.preview_at and now<M.preview_at then return end
    M.preview_at=now+.5
    M.preview=Peers.duo(Roster.scan())
end

local function dial_selected(target,rows)
    M.session.blocked[target.hunter]=nil
    local profile,why=Roster.identify(api,rows.me,rows.members[target.short])
    if not profile then M.notice=why;return end
    local p,reason=Peers.approve(M.session,rows,profile,false)
    M.notice,M.failure=reason,nil
    if p then M.profile,M.choice=nil,nil end
end

function M.direct(target,rows)
    rows=rows or Roster.scan()
    if not M.session or not Roster.same(target,Peers.duo(rows)) then M.notice='unavailable';return end
    dial_selected(target,rows)
end

function M.connect(host,choice)
    M.failure=nil
    if not M.session or not (choice or M.profile) then M.notice='unavailable';return end
    local rows=Roster.scan()
    if choice then
        if not rows or not Roster.same_member(choice,rows.members[choice.short]) then M.notice='unavailable';return end
        return dial_selected(choice,rows)
    end
    local current=rows and rows.members[M.profile.key.short]
    if not Roster.same_member(current,M.profile.key) then M.profile,M.notice=nil,'unavailable';return end
    local check,why=Roster.identify(api,rows.me,current)
    if not check or check.id~=M.profile.id then M.profile,M.notice=nil,why or 'profile_failed';return end
    local p,reason=Peers.approve(M.session,rows,M.profile,host)
    M.notice=reason
    if p then M.profile,M.choice=nil,nil end
end

function M.follow(p,catalog)
    if not M.session or not p.auth or M.session.peers[p.id]~=p then return end
    local f=Sync.follow(p,catalog,api.now())
    if f then f.now=api.now end
    return f
end

local function send(p,msg)
    if p and p.auth and msg then return api.send(p.handle,msg) end
end

local function announce()
    local r=M.room
    for i=2,#r.seats do
        local p=M.session.peers[r.seats[i].key]
        send(p,Room.offer(r,i))
    end
end

local function in_range(p)
    return p and not p.hidden_since and not p.key.distant
end

local function include_partners(r,s)
    if r.phase~='open' then return end
    for id,p in pairs(s.peers) do
        if p.auth and p.offset and in_range(p) and not (r.left and r.left[id]) then
            Room.join(r,id,p.key.short)
        end
    end
end

function M.create(entry,cast)
    local s=M.session
    local r=Room.new(s.id,s.me.short,Formation.stage_index(cast.studio))
    if not Room.configure(r,entry,cast.layout,math.min(3,math.max(.5,cast.spacing)),{1}) then return end
    M.room,M.notice=r,nil
    include_partners(r,s)
    announce()
end

function M.disband()
    if M.room and M.session then
        for _,seat in ipairs(M.room.seats) do send(M.session.peers[seat.key],'P6C') end
    end
    M.room=nil
end

local function vote(p,ready)
    local invite=p.invite
    if not invite or not send(p,Room.vote(invite,ready)) then return end
    invite.ready=ready
    M.joined=ready and p or nil
    if not ready then invite.at,invite.cached_tracks=nil,nil end
end

local function control(peer,msg,now,catalog)
    local r=M.room
    if r then
        if not Room.seat(r,peer.id) then return end
        local rev=r.revision
        local voted
        if msg=='P6L' then
            r.left=r.left or {}
            r.left[peer.id]=true
            Room.leave(r,peer.id)
        else voted=Room.receive_vote(r,peer.id,msg) end
        if (rev~=r.revision or voted) and r.phase~='playing' then M.notice=nil;announce() end
        if msg=='P6L' then send(peer,'P6C') end
        return
    end
    local invite=Room.read_offer(msg,catalog)
    if invite or msg=='P6C' then
        if invite then
            if invite.seats[1].short~=peer.key.short or invite.seats[invite.seat].short~=M.session.me.short then return end
            local old=peer.invite
            if old and old.revision==invite.revision then
                -- Another member voted. Keep this client's own explicit consent.
                old.seats=invite.seats
                return
            end
        end
        if M.joined==peer then M.joined=nil end
        peer.invite=invite
    elseif peer.invite then
        local at=Room.join_time(peer.invite,peer,msg,now)
        if at then
            peer.invite.at=at
            peer.invite.before=peer.session or 0
        end
    end
end

-- Do not replace a local performance to satisfy a network request.
function M.next_action(idle)
    if not M.session then return end
    local now=api.now()
    local r=M.room
    if idle and r and r.phase~='playing' then Cache.prefetch_room(r) end
    if r and Room.tick(r,now) then
        if not idle then M.disband();return end
        return 'host',r
    end
    local p=M.joined
    if not p then return end
    local invite=p.invite
    if not invite or not p.auth then M.joined=nil;return end
    if idle and invite.ready and not invite.started then Cache.prefetch_room(invite) end
    if not invite.at or now<invite.at or invite.started then return end
    if not idle or not in_range(p) or now-invite.at>15 then vote(p,false);return end
    if not p.play or p.session<=invite.before or not Sync.sample(p,now) then return end
    invite.started=true
    return 'follow',{peer=p,session=p.session,gap=p.gap,entry=invite.entry,track=invite.index,
        invite=invite,now=api.now}
end

function M.ended(s)
    -- Leaving a free follow keeps the leader's spectator view alive at ground level.
    if s.link_stage and not s.link_seat then
        for _,v in pairs(M.views) do
            if v.free_point then v.free_point,v.framing,v.floor_point=nil,nil,nil end
        end
    end
    if s.link_room then M.disband() end
    if s.follow and s.follow.invite then
        local p=s.follow.peer
        if p.invite==s.follow.invite then
            send(p,'P6L')
            p.invite=nil
            M.joined=nil
        end
    end
end

local function update_plan(r,layout,spacing,slot,track,stage)
    local ids={}
    for i,seat in ipairs(r.seats) do ids[i]=i==slot and track or seat.track end
    if Room.configure(r,r.entry,layout,spacing,ids,stage) then
        M.notice=nil
        announce()
    end
end

function M.stage_plan(s,xf)
    local r=s.link_room
    local inv=s.follow and s.follow.invite
    if not r and not inv then return end
    local leader=r and xf or assert(Roster.resolve(s.follow.peer.key),'Leader left')
    return Room.plan(r or inv,leader),r and 1 or inv.seat
end

function M.position(s,xf)
    local r=s.link_room
    local inv=s.follow and s.follow.invite
    local plan=s.formation or M.stage_plan(s,xf)
    s.link_seat=r and 1 or inv.seat
    local point=plan.points[s.link_seat]
    s.link_turn=Room.place(s.rig,xf,point)
    if plan.studio then
        for i,seat in ipairs((r or inv).seats) do
            local key=M.rows and M.rows.peers[seat.short]
            local actor=key and Roster.resolve(key)
            if actor then plan.points[i].stage_chains=StageChains.capture(actor,plan) end
        end
    end
    if s.plant then s.plant.ground.base_y=point.origin.y end
    if r then r.points=plan.points else inv.points=plan.points end
    return plan
end

local function seat_point(id,v)
    local r=M.room or M.joined and M.joined.invite
    if not r or not r.points then return v.free_point end
    for i,seat in ipairs(r.seats) do
        if seat.key==id or seat.short==v.key.short then return r.points[i] end
    end
end

-- The authored solo camera can put a new follower behind the lens. Reuse
-- the group camera with measured local anchors; never accept peer coordinates.
function M.frame_followers(s,actor)
    local plan=s.camera
    local previous=plan.followers
    plan.followers=nil
    local f=s.follow
    if not M.session or M.session.source~=s or f and f.invite or s.link_room or s.dancer then return end
    local base=Q.vec(actor:call('get_Position'))
    local origin=plan.dance_origin or base
    local inverse=Q.inverse(plan.yaw)
    local group
    for _,v in pairs(M.views) do
        local peer=v.follow.peer
        local partner=f and f.peer==peer and f.session==peer.session and peer.play and not peer.play.leader
            or not f and peer.play and peer.play.leader==M.session.session
        local xf=partner and Roster.resolve(v.key)
        local p=xf and Q.vec(xf:call('get_Position'))
        if p and Q.distance(p,base)<20 then
            if not group then
                local center=s.formation and s.formation.points[1]
                    or {x=0,z=0,r=.9,h=2.05,scale=1,turn={w=1,x=0,y=0,z=0},origin=origin}
                group={origin=origin,yaw=plan.yaw,layout='Row',points={center},studio=s.formation and s.formation.studio}
            end
            local point=v.framing or {r=.9,h=2.05,scale=1}
            v.framing=point
            local d=Q.rotate(inverse,Q.sub(p,base))
            local rotation=xf:call('get_Rotation')
            point.yaw=Q.quat({x=0,y=rotation.y,z=0,w=rotation.w}) or plan.yaw
            point.turn=Q.mul(inverse,point.yaw)
            point.x,point.z,point.offset=d.x,d.z,v.offset
            point.origin=p
            if s.link_stage then
                if not v.free_point then point.stage_chains=StageChains.capture(xf,s.formation) end
                point.lift=origin.y-p.y
                point.origin.y=origin.y
                v.free_point=point
            end
            group.points[#group.points+1]=point
        else v.free_point=nil end
    end
    if group and previous and #group.points==#previous.points then group.heading=previous.heading end
    plan.followers=group
end

local function failed_view(p,now,why)
    if not p.error and log and log.info then
        log.info('[VMD Link] remote display '..why..', retrying')
    end
    p.failed,p.retry_view,p.error=p.session,now+.75,'rig'
end

function M.poll(catalog)
    local s=M.session
    if not s then return end
    local now=api.now()
    if not M.next_scan or M.next_scan<=now then
        M.rows=Roster.scan()
        M.next_scan=now+.5
        if M.rows and Peers.discover(s,M.rows,now) then M.failure,M.notice=nil,nil end
    end
    local ok,failure=Peers.poll(s,M.rows,function(p,msg,at)control(p,msg,at,catalog)end)
    if not ok then M.stop('lobby');return end
    if failure then
        M.failure,M.notice=failure,nil
    end
    if M.profile and not Roster.same_member(M.profile.key,M.rows.members[M.profile.key.short]) then
        M.profile,M.notice=nil,'unavailable'
    end
    local r=M.room
    if r then
        local rev=r.revision
        for i=#r.seats,2,-1 do
            local id=r.seats[i].key
            local peer=s.peers[id]
            if id and not peer then Room.leave(r,id)
            elseif peer and r.phase~='playing' and not in_range(peer) then
                send(peer,'P6C')
                Room.leave(r,id)
            end
        end
        include_partners(r,s)
        if r.revision~=rev and r.phase~='playing' then announce() end
    end
    for id,v in pairs(M.views) do
        local peer=s.peers[id]
        if not peer or peer.hidden_since or not Roster.same(v.key,peer.key) or not Sync.target(v.follow,now) then
            View.close(v)
            M.views[id]=nil
        else
            View.expression(v,now)
        end
    end
    for id,p in pairs(s.peers) do
        if p.auth and p.play and not p.hidden_since and not M.views[id] then
            local f=M.follow(p,catalog)
            if f and (p.failed~=p.session or now>=(p.retry_view or 0)) then
                local ok,v=pcall(View.open,p.key,f)
                if ok then M.views[id]=v
                else failed_view(p,now,'bind failed') end
            end
        end
        local view=M.views[id]
        if view then
            view.key=p.key
            View.refresh_lod(view,seat_point(id,view))
        end
    end
end

function M.prepare_floor()
    local now=api.now()
    for id,v in pairs(M.views) do
        local point=seat_point(id,v)
        if point and point.lift and v.floor_point~=point and now>=(v.retry_floor or 0) then
            point.plant=nil
            pcall(View.prepare_floor,v,point)
            -- The first frame after a remote actor loads may have no terrain hit.
            if not v.work and v.floor_point~=point then v.retry_floor=now+.5 else v.retry_floor=nil end
        end
    end
end

function M.render()
    if not M.session then return end
    for id,v in pairs(M.views) do
        local point=seat_point(id,v)
        local p=M.session.peers[id]
        local now=api.now()
        -- A leader can stop after the network poll and before this render.
        -- Releasing the matching follower here is a normal end, not a rig error.
        local active=p and Sync.target(v.follow,now)
        local ok,frame
        if active then ok,frame=pcall(View.draw,v,now,point) end
        if not frame or not ok then
            View.close(v)
            M.views[id]=nil
            if active then failed_view(p,now,ok and 'unavailable' or 'draw failed') end
        elseif p then
            p.error,p.failed,p.retry_view=nil,nil,nil
        end
    end
end

function M.publish(current)
    if not M.session then return end
    local s=current
    if s and (not s.follow or s.follow.invite or s.follow.peer.auth and s.follow.peer.play
        and not s.follow.peer.play.leader and s.follow.peer.session==s.follow.session)
        and (not s.formation or s.link_stage) and not s.dancer and not s.recovery
        and not s.end_rendered and not s.walk and s.started and not s.entry.pose then
        local id=Sync.track(s.entry,s.track)
        if id then
            local function target(p)
                if s.link_room then return Room.seat(s.link_room,p.id) end
                if s.follow then
                    if not s.follow.invite then return p==s.follow.peer end
                    for _,seat in ipairs(s.follow.invite.seats) do
                        if seat.short==p.key.short then return true end
                    end
                    return false
                end
                return true
            end
            Peers.publish(M.session,s,{id=id,track=s.track,time=s.time,speed=s.speed,
                first=s.first,last=s.last,paused=s.held,loop=s.options.loop,
                stage=not s.follow and not s.link_room and s.formation and Formation.stage_index(s.formation.studio),
                leader=s.follow and not s.follow.invite and s.follow.session or nil},target)
            return
        end
    end
    Peers.publish(M.session,nil,nil)
end

function M.run(fn,...)
    local started=os.clock()
    local ok=pcall(fn,...)
    local elapsed=os.clock()-started
    if elapsed>.035 and log and log.info then
        local phase=fn==M.open and 'open' or fn==M.direct and 'pair' or fn==M.connect and 'connect'
            or fn==M.poll and 'poll' or fn==M.render and 'render' or fn==M.publish and 'publish' or 'restore'
        log.info(string.format('[VMD Link 7] slow %s %.1f ms',phase,elapsed*1000))
    end
    if not ok then M.stop('failed') end
end

local function tr(zh,en)return prefs.language=='en' and en or zh end
local phases={
    waiting={'等待请求','Listening'},connecting={'连接中','Connecting'},routing={'选择网络线路','Finding route'},
    verifying={'核对猎人','Verifying'},syncing={'正在对时','Syncing'},connected={'已连接','Connected'}}
local errors={
    timeout={'超时','Timed out'},remote={'对方已断开','Peer closed'},transport={'Steam 连接失败','Steam connection failed'},
    lost={'连接已失效','Connection lost'},identity={'双方身份不符，请重新识别','Identity mismatch'},
    send={'发送失败','Send failed'},accept={'接收连接失败','Accept failed'},
    ready={'需要至少两人，等待所有成员准备','Wait for at least two ready dancers'},
    lobby={'请先进入无任务的多人大厅','Join a lobby outside a quest first'},
    steam={'Steam 通信组件不可用','Steam transport unavailable'},
    update={'请更新联机 DLL 并重启游戏','Update WDSLink.dll and restart'},
    profile_failed={'无法核对 Steam 身份，请检查插件版本','Steam identity mismatch. Check the plugin version.'},
    select={'请先选择要识别的同伴','Select a partner first'},
    unavailable={'同伴已离厅或当前不可配对','Partner left or is unavailable'},
    duplicate={'该猎人已在列表中','Already paired'},full={'已达六人上限','Room full'},
    listen={'无法等待连接','Listen failed'},dial={'无法建立连接','Could not connect'},
    failed={'联机已中止，请检查游戏状态','Link stopped. Check game state.'}}

local function start_room(r,s)
    M.notice=nil
    Room.ready(r,s.id,r.revision,r.seats[1].id,true)
    if Room.start(r,api.now()) then
        for _,seat in ipairs(r.seats) do send(s.peers[seat.key],Room.countdown(r)) end
    else M.notice='ready' end
end

-- Web controls refer to the visible lobby code. Keep Steam handles and peer objects in Lua.
function M.web(v,lang)
    local s,r=M.session,M.room
    local locale=lang=='en' and 2 or 1
    local out={active=not not s,notice=errors[M.notice] and errors[M.notice][locale]}
    if not s then return out end
    local function name(short)
        local k=s.me and short==s.me.short and s.me or M.rows.members[short]
        return k and k.name~='' and k.name or short
    end
    local function room(data)
        local t={title=data.entry and data.entry.name,seats={},stage=data.stage,layout=data.layout,
            spacing=data.spacing,phase=data.phase,ready=data.ready,started=data.started,
            tracks=data.entry and data.entry.tracks and #data.entry.tracks or 1}
        for i,seat in ipairs(data.seats) do
            t.seats[i]={name=name(seat.short),track=seat.track,ready=i==1 or seat.ready}
        end
        if data.at then t.seconds=math.max(0,data.at-api.now()) end
        return t
    end
    if M.failure and errors[M.failure.reason] then out.notice=errors[M.failure.reason][locale] end
    out.choices,out.peers={},{}
    for i,k in ipairs(M.rows.choices) do out.choices[i]={name=name(k.short),code=k.short} end
    if r then out.room=room(r) end
    for _,p in pairs(s.peers) do
        local f=M.follow(p,v.catalog)
        local item={name=name(p.key.short),code=p.key.short,phase=phases[p.phase or 'connecting'][locale],
            song=f and f.entry.name,follow=f and not p.play.leader and not p.hidden_since and not p.invite and not M.joined and not r}
        if p.invite and not r and (not M.joined or M.joined==p) then
            local inv=p.invite
            if not inv.entry then inv.entry,inv.index=Sync.find(v.catalog,inv.id,inv.track) end
            item.invite=room(inv)
            item.invite.canReady=inv.entry~=nil and p.offset~=nil and (in_range(p) or inv.ready)
        end
        out.peers[#out.peers+1]=item
    end
    local entry=v.entries[v.index]
    out.canCreate=not r and not M.joined and entry~=nil and Sync.track(entry,1)~=nil
    return out
end

function M.web_action(v,key,x)
    local s,r=M.session,M.room
    if not s then
        if key=='open' then M.run(M.open) end
        return
    end
    if key=='close' then M.stop();return end
    if key=='connect' then
        for _,k in ipairs(M.rows.choices) do if k.short==x then M.run(M.connect,false,k);return end end
    end
    if r then
        if key=='disband' then M.disband()
        elseif r.phase=='open' and not v.current then
            if key=='start' then start_room(r,s)
            elseif key=='plan' then update_plan(r,x.layout or r.layout,x.spacing or r.spacing,x.seat,x.track,x.stage) end
        end
    elseif key=='create' and not v.current and not v.importing and not M.joined then
        local entry=v.entries[v.index]
        if entry and Sync.track(entry,1) then M.create(entry,v.cast) end
    end
    for _,p in pairs(s.peers) do
        if p.key.short==x then
            if key=='remove' then s.blocked[p.key.hunter]=true;Peers.remove(s,p)
            elseif not r and not v.current and not v.importing then
                local inv=p.invite
                if key=='follow' and not inv and not M.joined and not p.hidden_since then return M.follow(p,v.catalog) end
                if inv and not inv.started and (not M.joined or M.joined==p) then
                    if key=='ready' and inv.entry and p.offset and (in_range(p) or inv.ready) then vote(p,not inv.ready)
                    elseif key=='leave' then send(p,'P6L');p.invite=nil;M.joined=nil end
                end
            end
            return
        end
    end
end

function M.draw(v,y)
    local w,s=W.width,M.session
    local function band(h,divider)
        W.box(0,y,w,h,W.slate)
        if divider then W.box(20,y,w-40,1,W.field) end
    end
    local function line(label,color)
        band(32)
        W.text(20,y+7,label,color or W.muted,15,w-40)
        y=y+32
    end
    local function button(id,x,width,zh,en)
        return W.button(id,x,y,width,33,nil,tr(zh,en))
    end
    local function name(short)
        local key=s.me and short==s.me.short and s.me or (M.rows.members or {})[short]
        return key and key.name and key.name~='' and key.name or short or '—'
    end
    band(60)
    W.text(20,y+20,tr('同厅舞蹈','Lobby dances'),W.paper,19,w-172)
    W.box(20,y+56,w-40,1,W.field)
    y=y+12
    if s then
        if button('Close link',w-140,120,'关闭配对','Disconnect') then M.stop();return y+48 end
    else
        local now=api.now()
        if not M.preview_until or now>M.preview_until then M.preview,M.preview_at=nil,nil end
        M.preview_until=now+.5
        if button('Enable link',w-140,120,M.preview and '直接配对' or '开启配对','Pair') then
            M.run(M.open,M.preview)
        end
    end
    y=y+48
    if M.notice and errors[M.notice] then line(tr(table.unpack(errors[M.notice])),W.peach) end
    if not s then
        if M.preview then
            local k=M.preview
            line(tr('直接向这位同伴发起配对  ','Send pairing request to  ')..(k.name or '')..'  ·  '..k.short,W.peach)
        else line(tr('与同厅开启配对的猎人自动连接，角色加载后同步舞步。','Pair across the lobby. Dances sync when hunters load.')) end
        line(tr('开启后向 Steam 标记配对，自动分享猎人独舞。','Advertise via Steam and share solo dances.'))
        band(10)
        return y+10
    end
    local count=0
    for _,p in pairs(s.peers) do if p.auth and p.offset then count=count+1 end end
    line(tr('同厅候选  ','Eligible  ')..#M.rows.choices..tr('     已连接  ','     Connected  ')..count..
        tr(' / 5     独舞自动共享',' / 5     Auto-share solo'),W.peach)
    if s.listening==false then line(tr('未能监听请求，请双方手动互连。','Listener unavailable. Pair manually.'),W.peach) end
    if M.failure then
        local f=M.failure
        local code=f.code and f.code~=0 and ('  ·  '..f.code) or ''
        line(tr(table.unpack(phases[f.phase]))..'  ·  '..tr(table.unpack(errors[f.reason]))..code,W.peach)
    end
    local r=M.room
    local entry=v.entries[v.index]
    local function seat_list(room,host)
        local tracks={}
        if host then
            for k=1,room.entry.tracks and #room.entry.tracks or 1 do tracks[k]=tr('动作轨 ','Track ')..k end
        end
        for i,seat in ipairs(room.seats or {}) do
            local short=seat.short or (s.peers[seat.key] and s.peers[seat.key].key.short)
            local mine=i==(host and 1 or room.seat)
            local label=i..'   '..name(short)..(mine and tr('  (我)','  (me)') or '')
            local ready=i==1 or seat.ready
            band(41,true)
            W.text(20,y+10,label,W.paper,15,w-239)
            local state=i==1 and tr('房主','Host') or ready and tr('已准备','Ready') or tr('待准备','Waiting')
            W.text(w-215,y+10,state,ready and W.peach or W.muted,15,78)
            if host and room.phase=='open' and not v.current and #tracks>1 then
                imgui.push_id('seat'..i)
                local edit,k=W.combo('Room track',w-136,y+4,116,seat.track,tracks)
                imgui.pop_id()
                if edit then update_plan(room,room.layout,room.spacing,i,k) end
            else
                W.text(w-126,y+10,tr('动作轨 ','Track ')..seat.track,W.paper,15,106)
            end
            y=y+41
        end
    end
    if r then
        line(r.entry.name..'    ·    '..#r.seats..' / 6',W.paper)
        if r.phase=='open' and not v.current then
            band(86)
            local layouts,stages={},{}
            for n,label in ipairs(Formation.layouts) do layouts[n]=L(label) end
            for n,label in ipairs(Formation.stages) do stages[n]=L(label) end
            W.text(20,y+9,L('Stage'),W.muted,15,65)
            local edit,k=W.combo('Room stage',88,y+2,w-108,r.stage or 1,stages)
            if edit then update_plan(r,r.layout,r.spacing,nil,nil,k) end
            y=y+42
            local c,layout=W.combo('Room layout',20,y,124,r.layout,layouts)
            local spacing,drag=W.slider('Room spacing',155,y,w-175,r.preview or r.spacing,.5,3,'%.2fx')
            r.preview=drag and spacing or nil
            if c or not drag and spacing~=r.spacing then update_plan(r,c and layout or r.layout,spacing) end
            y=y+44
        else line(L(Formation.stages[r.stage or 1])..'   ·   '..L(Formation.layouts[r.layout])) end
        seat_list(r,true)
        band(50)
        y=y+6
        if r.phase=='open' and not v.current then
            if button('Room start',20,136,'倒计时开播','Start in 3 s') then
                start_room(r,s)
            end
        elseif r.phase=='countdown' then
            W.text(20,y+8,string.format('%.1f s',math.max(0,r.at-api.now())),W.peach)
        end
        if button('Disband room',w-140,120,'解散房间','Disband') then M.disband();return y+44 end
        y=y+44
    end
    local offered=false
    for _,p in pairs(s.peers) do
        if not (r and Room.seat(r,p.id)) then
            band(44,true)
            local f=M.follow(p,v.catalog)
            local label=not p.auth and tr(table.unpack(phases[p.phase or 'connecting'])) or not p.offset and tr('正在同步','Syncing')
                or p.hidden_since and tr('已连接 · 等待角色加载','Connected · Waiting for model')
                or p.key.distant and r and tr('已连接 · 靠近后加入合舞','Connected · Move closer to join')
                or not p.play and tr('已连接','Connected') or p.error and tr('骨骼不可用','Rig unavailable')
                or f and p.play.leader and tr('正在跟你跳','Following you')
                or f and f.entry.name or tr('缺少动作或等待同步','Missing motion or waiting')
            if p.phase and not p.offset then label=label..' '..math.floor(api.now()-p.since)..' s' end
            local follow=f and not p.play.leader and not p.hidden_since and not v.current and not v.importing and not r and not M.joined and not p.invite
            W.text(20,y+10,name(p.key.short)..'    '..label,W.paper,16,w-(follow and 216 or 124))
            imgui.push_id(p.key.short)
            if follow and button('Follow',w-188,92,'一键跟跳','Follow') then v.action,v.value='follow',f end
            if button('Unpair',w-88,68,'移除','Remove') then
                s.blocked[p.key.hunter]=true
                Peers.remove(s,p)
                imgui.pop_id()
                return y+44
            end
            y=y+44
            if p.invite and not r and (not v.current or v.current.follow and v.current.follow.invite==p.invite)
                    and (not M.joined or M.joined==p) then
                offered=true
                local inv=p.invite
                if not inv.entry then inv.entry,inv.index=Sync.find(v.catalog,inv.id,inv.track) end
                line(inv.entry and inv.entry.name or tr('缺少房间动作','Missing motion'),W.paper)
                line(L(Formation.stages[inv.stage or 1])..'   ·   '..L(Formation.layouts[inv.layout])..
                    string.format('   ·   %.2fx',inv.spacing or 1))
                seat_list(inv,false)
                band(48)
                y=y+6
                if inv.entry and p.offset and (in_range(p) or inv.ready) and not inv.started and button('Ready',20,120,
                        inv.ready and '取消准备' or '入房准备',inv.ready and 'Cancel' or 'Ready') then vote(p,not inv.ready) end
                if inv.at and not inv.started then W.text(152,y+7,string.format('%.1f s',math.max(0,inv.at-api.now())),W.peach) end
                if not inv.started and button('Leave room',w-140,120,'退出房间','Leave room') then
                    send(p,'P6L');p.invite=nil;M.joined=nil
                end
                y=y+42
            end
            imgui.pop_id()
        end
    end
    if not r and not offered and not v.current then
        local duo=not next(s.peers) and Peers.duo(M.rows)
        if duo then
            line(tr('向同伴发起配对  ','Pair with  ')..(duo.name or '')..'  ·  '..duo.short,W.paper)
        elseif not next(s.peers) then
            local status=s.discovery
            if s.public==false then line(tr('Steam 配对标记发布失败，可手动互连。','Steam marker unavailable. Pair manually.'),W.peach)
            elseif status=='marker-missing' then line(tr('未读到同伴配对标记，可手动互连。','No peer marker yet. Manual pairing available.'))
            elseif status and errors[status] then line(tr(table.unpack(errors[status])),W.peach)
            else line(tr('等待同伴开启配对…','Waiting for a partner…')) end
        end
        band(53,true)
        y=y+9
        if not M.joined and entry and Sync.track(entry,1)
            and button('Create room',20,158,'为所选曲目建房','Create room') then M.create(entry,v.cast) end
        if duo then
            if button('Direct peer',w-148,128,'直接配对','Pair now') then M.run(M.direct,duo) end
        elseif button('Manual pairing',w-148,128,M.manual and '收起' or '手动互连',M.manual and 'Hide' or 'Manual') then
            M.manual=not M.manual
        end
        y=y+44
        if M.manual and not duo then
            local choices,names=M.rows.choices,{tr('选择同厅同伴','Select lobby hunter')}
            local index=1
            for _,key in ipairs(choices) do
                names[#names+1]=name(key.short)..'  ·  '..key.short
                if Roster.same_member(M.choice,key) then index=#names end
            end
            band(44)
            local c,k=W.combo('Lobby partner',20,y,w-170,index,names)
            M.choice=choices[(c and k or index)-1]
            if button('Connect peer',w-138,118,'双方互连','Connect') then
                if M.choice then
                    M.run(M.connect,false,M.choice)
                else M.notice='select' end
            end
            y=y+44
        end
    end
    local footer=v.current and 44 or 6
    band(footer)
    if v.current and v.current.follow then
        if button('Leave dance',20,126,'退出跟跳','Leave dance') then v.action='Stop' end
    elseif v.current and button('Stop',20,110,'停止播放','Stop') then v.action='Stop' end
    return y+footer
end

return M
