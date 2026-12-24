-- Only plain view data crosses the REFF bridge. Playback stays on the game thread.
local SDK=require('reff.sdk')
local Adjust=require('WildsDanceStudio.camera_adjust')
local C=require('WildsDanceStudio.playback_controls')
local Library=require('WildsDanceStudio.implementer_library')
local Formation=require('WildsDanceStudio.formation')
local Dancers=require('WildsDanceStudio.dancers')
local Virtual=require('WildsDanceStudio.virtual_dancer')
local Panel=require('WildsDanceStudio.player_panel')
local L=require('WildsDanceStudio.player_text')
local M={}
local id='monkeysama.wds'
local last_list,revision=nil,math.floor(os.clock()*1000)
local last_rows,nearby,serial=nil,{},-revision

local function language(p)
    if C.global.reff_language~='auto' then return C.global.reff_language end
    return p.lang=='en' and 'en' or 'zh'
end

local function track(entry)
    if not entry then return end
    local row=entry.import or {}
    return {id=Library.key(entry),name=entry.name,source=entry.source,pose=entry.pose,credits=entry.credits,
        music=entry.music or nil,camera=row.cameraFile or (entry.camera and 'camera.json'),
        expression=not not entry.expression,background=not not entry.background,
        motion=row.motion or entry.path,reference=row.reference,tracks=entry.tracks and #entry.tracks,
        favorite=not not Library.index('Favorites',entry),listed=not not Library.index('Playlist',entry)}
end

local function dancer_name(row,lang)
    if row.virtual then return Virtual.display_name(row.asset,lang)..L(' (virtual)',lang) end
    local asset=row.enemy_id and Virtual.catalog[row.enemy_id+1]
    return asset and Virtual.display_name(asset,lang) or row.name
end

-- The nearby list is sorted by distance and can change between a poll and
-- a click. Keep an opaque selection ID for each still-present actor.
local function sync_nearby()
    if last_rows==Dancers.rows then return end
    local next_rows={}
    for _,r in ipairs(Dancers.rows or {}) do
        local prior=nearby[r.id]
        local old=prior and prior.row
        local index
        if old and old.context==r.context and old.unique==r.unique and old.code==r.code and old.kind==r.kind then
            index=prior.index
        else
            serial=serial-1
            index=serial
        end
        next_rows[r.id]={index=index,row=r}
    end
    last_rows,nearby=Dancers.rows,next_rows
end

local function dancers(v,p,out)
    local rows={}
    if not p.virtual then
        Dancers.request(false)
        sync_nearby()
    end
    for i,r in ipairs(p.virtual and Virtual.catalog or Dancers.rows or {}) do
        local reason=Dancers.reason(r,C.global.standins)
        local name=p.virtual and Virtual.display_name(r,out.lang) or dancer_name(r,out.lang)
        rows[i]={index=p.virtual and i or nearby[r.id].index,name=name,kind=r.kind,code=r.code,distance=r.distance,
            number=p.virtual and r.id or nil,addon=r.addon,reason=reason and L(reason,out.lang),
            used=not p.virtual and Formation.occupied(v.cast,r.kind~='Hunter' and r or nil) or nil}
    end
    out.people,out.virtual=rows,p.virtual
    out.scanError=Dancers.error and L(Dancers.error,out.lang)
end

local function snapshot(v,p)
    local lang=language(p)
    local s,cast=v.current,v.cast
    local entry=s and s.entry or v.entries[v.index]
    local busy=v.pending or v.queued
    local out={index=v.index,total=v.total,group=v.group,query=v.query,track=track(entry),
        importing=not not v.importing,busy=not not busy,settings=C.global,lightMax=C.light_max,
        song=entry and (s and s.options or v.options),seat=cast.index,seats={},layout=cast.layout,
        spacing=cast.spacing,stage=Formation.stage_index(cast.studio),
        lang=lang,status=L(Library.error or v.status,lang),link=not not v.link,
        canClean=not not (wds_import and wds_import.canClean),audio=not not v.audio_ready}
    if entry and entry.tracks then
        out.distinct=Formation.distinct(cast,#entry.tracks)
        if s then out.original=not not s.opening end
    end
    if out.song and C.global.shared_volume then
        local song={}
        for k,value in pairs(out.song) do song[k]=value end
        song.volume=C.global.volume
        out.song=song
    end
    if s then
        local a=p.tab=='song' and Adjust.active(s)
        if a then out.adjust=Adjust.view(a) end
        -- UpdateMotion consumes the accepted seek on its next tick.
        out.playing={time=s.seek or s.time,first=s.first,last=s.entry.pose and 0 or s.last,duration=s.duration,frame=s.frame,
            paused=not not s.paused,recovery=not not (s.recovery or s.end_rendered),
            follow=not not s.follow,room=not not s.link_room,frames=#s.clip.frames}
        if s.placement then
            local m=s.placement
            out.pose={x=m.x,y=m.y,z=m.z}
        end
        if s.studio then out.stage=Formation.stage_index(s.studio.name) end
    end
    for i,slot in ipairs(cast) do
        local name=slot.dancer and dancer_name(slot.dancer,lang)
        out.seats[i]={seat=slot.seat,kind=slot.dancer and slot.dancer.kind,name=name,x=slot.x,y=slot.y,z=slot.z,angle=slot.angle,pose=slot.pose}
    end
    if last_list~=v.entries then last_list=v.entries;revision=revision+1 end
    out.revision=revision
    if p.tab=='dancers' and v.pose_group then
        out.poseGroup=true
        if p.poseRevision~=revision then
            out.poses={}
            for i,e in ipairs(v.poses) do out.poses[i]={id=Library.key(e),name=e.name} end
        end
    end
    if p.revision~=revision then
        out.rows={}
        for i,e in ipairs(v.entries) do out.rows[i]={name=e.name,source=e.source} end
    end
    if p.language~=lang then
        out.stages={}
        for i,name in ipairs(Formation.stages) do
            out.stages[i]={name=L(name,lang),description=L(Panel.descriptions[i],lang)}
        end
    end
    if p.tab=='settings' and C.global.shortcuts then out.bindings=C.bindings end
    if p.tab=='dancers' and not s and not busy then dancers(v,p,out) end
    if p.tab=='link' and v.link and not busy then out.lobby=v.link.web(v,lang) end
    if #v.errors>0 then
        out.errors={}
        for i,e in ipairs(v.errors) do out.errors[i]=e.name..' · '..L(e.error,lang) end
    end
    return out
end

local ranges={volume={0,100},height={-.8,1.2},distance={.65,1.8},first={0,36000},last={0,36000},
    music_delay={-30,30},camera_delay={-30,30},expression_delay={-30,30}}
local function valid(key,value,options)
    if type(options[key])=='boolean' then return type(value)=='boolean' end
    if key=='speed' then
        for _,speed in ipairs(C.speeds) do if value==speed then return true end end
    elseif key=='gaze_mode' then return C.gaze_modes[value]~=nil
    elseif key=='choreography' then return C.choreography[value]~=nil
    elseif key=='order' then return Library.modes[value]~=nil end
    local bounds=ranges[key] or C.lights[key] or C.tuning[key]
    return bounds and type(value)=='number' and value>=bounds[1] and value<=bounds[2]
end

local function song_option(o,s,k,x)
    if s and (s.link_room or k=='choreography' or k=='pitch' or k=='outro' or k=='background') then return end
    if k=='resetTiming' then
        C.set_range(o,s,0,0)
        o.music_delay,o.camera_delay,o.expression_delay=0,0,0
    elseif k=='resetCamera' then o.height,o.distance=0,1
    elseif rawget(o,k)==nil or not valid(k,x,o) then return
    elseif k=='volume' and C.global.shared_volume then
        if not C.set_global(k,x) then return 'Save failed' end
        return
    elseif k=='first' or k=='last' then
        if not C.set_range(o,s,k=='first' and x or o.first,k=='last' and x or o.last) then
            return 'Start must be before end'
        end
    else o[k]=x end
    if not C.save_song(o) then return 'Save failed' end
end

local function lineup(v,p,dispatch)
    local cast=v.cast
    local cmd,x=p.cmd,p.value
    local slot=Formation.slot(cast,cast.index)
    if cmd=='seat' and x>=1 and x<=Formation.limit then
        if not v.current or Formation.slot(cast,x) then cast.index=x end
    elseif cmd=='seat_pose' and slot and v.pose_group then dispatch(cmd,x)
    elseif cmd=='spacing' or cmd=='offset' and slot then
        if cmd=='spacing' then cast.spacing=math.max(.6,math.min(2.5,x))
        elseif p.key=='angle' then slot.angle=math.max(-180,math.min(180,x))
        elseif p.key=='x' or p.key=='z' then slot[p.key]=math.max(-12,math.min(12,x))
        elseif p.key=='y' and v.pose_group then slot.y=math.max(-3,math.min(3,x))
        elseif p.key=='reset' then slot.angle,slot.x,slot.y,slot.z=nil,nil,nil,nil end
        if v.current then v.current.placement.arrange=true end
    elseif v.current then return
    elseif cmd=='layout' and Formation.layouts[x] then cast.layout=x
    elseif cmd=='hunter' or (slot and (cmd=='solo' or cmd=='remove')) then dispatch(cmd)
    elseif cmd=='rescan' then Dancers.request(true)
    elseif cmd=='assign' then
        if p.virtual then
            local r=Virtual.catalog[x]
            if r and not r.reason then dispatch('dancer',Virtual.selection(r,r.name..L(' (virtual)'))) end
        else
            sync_nearby()
            for _,item in pairs(nearby) do
                if item.index==x then
                    local r=item.row
                    local reason=Dancers.reason(r,C.global.standins)
                    if reason then return reason end
                    dispatch(r.kind=='Hunter' and 'hunter' or 'dancer',r)
                    return
                end
            end
            return Dancers.error or 'Dancer unavailable'
        end
    end
end

local function act(v,p,dispatch)
    local cmd,x,k,s=p.cmd,p.value,p.key,v.current
    if cmd=='global' and k=='reff_language' then
        if (x=='auto' or x=='zh' or x=='en') and not C.set_global(k,x) then return 'Save failed' end
        return
    end
    local entry=s and s.entry or v.entries[v.index]
    if v.pending or v.queued then
        if cmd=='Stop' then dispatch('cancel') end
        return
    end
    if cmd=='Stop' and s then dispatch('Stop');return end
    if cmd=='global' and k=='midnight' then
        if not C.set_global(k,not not x) then return 'Save failed' end
        return
    end
    if cmd=='link' and v.link and not (s and s.recovery) then
        local follow=v.link.web_action(v,k,x)
        if follow then dispatch('follow',follow,language(p)) end
        return
    end
    if s and (s.follow or s.recovery or s.end_rendered) then return end
    if cmd=='Favorite' or cmd=='Add to playlist' or v.group==7 and v.index>0 and (cmd=='up' or cmd=='down') then
        -- A queued click can arrive after auto-advance. Only edit the track shown.
        if entry and not v.importing and (not x or x==Library.key(entry)) then dispatch(cmd) end
        return
    end
    if cmd=='source' and Library.sources[x] or cmd=='search' and type(x)=='string' then
        if not v.importing and not (s and s.link_room) then dispatch(cmd,x) end
        return
    end
    if cmd=='binding' then return C.rebind(k,x) end
    if cmd=='global' then
        if k=='standins' then
            if s then return end
            Dancers.request(true)
        end
        if k=='lights' then
            C.reset_lights()
            if not C.save_global() then return 'Save failed' end
        elseif C.global[k]~=nil and valid(k,x,C.global) and not C.set_global(k,x,s and s.options or v.options) then return 'Save failed' end
    elseif cmd=='adjust' then
        local a=Adjust.active(s)
        if not a or type(x)~='table' or x.id~=Adjust.view(a).id then return end
        -- A cut may occur between displaying the timestamp and receiving the click.
        if k=='pin' then
            local frame=s.camera.frames[x.shot]
            if not frame or (frame.shot or 1)~=x.shot then return end
            Adjust.edit(a,k,frame.time)
        else Adjust.edit(a,k,x.value) end
        if Adjust.flush(true)==false then return 'Save failed' end
    elseif cmd=='song' and entry and not v.importing then
        return song_option(s and s.options or v.options,s,k,x)
    elseif cmd=='Next' or cmd=='Previous' then
        if v.can_skip and not v.importing then dispatch(cmd) end
    elseif s then
        if v.pose_group and p.tab=='dancers' and (cmd=='seat' or cmd=='offset' or cmd=='spacing' or cmd=='seat_pose') then
            return lineup(v,p,dispatch)
        elseif s.placement and cmd=='position' then
            local m=s.placement
            if k=='reset' then m.x,m.y,m.z,m.dx,m.dz=0,0,0,nil,nil
            elseif k=='x' or k=='y' or k=='z' then m[k]=math.max(-3,math.min(3,x)) end
            m.changed=true
        elseif cmd=='select' and v.can_skip and v.entries[x] and x~=v.index then
            dispatch('switch',x)
        elseif not s.entry.pose then
            if cmd=='pause' and (not not s.paused)~=x then dispatch(x and 'Pause' or 'Resume')
            elseif cmd=='seek' or cmd=='jump' or (cmd=='frame' and s.paused) then
                local t=cmd=='seek' and x or (s.seek or s.time)+x/(cmd=='frame' and s.clip.fps or 1)
                s.seek=math.max(s.first,math.min(s.last,t))
            end
        end
    elseif cmd=='stage' and Formation.stages[x] then
        v.cast.studio=x>1 and Formation.stages[x] or nil
    elseif p.tab=='dancers' and cmd~='Play' then return lineup(v,p,dispatch)
    elseif not v.importing then
        if cmd=='select' and v.entries[x] or cmd=='refresh'
            or cmd=='clean' and wds_import and wds_import.canClean then dispatch(cmd,x)
        elseif cmd=='Play' and entry and #v.cast>0 then dispatch('Play',nil,language(p)) end
    end
end

function M.register(state,dispatch)
    SDK.register(id,{methods={
        [id..'.state']=function(p)
            if not reff_native.is_visible() then return {hidden=true} end
            return snapshot(state(),p)
        end,
        [id..'.action']=function(p)
            local warning=act(state(),p,dispatch)
            local out=snapshot(state(),p)
            if warning then out.warning=L(warning,out.lang) end
            return out
        end
    }},reff_native)
end
return M
