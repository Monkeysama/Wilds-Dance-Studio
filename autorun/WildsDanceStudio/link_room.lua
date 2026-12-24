-- Host owns the cast. Member IDs are supplied by the verified connection, never by a vote.
local Sync=require('WildsDanceStudio.link_sync')
local Formation=require('WildsDanceStudio.formation')
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}

local function changed(r)
    r.revision=r.revision+1
    r.at=nil
    for _,seat in ipairs(r.seats) do seat.ready=false end
end

function M.new(host,short,stage)
    return {seats={{key=host,short=short,track=1}},stage=stage or 1,layout=1,spacing=1,revision=1,phase='open'}
end

function M.seat(r,key)
    for i,s in ipairs(r.seats) do if s.key==key then return s,i end end
end

function M.join(r,key,short)
    if r.phase~='open' or not key or M.seat(r,key) or #r.seats>=Formation.limit then return false end
    local n=#r.seats+1
    local k=r.entry and Sync.track(r.entry,n) and n or 1
    r.seats[n]={key=key,short=short,track=k,id=r.entry and Sync.track(r.entry,k)}
    changed(r)
    return true
end

function M.leave(r,key)
    local s,i=M.seat(r,key)
    if not s then return end
    if i==1 then
        r.phase,r.seats,r.at='closed',{},nil
    elseif r.phase=='playing' then
        -- Preserve the original slot and reference frame for the rest of this song.
        s.key=nil
    else
        table.remove(r.seats,i)
        r.phase='open'
        changed(r)
    end
    return true
end

function M.configure(r,entry,layout,spacing,tracks,stage)
    if stage and not Formation.stages[stage] then return false end
    if r.phase~='open' or not Formation.layouts[layout] or not (spacing>=.5 and spacing<=3) then return false end
    local ids={}
    for i in ipairs(r.seats) do
        ids[i]=Sync.track(entry,tracks[i])
        if not ids[i] then return false end
    end
    r.entry,r.layout,r.spacing=entry,layout,spacing
    r.stage=stage or r.stage
    for i,s in ipairs(r.seats) do s.track,s.id=tracks[i],ids[i] end
    changed(r)
    return true
end

function M.ready(r,key,revision,id,value)
    local s=M.seat(r,key)
    if type(value)~='boolean' or not s or r.revision~=revision or not s.id or id~=s.id or r.phase=='playing' then return false end
    if r.phase=='countdown' and not value then
        r.phase='open'
        changed(r)
    else
        s.ready=value==true
    end
    return true
end

function M.start(r,now)
    if r.phase~='open' or #r.seats<2 or not r.entry then return false end
    for _,s in ipairs(r.seats) do if not s.ready or not s.id then return false end end
    r.at=now+3
    r.phase='countdown'
    return true
end

function M.tick(r,now)
    if r.phase=='countdown' and now>=r.at then
        for _,s in ipairs(r.seats) do if not s.ready then M.stop(r);return false end end
        r.phase='playing'
        return true
    end
end

function M.stop(r)
    if r.phase=='closed' then return end
    for i=#r.seats,2,-1 do if not r.seats[i].key then table.remove(r.seats,i) end end
    r.phase='open'
    changed(r)
end

-- Resolve once against the host, then transfer only the resulting display anchors.
function M.plan(r,viewer,opening)
    local cast={layout=r.layout,spacing=r.spacing,studio=r.stage and r.stage>1 and Formation.stages[r.stage] or nil}
    local actors={}
    for i=1,r.count or #r.seats do
        cast[i]={}
        actors[i]={rig={}}
    end
    local plan=Formation.plan(cast,actors,viewer,nil,opening)
    if cast.studio then
        local lift=plan.origin.y-viewer:call('get_Position').y
        for _,point in ipairs(plan.points) do point.lift=lift end
    end
    return plan
end

-- The leader's visible transform is the only spatial reference. No world
-- positions from the peer are ever applied to an actor or the game scene.
function M.place(rig,xf,point)
    local anchor=Q.vec(xf:call('get_Position'))
    local facing=Q.quat(xf:call('get_Rotation'))
    local floor={x=point.origin.x,y=point.origin.y-(point.lift or 0),z=point.origin.z}
    assert(rig.cog and facing and Q.distance(anchor,floor)<20,'Outside dance area')
    local delta=Q.rotate(Q.inverse(facing),Q.sub(point.origin,anchor))
    local scale=xf:call('get_Scale')
    assert(scale and scale.x>0 and scale.y>0 and scale.z>0,'Invalid scale')
    local turn=Q.mul(Q.inverse(facing),point.yaw)
    local hip=Q.rotate(turn,rig.hip)
    rig.cog.stage={x=delta.x/scale.x-hip.x,y=rig.cog.position.y+delta.y/scale.y,z=delta.z/scale.z-hip.z}
    return turn
end

-- Every recipient gets the same roster and its own assigned motion. Resolve
-- display names against the local lobby. Steam IDs and paths stay local.
local offer='<I4BBBBfBc66'
function M.offer(r,i)
    local s=r.seats[i]
    local buf={'P7O',string.pack(offer,r.revision,i,#r.seats,s.track,r.layout,r.spacing,r.stage,s.id)}
    for j,seat in ipairs(r.seats) do
        buf[#buf+1]=string.pack('BBs1',seat.track,(j==1 or seat.ready) and 1 or 0,seat.short or '')
    end
    return table.concat(buf)
end

function M.read_offer(data,catalog)
    if #data<3+string.packsize(offer) or data:sub(1,3)~='P7O' then return end
    local rev,seat,count,track,layout,spacing,stage,id,pos=string.unpack(offer,data,4)
    if rev<1 or count<2 or count>6 or seat<2 or seat>count or track<1 or track>6
        or not Formation.stages[stage] or not Formation.layouts[layout] or not (spacing>=.5 and spacing<=3) then return end
    local seats,seen={},{}
    for i=1,count do
        local k,ready,n=data:byte(pos,pos+2)
        if not n or n>32 or pos+2+n>#data or k<1 or k>6 or ready>1 then return end
        local short=data:sub(pos+3,pos+2+n)
        if n>0 and (short:find('[^%w_-]') or seen[short]) then return end
        seen[short]=true
        seats[i]={short=short,track=k,ready=ready==1}
        pos=pos+3+n
    end
    if pos~=#data+1 or seats[seat].track~=track then return end
    local entry,index=Sync.find(catalog,id,track)
    return {revision=rev,seat=seat,count=count,track=track,id=id,layout=layout,
        spacing=spacing,entry=entry,index=index,seats=seats,stage=stage}
end

function M.vote(invite,ready)
    if ready and not invite.entry then return end
    return 'P6R'..string.pack('<I4Bc66',invite.revision,ready and 1 or 0,invite.id)
end

function M.receive_vote(r,key,data)
    if #data~=74 or data:sub(1,3)~='P6R' then return false end
    local rev,ready,id=string.unpack('<I4Bc66',data,4)
    if ready>1 then return false end
    return M.ready(r,key,rev,id,ready==1)
end

function M.countdown(r)
    return 'P6G'..string.pack('<I4d',r.revision,r.at)
end

function M.join_time(invite,peer,data,now)
    if not invite.ready or not peer.offset or #data~=15 or data:sub(1,3)~='P6G' then return end
    local rev,at=string.unpack('<I4d',data,4)
    local local_at=at-peer.offset
    if rev==invite.revision and local_at>=now and local_at<=now+4 then return local_at end
end
return M
