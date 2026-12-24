local Clip=require('WildsDanceStudio.implementer_clip')
local Cache=require('WildsDanceStudio.motion_cache')
local Rig=require('WildsDanceStudio.implementer_rig')
local Double=require('WildsDanceStudio.npc_double')
local Dancers=require('WildsDanceStudio.dancers')
local Virtual=require('WildsDanceStudio.virtual_dancer')
local Concert=require('WildsDanceStudio.concert')
local VirtualFace=require('WildsDanceStudio.virtual_face')
local Formation=require('WildsDanceStudio.formation')
local Terrain=require('WildsDanceStudio.foot_terrain_probe')
local cast=Formation.new()
local Q=require('WildsDanceStudio.body_foot_orientation')
local Feet=require('WildsDanceStudio.foot_plant')
local Cat=require('WildsDanceStudio.felyne')
local Monster=require('WildsDanceStudio.monsters')
local Walk=require('WildsDanceStudio.return_walk')
local Input=require('WildsDanceStudio.return_input')
local PoseInput=require('WildsDanceStudio.pose_input')
local Arms=require('WildsDanceStudio.arm_retarget')
local FortniteHands=require('WildsDanceStudio.fortnite_hands')
local Hands=require('WildsDanceStudio.hand_retarget')
local Palms=require('WildsDanceStudio.palm_contact')
local Audio=require('WildsDanceStudio.implementer_audio')
local Clock=require('WildsDanceStudio.playback_clock')
local Controls=require('WildsDanceStudio.playback_controls')
local Adjust=require('WildsDanceStudio.camera_adjust')
local Camera=require('WildsDanceStudio.implementer_camera')
local Background=require('WildsDanceStudio.implementer_background')
local Eyes=require('WildsDanceStudio.eye_follow')
local Outfit=require('WildsDanceStudio.outfit')
local Expression=require('WildsDanceStudio.implementer_expression')
local NativeFace=require('WildsDanceStudio.implementer_native_face')
local Library=require('WildsDanceStudio.implementer_library')
local Sync=require('WildsDanceStudio.link_sync')
local Link=rawget(_G,'wds_link') and require('WildsDanceStudio.link_client')
local Gear=require('WildsDanceStudio.hunter_accessories')
local StageChains=require('WildsDanceStudio.stage_chains')
local catalog,entries,names,index={},{},{},1
local poses,pose_by_id={},{}
local group,query=1,''
local options
local Panel=require('WildsDanceStudio.player_panel')
local queued
local face_ready,face_refresh
local pending,current
local status='Ready'
local importing,scan_after,import_errors=nil,0,{}

-- Hide GUI uses this REF draw gate. Only veto our own frames so the user's
-- Graphics setting and any other plugin's visibility decisions remain intact.
local presenting,web_language
re.on_pre_gui_draw_element(function()
    if presenting and Controls.global[presenting] then return false end
end)

-- Only switch the menu at session boundaries. The normal REF key owns it in between.
local function present(active)
    local was_active=presenting~=nil
    presenting=active and (current.entry.pose and 'hide_pose_ui' or 'hide_ui') or nil
    if was_active==active then return end
    if web_language then
        if not active then web_language=nil end
        return
    end
    if reframework and reframework.mcp_set_draw_ui and reframework:is_drawing_ui()==active then
        reframework:mcp_set_draw_ui(not active)
    end
end

local function filter(keep_slot)
    local entry=current and current.entry or entries[index]
    local next_row=keep_slot and index or 1
    entries,names,index=Library.filter(catalog,group,query,entry and Library.key(entry))
    if current then
        -- Keep playing outside the new results. After removal the successor
        -- slides into the vacated slot. A different filter starts at row one.
        current.next_row=entries[index]~=entry and next_row or nil
        if current.next_row then index=math.max(1,math.min(next_row,#entries)) end
    end
end

local function studio(name)
    if name and name~='Current scene' then return {name=name,night=name~='White studio',theme=Panel.themes[name]} end
end

local function play(i,keep,edit)
    local entry=edit and current.entry or entries[i]
    local opt=edit and current.options or Controls.select(entry,options)
    pending={members={},path=entry.path,name=entry.name,entry=entry,options=opt,music=opt.music and entry.music,
        camera=opt.camera and entry.camera,expression=opt.expression and entry.expression,
        background=opt.background and entry.background}
    if keep then
        -- While the new track loads, only the playing song owns the set and
        -- the cast. In particular, never measure standing height from a dance.
        pending.swap,pending.studio,pending.viewer=i,current.studio,current.viewer
        pending.link_stage,pending.body=current.link_stage,current.body
        for j,a in ipairs(current.actors) do
            pending.members[j]={seat=a.seat,dancer=a.dancer,target=a.rig.target,
                ground=a.plant and a.plant.ground,origin=a.plant and not a.rig.cat and not a.rig.monster and a.plant.originY}
        end
    else
        index,options=i,opt
        pending.studio=studio(cast.studio)
        pending.members=Formation.members(cast,opt.standins)
        for j,member in ipairs(pending.members) do
            local row=member.dancer
            if row and row.double then pending.wait_doubles=true end
            if row and row.virtual and not pending.loading_slot then pending.loading_slot=j end
        end
    end
    if entry.pose and #cast>1 then
        -- Track one owns the library cursor even when the first seat is pinned.
        local tracks,indices={entry},{[entry]=1}
        for j,m in ipairs(pending.members) do
            local slot=cast[j]
            local id=slot.pose
            if edit and slot==edit.slot then id=edit.id end
            local pose=pose_by_id[id] or entry
            if not indices[pose] then
                tracks[#tracks+1]=pose
                indices[pose]=#tracks
            end
            m.track,m.pose_entry=indices[pose],pose
        end
        pending.pose_tracks,pending.edit=tracks,edit
    end
    status='Loading '..entry.name
end

local function same_scene(s)
    return not s.follow and not s.link_room and not s.end_rendered
        and (s.studio and s.studio.name or nil)==cast.studio
end

local function next_track(s,step)
    return Library.next_index(index,#entries,Controls.global.order,step,s.next_row)
end

local function skip(target)
    if not target or (target==index and not current.next_row) or current.recovery or pending then return end
    if same_scene(current) then
        play(target,true)
        return
    end
    current.skip=target
    pending={stop=true}
end

local function link_request(entry,stage)
    local opt=Controls.select(entry)
    opt.background,opt.outro=false,false
    return {members={{}},path=entry.path,name=entry.name,entry=entry,options=opt,
        studio=studio(Formation.stages[stage]),camera=opt.camera and entry.camera,
        music=opt.music and rawget(_G,'wds_audio') and entry.music,
        expression=opt.expression and entry.expression}
end

local function follow(f)
    if not f or current or pending or queued or importing or not f.peer.play or f.peer.play.leader then return end
    pending=link_request(f.entry,f.invite and f.invite.stage or f.peer.play.stage)
    pending.follow=f
    local opt=pending.options
    opt.first,opt.last=0,0
    opt.speed,opt.loop=f.peer.play.speed,f.peer.play.loop
    status='Loading'
end

local function sample_time(s,now)
    if s.seek then s.seek_loops=s.loops end
    if s.follow then return Sync.drive(s,now,Clock.sample) end
    local last,held=s.last_clock,s.held
    local time=Clock.sample(s,now)
    local fx=s.concert
    if fx and fx.exitFrame then
        if time<s.last or s.options.loop then
            fx.exitFrame,fx.exitTime=nil,nil
        elseif not (held or s.held) then
            fx.exitTime=fx.exitTime+(now-last)*s.speed
            fx.exitFrame=math.min(fx.score.exitFrames,1+math.floor(fx.exitTime*30))
        end
    end
    s.score_loops=s.first==0 and s.last==s.clip.duration and s.loops-(s.seek_loops or 0) or 0
    if s.clip.motion_loop then
        s.motion_offset=s.score_loops*(s.clip.duration-s.clip.loop_start)
    end
    return time
end

local function scan(result)
    catalog=Library.scan(result)
    poses,pose_by_id={},{}
    for _,entry in ipairs(catalog) do
        if entry.pose then
            poses[#poses+1]=entry
            pose_by_id[Library.key(entry)]=entry
        end
    end
    for _,slot in ipairs(cast) do
        if not pose_by_id[slot.pose] then slot.pose=nil end
    end
    filter()
end

local function refresh(clean)
    Cache.reset()
    importing=rawget(_G,'wds_import')
    if importing then
        importing.refresh(clean)
        scan_after=0
    end
    if not importing then scan() end
end

local function poll_import()
    if os.clock()<scan_after then return end
    scan_after=os.clock()+.15
    local result=importing.poll()
    if not result then return end
    importing=nil
    if result.notice then status=result.notice end
    import_errors={}
    for _,row in ipairs(result) do
        if row.error then import_errors[#import_errors+1]=row end
    end
    scan(result)
end

-- One short status snapshot, independent of motion length and playback decisions.
local function report(s,message)
    status=message
    local progress=s.entry.pose and 'Hold until stopped' or
        string.format('Time %.3f / %.3f s   Source %d / %d',s.time,s.duration,s.frame,#s.clip.frames)
    local text=string.format('%s\n%s\n%s\nMapped %d / %d   Updates %d   Havok %d   Render %d\nChecks %d   Max local error %.4f deg   Hip error %.3f mm\n',
        message,s.name,progress,s.rig.mapped,#s.clip.keys,
        s.updates,s.havok,s.render,s.checks,s.angle,s.distance*1000)
    text=text..string.format('COG error %.3f mm   Grounding %s\n',s.cog_error*1000,
        s.plant and string.format('on   Hip bias %.1f mm',s.plant.bias*1000) or 'off')
    if s.walk_elapsed then
        text=text..string.format('Return %.3f / %.3f s   Step %d / %d\n',s.walk_elapsed,s.walk.duration,s.walk_step,#s.walk.steps)
    end
    text=text..string.format('Music %s  |  Camera %s  |  Expression %s\n',s.audio_status,s.camera_status,s.expression_status)
    if s.background_status then text=text..'Background '..s.background_status..'\n' end
    if s.lighting then text=text..'Light show '..s.lighting..'\n' end
    if s.placement then
        local p=s.placement
        text=text..string.format('Pose offset %.3f %.3f %.3f m   Input %s\n',p.x,p.y,p.z,p.input_source or 'idle')
    end
    if s.plant and s.plant.ground.shoe then text=text..'Sole '..s.plant.ground.shoe.material..'\n' end
    text=text..string.format('Speed %.2fx   Volume %.0f%%   Loop %s   Cycles %d\n',
        s.options.speed,Controls.volume_source(s.options).volume,s.options.loop and 'On' or 'Off',s.loops)
    if s.rig.target.model then
        text=text..'Skeleton '..s.rig.target.model..'  |  Fingertips '..(s.tip_source or 'Off')..'\n'
    end
    if s.dancer then text=text..'Dancer '..s.dancer.name..'  |  '..s.dancer.code..'\n' end
    if s.formation then
        if s.formation.studio then text=text..'Stage '..s.formation.studio..'\n' end
        text=text..string.format('Formation %s | %d dancers\n',s.formation.layout,#s.formation.points)
        for i,a in ipairs(s.actors) do
            local p=s.formation.points[s.link_seat or i]
            text=text..string.format('  %d %s  (%.2f, %.2f) m  Frame %d  Updates %d  Render %d  %s\n',
                i,a.dancer and a.dancer.name or 'Hunter',p.x,p.z,a.frame,a.updates,a.render,a.expression_status)
        end
    end
    if s.secondary then
        text=text..string.format('Chain2 %d groups   JointConstraints %d layers\n',
            s.secondary.spec.groups or 0,#s.secondary.layers)
    end
    pcall(fs.write,'WildsDanceStudio_status.txt',text)
end

local function release_media(s,keep)
    local first_error
    if s.concert then
        local ok,err=pcall(Virtual.destroy,s.concert)
        if ok then s.concert=nil else first_error=err end
    end
    if s.background then
        local ok,err=pcall(Background.restore,s.background)
        if ok then s.background=nil;s.background_status='Stopped' else first_error=err end
    end
    if s.studio and not keep then
        local ok,err=pcall(function()
            Background.restore_exposure(s.studio.model)
            Virtual.destroy(s.studio)
        end)
        if ok then s.studio=nil else first_error=first_error or err end
    end
    if s.audio then Audio.stop(s.audio);s.audio=nil;s.audio_status='Stopped' end
    for _,a in ipairs(s.actors) do
        if a.native_face then
            local ok,err=pcall(function() NativeFace.restore(a.native_face,Dancers.resolve(a.dancer,true)) end)
            if ok then a.native_face=nil;a.expression_status='Restored' else first_error=first_error or err end
        end
        if a.expression then
            local ok,err=pcall(Expression.restore,a.expression)
            if ok then a.expression=nil;a.expression_status='Restored' else first_error=first_error or err end
        end
    end
    local camera=s.camera or s.locked_view
    if camera and not keep then
        local ok,err=pcall(Camera.restore,camera)
        if ok then
            s.camera=nil;s.camera_status='Restored'
            s.locked_view=nil
        else first_error=first_error or err end
    end
    if first_error then error(first_error) end
end

local function release_actor(a)
    if a.dancer and a.dancer.double then Double.destroy(a.dancer)
    elseif a.dancer and a.dancer.virtual then
        Virtual.destroy(a.dancer)
    elseif a.acquired then
        local transform,context=Dancers.resolve(a.dancer,true)
        if not transform or transform:get_address()~=a.rig.id then
            return a.dancer and 'Dancer unavailable' or 'Hunter unavailable or replaced. Previous pose could not be restored.'
        end
        Gear.restore(a.gear,transform)
        StageChains.restore(a.stage_chains,transform)
        local restored,why=pcall(Rig.restore,a.rig,transform)
        if a.rig.monster then Monster.display(a,transform,context,true) end
        Dancers.release(a,transform)
        if not restored then error(why,0) end
        if a.rig.replaced then return 'Replaced joints skipped' end
    end
end

local function at_slot(slot,dancer,reason)
    return '#'..slot..(dancer and ' '..dancer.name or '')..' | '..reason
end

local function failure(err)
    local slot=pending and (pending.active_slot or pending.loading_slot)
    if slot and #pending.members>1 then return at_slot(pending.members[slot].seat or slot,pending.members[slot].dancer,tostring(err)) end
    return tostring(err)
end

local cancel_pending
local function finish(reason)
    local s=current
    if not s then return end
    if pending and pending.swap then cancel_pending() end
    PoseInput.stop()
    local slot=s.formation and s.active_slot
    if reason=='Completed' or reason=='Stopped' then slot=nil end
    local media_ok,media_error=pcall(release_media,s)
    local visible,visibility_error=pcall(Dancers.restore_viewer,s)
    local ok,err=true
    for i=#s.actors,1,-1 do
        local a=s.actors[i]
        if not a.released then
            local done,why=pcall(release_actor,a)
            if done then
                a.released=true
                if why and not s.incomplete then s.incomplete=why;slot=s.formation and i end
            else
                if ok then slot=s.formation and i end
                ok,err=false,err or why
            end
        end
    end
    if s.incomplete and s.incomplete~='Replaced joints skipped' then reason=s.incomplete
    else reason=reason..' | '..(s.incomplete or 'Restored') end
    if not media_ok or not visible then
        reason='Media restore pending: '..tostring(media_error or visibility_error)
        s.recovery=true
        report(s,reason)
        log.error('[WDS] '..reason)
        return
    end
    if ok then current=nil else
        s.recovery=true
        reason='Restore pending: '..tostring(err)
    end
    if slot then reason=at_slot(s.actors[slot].seat or slot,s.actors[slot].dancer,reason) end
    report(s,reason)
    if Link and not current then Link.ended(s) end
    if not s.follow and not s.link_room and not current and not s.advance_attempted
        and (reason=='Completed | Restored' or (s.skip and reason=='Stopped | Restored')) then
        local next_index=s.skip or next_track(s)
        if next_index and not importing then
            queued={index=next_index,targets={},viewer=s.viewer,after=os.clock()+.35}
            for i,a in ipairs(s.actors) do queued.targets[i]={dancer=a.dancer,target=a.rig.target} end
        end
    end
    if not current and not queued and group==6 then filter() end
    if ok then log.info('[WDS] '..s.name..' '..reason) else log.error('[WDS] '..reason) end
end

local function bind_actor(request,member,clip,first,last)
    local ground,dancer=member.ground,member.dancer
    local transform,context=Dancers.resolve(dancer)
    assert(transform,dancer and 'Dancer unavailable' or 'Enter the game with a hunter first')
    assert(not member.target or Rig.matches(transform,member.target),'Skeleton changed before playback')
    local rig,plant
    if dancer and dancer.monster then
        rig,plant=Monster.bind(transform,clip,dancer,context)
    else rig=Rig.bind(transform,clip,dancer and dancer.cat) end
    if ground and ground.id==rig.id and rig.cog then
        local origin=rig.cog.position.y+rig.hip.y
        if rig.cat then plant=Cat.prepare(clip,ground,origin)
        else
            plant=member.plant or Feet.prepare(clip,ground.geometry,ground,origin)
            if member.plant then
                -- The idle pose may have moved slightly during preparation.
                plant.bias,plant.originY=plant.bias+plant.originY-origin,origin
            end
            if request.entry.pose then Feet.pose(plant,clip,rig,transform) end
        end
    end
    local s={clip=clip,rig=rig,dancer=dancer,name=request.name,time=0,frame=1,updates=0,havok=0,render=0,
        options=request.options,entry=request.entry,loops=0,first=first,last=last,
        checks=0,angle=0,distance=0,cog_error=0,next_check=0,
        audio_status=request.music and 'Starting' or (request.entry.music and 'Off' or 'No file'),
        camera_status=request.camera and 'Starting' or (request.entry.camera and 'Off' or 'No file'),
        expression_status=request.expression and 'Starting' or (request.entry.expression and 'Off' or 'No file')}
    s.plant=plant
    local credit=request.entry.credits and request.entry.credits.original_credit
    local paired=s.options.contacts and request.entry.source==3 and credit and credit:match('^Fortnite / .+ / EID_')
    if (clip.arm_geometry or paired) and not rig.cat and not rig.monster then
        local function lookup(name)
            local joint=assert(transform:call('getJointByName',name),name)
            return {parent=joint:call('get_Parent'):call('get_Name'),p=Q.vec(joint:call('get_BaseLocalPosition')),
                q=Q.quat(joint:call('get_BaseLocalRotation'))}
        end
        local tips
        if rig.target.model and (clip.hand_geometry or paired) then
            local loaded,profiles=pcall(json.load_file,'WildsDanceStudio/target_hands.json')
            if loaded and profiles then tips=profiles[rig.target.model] end
        end
        if not clip.arm_geometry then
            local ok,plan=pcall(FortniteHands.bind,clip,lookup,tips)
            if ok then s.paired_hands=plan else log.info('[WDS] Hand spacing unavailable: '..tostring(plan)) end
            return s
        end
        local ok,arms=pcall(Arms.bind,clip.arm_geometry,lookup)
        if ok then s.arms=arms else log.info('[WDS] Arm calibration unavailable: '..tostring(arms)) end
        if clip.matched_contact then s.matched_contact=clip.matched_contact
        elseif request.entry.import and not clip.checked_contacts and not clip.hand_contacts and clip.hand_geometry then
            local ok,match=pcall(function()
                local profile=json.load_file('WildsDanceStudio/known_contacts.json')
                if profile then return Hands.identify(clip,profile) end
            end)
            if ok and match then
                clip.hand_contacts=match
                s.matched_contact=match.ranges[1].label
            elseif not ok then
                log.info('[WDS] Contact matching unavailable: '..tostring(match))
            end
        end
        local hand_ok,hands=pcall(Hands.bind,clip,rig.channels,s.arms,lookup,tips)
        if hand_ok then
            s.hands=hands
            if hands then s.tip_source=tips and 'Mesh' or 'Joint estimate' end
        else log.info('[WDS] Hand calibration unavailable: '..tostring(hands)) end
        if s.arms and s.options.contacts then
            local prepared,palms=pcall(function()
                local waist=tips and Rig.active_material(transform,tips.waist)
                return Palms.bind(clip,s.arms,lookup,s.hands,waist)
            end)
            if prepared then s.palms=palms else log.info('[WDS] Palm calibration unavailable: '..tostring(palms)) end
        end
    end
    return s
end

local function bind_face(a,transform,expression,ok,track)
    local rig,dancer=a.rig,a.dancer
    local virtual=dancer and dancer.virtual
    if virtual then a.secondary=dancer.model.fx end
    if expression and rig.monster and not virtual then
        a.expression_status='Monster face not mapped'
    elseif expression and rig.cat and dancer.kind~='Palico' then
        a.expression_status='Felyne face not mapped'
    elseif expression or virtual and a.options.expression then
        if not ok then a.expression_status=tostring(track)
        elseif virtual then
            a.virtual_face,a.expression_status=VirtualFace.bind(transform,rig,dancer.asset,track)
        elseif not track then a.expression_status='No file'
        elseif not dancer and Expression.supported(track)
            or dancer and Expression.npc(track,dancer,transform) then a.expression=track
        elseif dancer and dancer.double and not dancer.face_id then a.expression_status='NPC face unavailable'
        else
            local bound,native,why=pcall(NativeFace.bind,track.tracks,transform,dancer and dancer.kind,dancer and dancer.face_id)
            if bound and native then
                a.native_face=native
                local backend=native.kind=='Palico' and 'Palico' or native.joints and 'NPC' or 'Native'
                a.expression_status=string.format('%s %d/%d tracks',backend,#native.bindings,#track.tracks)
                if #native.missing>0 then a.expression_status=a.expression_status..' | unsupported: '..table.concat(native.missing,', ') end
            else a.expression_status=tostring(bound and why or native) end
        end
    end
end

local function read_clips(request)
    local tracks=request.pose_tracks or request.entry.tracks
    local clips=request.clips or {}
    request.clips=clips
    for i=#clips+1,tracks and #tracks or 1 do
        local path=i==1 and request.path or tracks[i].path
        if not Cache.ready(path) then return false end
        clips[i]=Clip.open(Cache.read(path))
    end
    local room=request.link_room or request.follow and request.follow.invite
    if room then room.cached_tracks=nil end
    for i,m in ipairs(request.members) do
        m.track=m.track or request.follow and request.follow.track or request.link_room and request.link_room.seats[1].track
            or (tracks and request.options.choreography~=4 and ((m.seat or i)-1)%#clips+1 or 1)
    end
    if request.entry.tracks then
        request.opening=Formation.opening(clips,room and room.seats or request.members,room and 1 or request.options.choreography)
    end
    return true
end

local function bind_cast(request)
    if not request.clips then assert(read_clips(request)) end
    local tracks,clips=request.entry.tracks,request.clips
    local raw=clips[1].source_data
    local duration=clips[1].duration
    for i=2,#clips do duration=math.max(duration,clips[i].duration) end
    local first,last=Controls.range(request.options,duration)
    if request.entry.pose then first,last=0,math.huge end
    assert(first,'Invalid range. Check Start and End or reset timing.')
    local actors,seen={},{}
    for i,member in ipairs(request.members) do
        request.active_slot=i
        local track=member.track
        local a=bind_actor(request,member,clips[track],first,last)
        a.seat=member.seat
        a.pose_entry=member.pose_entry
        a.track,a.duration,a.face_data=track,duration,clips[track].source_data.expression
        assert(not seen[a.rig.id],'Already in group')
        seen[a.rig.id]=true
        actors[i]=a
    end
    request.active_slot=nil
    local s=actors[1]
    s.follow=request.follow
    s.link_room=request.link_room
    s.link_stage=request.link_stage
    s.opening=request.opening
    s.actors,s.body=actors,request.body
    s.independent=request.pose_tracks and #clips>1 or tracks and request.options.choreography~=4 and #actors>1
    if #actors>1 or request.studio then
        local viewer=Rig.player()
        assert(viewer and viewer:get_address()==request.viewer,'Hunter changed')
        local ok,read=pcall(Terrain.ground_reader)
        if request.swap then
            s.formation=request.formation or current.formation
        elseif request.link_stage and (s.link_room or s.follow and s.follow.invite) then
            s.formation,s.link_seat=Link.stage_plan(s,viewer)
        elseif s.follow then
            -- The saved solo cast may be a different set or include extra dancers.
            local solo=Formation.new()
            solo.studio=request.studio.name
            s.formation=Formation.plan(solo,actors,viewer)
        else s.formation=Formation.plan(cast,actors,viewer,ok and read,s.opening) end
        if request.studio then s.formation.plane=request.studio.model.plane end
        for i,a in ipairs(actors) do
            if request.studio then
                local floor=s.formation.origin.y
                local ground=assert(a.plant,'No standing terrain').ground
                if request.studio.night then
                    local legs=a.rig.cat and ground or a.plant
                    a.plant.contacts=a.plant.contacts or {legs.L,legs.R}
                    s.formation.points[s.link_seat or i].plant=a.plant
                end
                ground.read=function()return floor end
            end
            if not request.swap and a.dancer then
                local p=s.formation.points[i].origin
                if a.dancer.double then assert(Double.resolve(a.dancer)):call('set_Position',Vector3f.new(p.x,p.y,p.z))
                elseif a.dancer.virtual then Virtual.place(a.dancer,p) end
            end
        end
    end
    request.session,request.raw=s,raw
end

local function reset_pose(s)
    local transforms={}
    for i,a in ipairs(s.actors) do
        local xf,context=Dancers.resolve(a.dancer)
        assert(xf and Rig.matches(xf,a.rig.target),'Dancer unavailable')
        if a.stage or a.dancer then Dancers.watch(a,xf,context) end
        transforms[i]=xf
    end
    for i,a in ipairs(s.actors) do
        if not a.rig.monster then
            Rig.restore_pose(a.rig,transforms[i])
            assert(not a.rig.replaced,'Skeleton changed')
        end
    end
end

-- These fields belong to the uninterrupted performance. The new song gets
-- fresh tracks, a new clock and freshly calibrated foot and hand targets.
local function retain_cast(s,previous)
    for i,a in ipairs(s.actors) do
        local old=previous.actors[i]
        a.acquired,a.gear,a.stage_chains=old.acquired,old.gear,old.stage_chains
        a.rig.motion,a.rig.restart_leg_ik=old.rig.motion,old.rig.restart_leg_ik
        if a.rig.cog and old.rig.cog then
            -- Pose offsets are relative to the original place, which can be nil in the field.
            if previous.placement then a.rig.cog.stage=old.pose_home
            else a.rig.cog.stage=old.rig.cog.stage end
        end
        a.stage,a.anchor,a.facing,a.center=old.stage,old.anchor,old.facing,old.center
        a.reposition=s.formation~=previous.formation and s.formation.points[i] or old.reposition
        a.viewer,a.hidden,a.npc_rate=old.viewer,old.hidden,old.npc_rate
        a.lod,a.drawn,a.props=old.lod,old.drawn,old.props
        if a.stage and a.plant then a.plant.ground.base_y=a.stage.origin.y end
        if s.formation then s.formation.points[i].offset=nil end
    end
    s.has_hunter=previous.has_hunter
    s.free_active,s.free_view=previous.free_active,previous.free_view
    s.camera,s.locked_view=previous.camera,previous.locked_view
    if s.placement and previous.placement then
        s.placement=previous.placement
        s.placement.pending=true
    elseif s.placement or previous.placement then
        if s.formation then s.formation.pose_delta=nil end
        if not s.free_view then s.free_active=nil end
    end
end

local function start(request)
    local previous=request.swap and current
    if previous then
        reset_pose(previous)
        -- An incompatible track must not tear down a working performance.
        -- The old pose is reapplied by drive() in this same UpdateMotion.
        local ok,err=pcall(bind_cast,request)
        if not ok then
            status=failure(err)
            cancel_pending()
            return
        end
    elseif not request.session then bind_cast(request) end
    local s,raw=request.session,request.raw
    if s.follow and not Sync.target(s.follow,s.follow.now()) then error('Leader stopped',0) end
    if s.link_room and s.link_room~=Link.room then error('Room closed',0) end
    local actors,transforms,contexts=s.actors,{},{}
    local viewer=s.formation and Rig.player()
    if s.formation then assert(viewer and viewer:get_address()==request.viewer,'Hunter changed') end
    for i,a in ipairs(actors) do
        request.active_slot=i
        local xf,context=Dancers.resolve(a.dancer)
        assert(xf and Rig.matches(xf,a.rig.target),'Dancer unavailable')
        transforms[i],contexts[i]=xf,context
    end
    request.active_slot=nil
    local framing=s.formation
    if s.link_room or s.follow and s.follow.invite then framing=Link.position(s,transforms[1]) end
    if s.entry.pose then s.placement={x=0,y=0,z=0} end
    if previous then
        release_media(previous,true)
        retain_cast(s,previous)
        index,options=request.swap,request.options
        if request.edit then s.next_row=previous.next_row end
        if #actors>1 and (previous.placement or s.placement) then Formation.resize(s.formation,actors) end
    end
    if request.pose_tracks then
        if not Formation.slot(cast,cast.index) then cast.index=cast[1].seat end
        s.placement.pending=true
    end
    current=s
    s.studio,request.studio=request.studio,nil
    s.concert,request.concert=request.concert,nil
    if s.concert and not s.rig.monster then Concert.bind(s.concert,transforms[1],s) end
    if s.studio and s.studio.preview then
        local score=s.concert and s.concert.score
        s.studio.has_fx=score and (score.effect=='JadeTowel' or score.peak>0)
    end
    for i,a in ipairs(actors) do
        s.active_slot=i
        local xf=transforms[i]
        if not previous then
            if not a.dancer then
                s.has_hunter=true
                a.gear=Gear.bind(xf)
                if s.studio then a.stage_chains=StageChains.capture(xf,s.formation) end
            elseif s.studio and not a.dancer.virtual and not a.dancer.double and not a.rig.monster then
                -- Protect live NPC clothing without borrowing the hunter's floor plane.
                a.stage_chains=StageChains.capture(xf)
            end
            a.acquired=true
            if s.link_stage and s.link_seat then
                -- Link.position has placed this hunter in the group, once.
                a.pose_anchor=Q.vec(xf:call('get_Position'))
            elseif a.dancer or s.formation then
                Dancers.hold(a,xf,contexts[i],s.formation and s.formation.points[i])
            end
            if not a.rig.monster and not (a.dancer and a.dancer.double) then Rig.pause(a.rig,xf) end
        end
        if s.placement and a.rig.cog then a.pose_home=a.rig.cog.stage end
        if #actors>1 then
            a.pose_lift=request.pose_tracks and cast[i].y
            s.formation.points[i].pose_lift=a.pose_lift
        end
        local expression=request.expression
        if a.pose_entry then
            expression=a.options.expression and a.pose_entry.expression
            a.expression_status=expression and 'Starting' or (a.pose_entry.expression and 'Off' or 'No file')
        end
        local ok,track=pcall(function()
            if type(expression)=='string' then return Expression.open(json.load_file(expression)) end
            if expression and a.face_data then return Expression.open(a.face_data) end
        end)
        a.face_data=nil
        bind_face(a,xf,expression,ok,track)
        if not a.dancer and not a.expression and a.options.expression and Expression.available() then
            local eyes=Expression.open({tracks={}})
            Expression.supported(eyes)
            if eyes.gaze_keys then a.expression=eyes end
        end
        if a.expression or a.native_face then s.has_face=true end
    end
    s.active_slot=nil
    if not previous and s.formation and not s.formation.has_hunter then Dancers.hide_viewer(s,viewer) end
    -- A dark camp meter can blow out the sunlit set. Give the light and
    -- any optional song background a single exposure owner.
    if s.studio and not previous then Background.capture_exposure(s.studio.model,nil,s.studio.theme and 15.82 or s.studio.night and 14.35 or 14.75) end
    s.background_status=request.background_error
    if request.panel then
        local panel=request.panel
        request.panel=nil
        local ok,result=pcall(Background.bind,panel,s.studio)
        if ok then s.background=result;s.background_status='Loading'
        else
            s.background_status=tostring(result)
            Background.restore(panel)
        end
    end
    if request.camera or s.studio or (framing or s.follow) and request.options.camera then
        local ok,result=pcall(function()
            local camera=request.camera and (request.camera==true and raw.camera or json.load_file(request.camera))
            local group=framing
            if #actors==1 and camera and not s.link_seat then group=nil end
            if not camera and not group and s.follow then group=Formation.plan(Formation.new(),actors,transforms[1]) end
            local plan=Camera.bind(camera,transforms[1],s.plant and s.plant.ground or request.members[1].ground,s.clip,s.plant,group,request.camera_frames)
            if camera and not (s.link_room or s.follow) then
                local target=s.rig.target
                local model=target and target.model or 'Hunter'
                if not s.dancer then
                    local ok,part=pcall(Expression.model)
                    if ok and part then model=part end
                end
                Adjust.bind(plan,model,s.options.key)
            end
            if group then plan.yaw,plan.dance_origin=group.yaw,group.origin
            elseif s.stage then plan.yaw,plan.dance_origin,plan.surface=s.stage.yaw,s.stage.origin,s.stage.surface end
            if s.studio then
                plan.ground,plan.base_floor,plan.trace=nil,s.formation.origin.y,nil
                plan.anchor=s.formation.origin
                if not group and not s.rig.cat and not s.rig.monster then
                    plan.studio_height=math.max(.75,plan.height)
                    if s.studio.preview and s.entry.name:match('^Fortnite %- ') then
                        s.studio.preview.frame(s.studio,plan,camera)
                    end
                end
            end
            return plan
        end)
        if ok then
            local old=s.camera or s.locked_view
            if old and old.id==result.id and old.xf_id==result.xf_id and old.scene==result.scene then
                result.native,result.last,result.fixed=old.native,old.last,old.fixed
            end
            s.camera,s.locked_view=result,nil
            s.camera_status='Playing'
        elseif s.studio then error('Studio camera unavailable',0)
        else s.camera_status=tostring(result) end
    end
    if previous and s.camera and s.camera==previous.camera then
        if s.free_view then s.locked_view=s.camera else Camera.restore(s.camera) end
        s.camera=nil
    end
    s.started=os.clock()
    Clock.start(s,request.music,s.started)
    if request.edit then
        request.edit.slot.pose=request.edit.id
        s.started,s.time=previous.started,previous.time
    elseif not s.follow then Library.played(s.entry) end
    report(s,'Playing')
end

local function sample_face(s,time,now)
    time=Clip.cursor(s.clip,math.max(0,time+(s.motion_offset or 0)-s.options.expression_delay))
    if s.expression then
        Expression.apply(s.expression,time,now)
        s.expression_status='SKS '..s.expression.status
    end
    if s.native_face then
        local ok,err=pcall(NativeFace.apply,s.native_face,time,Expression.sample)
        if not ok then
            s.expression_status=tostring(err)
            if pcall(function() NativeFace.restore(s.native_face,Dancers.resolve(s.dancer,true)) end) then s.native_face=nil end
        end
    end
end

local function loading()
    local flow=sdk.get_managed_singleton('app.GameFlowManager')
    return flow and flow:call('get_Loading')==true
end

cancel_pending=function()
    if pending and Link and (pending.link_room or pending.follow) then Link.ended(pending) end
    if pending and pending.studio and not pending.swap then Virtual.destroy(pending.studio) end
    if pending and pending.concert then Virtual.destroy(pending.concert) end
    if pending and pending.panel then Background.release(pending.panel) end
    for _,m in ipairs(pending and not pending.swap and pending.members or {}) do
        if m.dancer and m.dancer.double then Double.destroy(m.dancer)
        elseif m.dancer and m.dancer.virtual then Virtual.destroy(m.dancer) end
    end
    pending=nil
end

local function drive(s,phase,shared,move)
    if phase=='UpdateConstraintsEnd' and not s.rig.cog then return end
    local transform,context=Dancers.resolve(s.dancer)
    assert(transform and transform:get_address()==s.rig.id,s.dancer and 'Dancer unavailable' or 'Hunter changed')
    if not Rig.matches(transform,s.rig.target) then
        finish('Skeleton changed')
        return
    end
    -- Slow frames can put the rendered follower well behind the pose prepared
    -- before UpdateMotion. Correct the visual sample without a second audio tick.
    local late=false
    if phase=='PrepareRendering' and s.follow and not s.held then
        local t=Sync.target(s.follow,s.follow.now())
        if t and math.abs(t-s.time)>.015 then s.time,late=t,true end
    end
    if phase=='UpdateMotion' or late then
        if s.stage_chains then StageChains.update(s.stage_chains,transform,s.dancer~=nil) end
        if s.dancer or s.stage then Dancers.watch(s,transform,context)
        elseif s.entry.pose or s.follow or s.link_room then
            local p=Q.vec(transform:call('get_Position'))
            s.pose_anchor=s.pose_anchor or p
            assert(not p or Q.distance(p,s.pose_anchor)<.2,'Hunter moved')
        end
        if s.reposition then
            local point=s.reposition
            Dancers.place(s,transform,point.origin,point.yaw)
            if move and s.rig.cog then s.pose_home=s.rig.cog.stage end
            s.reposition=nil
        end
        if move then Dancers.move_pose(s,transform,move.delta) end
        if s.end_rendered then
            release_media(s)
            if (not s.walk and not s.return_model) or s.walk_rendered then finish('Completed');return end
            local input=Input.poll()
            if input~=false then finish(input and ('Return interrupted ('..input..')') or 'Return input unavailable');return end
            -- BeginRendering captures the endpoint after this cycle's pre-LockScene.
            -- Keep that pose until the next terrain query can build the walk.
            if not s.walk then return end
            local actor=transform:call('get_Position')
            local anchor=s.walk.model.actor
            if (actor.x-anchor.x)^2+(actor.z-anchor.z)^2>.02^2 then finish('Return interrupted (Actor moved)');return end
            local now=os.clock()
            local elapsed=s.walk_elapsed and math.min(s.walk.duration,s.walk_elapsed+math.min(now-s.walk_clock,.05)) or 0
            local pose,position,index,swing=Walk.sample(s.walk,elapsed)
            if not pose then finish('Return interrupted ('..position..')');return end
            local changed=s.walk_step~=index
            s.walk_elapsed,s.walk_clock,s.walk_step,s.walk_swing=elapsed,now,index,swing
            s.pose,s.position=pose,position
            if changed then report(s,'Returning') end
        else
            local pose,offset,frame,world,f=Clip.sample(s.clip,s.time+(s.motion_offset or 0),s.rig.tracks or s.rig.channels,shared)
            if s.camera or s.entry.tracks or s.pose_entry then s.camera_offset=(s.formation or s.entry.tracks) and {x=offset.x,y=offset.y,z=offset.z} or offset end
            if s.rig.monster then
                s.pose,s.local_hip=Monster.pose(s.plant,pose,offset,frame,f)
                if s.virtual_face then
                    VirtualFace.apply(s.virtual_face,s.pose,math.max(0,s.time-s.options.expression_delay))
                end
                s.local_rotation,s.frame=s.pose.Hip,frame
                if s.secondary then Virtual.simulate(s,transform,Monster.render)
                elseif not s.dancer.virtual then Monster.display(s,transform,context,false) end
                s.updates=s.updates+1
                return
            end
            if s.stage then pose.COG=Q.mul(s.stage.turn,pose.COG) end
            if s.link_turn then pose.COG=Q.mul(s.link_turn,pose.COG) end
            if s.rig.cat then Cat.apply(s.plant,pose,offset,world,frame,f)
            elseif s.plant then
                s.plant.measure_slope=s.options.terrain and s.camera and s.camera.adjust
                    and not (s.studio or s.formation or s.entry.pose or s.free_view or s.camera.fixed
                        or s.camera.followers or s.camera.surface)
                Feet.apply(s.plant,pose,offset,world,frame,f)
            end
            if s.arms then
                local a=s.clip.frames[frame].arms
                local b=s.clip.frames[math.min(frame+1,#s.clip.frames)].arms
                Arms.apply(s.arms,pose,world,a,b,f)
            elseif s.paired_hands then
                FortniteHands.apply(s.paired_hands,pose,world)
            end
            if s.hands then s.contact,s.contact_label=Hands.apply(s.hands,pose,world,s.time) end
            if s.palms then s.proximity=Palms.apply(s.palms,pose,world,s.time,frame,f) end
            s.pose,s.position,s.frame=pose,Q.add(s.rig.hip,offset),frame
        end
        if late then s.render=s.render+1 else s.updates=s.updates+1 end
    elseif phase=='UpdateConstraintsEnd' then
        return Rig.hold_cog(s.rig,transform)
    elseif phase=='UpdateHavok' then
        s.havok=s.havok+1
    elseif phase=='PrepareRendering' then
        s.render=s.render+1
        if s.dancer and not s.dancer.double and s.rig.cog and s.rig.cog.stage then Dancers.stage_parts(s,transform,false) end
    end
    if s.rig.monster then
        if phase=='PrepareRendering' then
            if s.secondary then Rig.apply(s.rig,transform,s.pose,s.position,true)
            else Monster.render(s,transform) end
            if s.dancer.virtual then Virtual.draw(s.dancer,transform,s.render==1) end
        end
        return
    end
    if phase=='PrepareRendering' and not s.dancer and s.stage and not s.entry.pose and s.rig.cog.stage then
        -- The hunter root can settle vertically between acquisition and rendering.
        local cog=s.rig.cog
        cog.stage.y=cog.position.y+(s.stage.origin.y-transform:call('get_Position').y)/transform:call('get_Scale').y
    end
    Rig.apply(s.rig,transform,s.pose,s.position,phase=='PrepareRendering')
    if phase=='PrepareRendering' then
        Outfit(s,transform)
        if s.dancer and s.dancer.double then Double.show(s.dancer) end
        StageChains.align_floor(s.stage_chains,transform)
        Gear.draw(s.gear,transform,Controls.global.hide_equipment)
    end
    if phase=='UpdateMotion' and s.native_face and s.native_face.joints then
        NativeFace.pose(s.native_face,transform)
    end
end

-- Input arrives before UpdateMotion. The panel can also change a position
-- before LockScene. Resolve each edit once for both the rig and the lights.
local function update_placement(s)
    local move=s.placement
    if move.input_error then error(move.input_error,0) end
    if not move.changed then return end
    move.delta=Camera.pose_delta(move,s.camera)
    if s.formation then s.formation.pose_delta=move.delta end
    move.changed,move.pending=false,true
end

local function on_phase(phase)
    if phase=='UpdateMotion' and not (pending and pending.stop) and loading() then
        cancel_pending()
        queued=nil
        if current then finish('Scene loading') else status='Wait for the scene to load' end
        return
    end
    if phase=='UpdateMotion' and pending and pending.wait_doubles and not pending.stop then
        assert(Dancers.solo(),'Solo only')
        local viewer=assert(Rig.player(),'Hunter changed')
        local ready=true
        for i,m in ipairs(pending.members) do
            local row=m.dancer
            if row and row.double then
                pending.active_slot=i
                if not Double.advance(row,m.seat,viewer,Dancers.resolve) then ready=false end
            end
        end
        pending.active_slot=nil
        if ready then pending.wait_doubles=nil end
        return
    end
    if phase=='UpdateMotion' and pending and pending.measured and not pending.stop
        and pending.concert and not pending.concert.ready then
        -- Leave time for the current dancers when preloading particle meshes.
        local ok,ready=pcall(Virtual.effects_ready,pending.concert,pending.swap and 24)
        if not ok then status=failure(ready);cancel_pending()
        elseif ready then
            pending.concert.ready=true
            pending.measured=nil
        end
    elseif phase=='UpdateMotion' and pending and (pending.stop or pending.measured) then
        local request=pending
        if request.stop then
            cancel_pending()
            local returning=current and (current.return_model or current.walk)
            finish(returning and 'Return stopped' or 'Stopped')
            return
        end
        if request.link_stage then assert(Link.session==request.link_stage,'Room closed') end
        if request.studio and not request.studio.ready then
            assert(request.link_stage or Dancers.solo(),'Solo only')
            if Virtual.studio_ready(request.studio) then request.measured=nil end
            return
        end
        if request.loading_slot then
            local slot=request.loading_slot
            assert(Dancers.solo(),'Solo only')
            if not Virtual.ready(request.members[slot].dancer) then return end
            request.loading_slot=nil
            if #request.members>1 or request.studio then
                for i=slot+1,#request.members do
                    local row=request.members[i].dancer
                    if row and row.virtual then request.loading_slot=i;break end
                end
                -- Measure real actors only once all temporary meshes have settled.
                request.measured=nil
                return
            end
        end
        start(request)
        pending=nil
    end
    local s=current
    if not s or s.recovery then return end
    if phase=='UpdateMotion' and not s.end_rendered then
        if s.link_room and s.link_room~=Link.room then finish('Room closed');return end
        if s.link_stage and Link.session~=s.link_stage then finish('Room closed');return end
        local now=os.clock()
        local free=s.options.free_camera and (not s.options.camera or s.studio and s.options.fixed_camera) or false
        if s.free_active~=free then
            s.free_active=free
            s.free_view=free and {free=true} or nil
            PoseInput.stop()
            if free or s.placement or s.has_hunter then PoseInput.start(s.free_view or s.placement) end
        end
        if free then PoseInput.step(s.free_view,now) end
        if s.studio then
            if s.options.fixed_camera then
                local view=s.camera.fixed or {group=s.formation,zoom=1}
                s.camera.fixed=view
                if not free and (not s.placement or s.options.pose_orbit) then PoseInput.fixed_view(view,now) end
            else s.camera.fixed=nil end
        end
        if s.placement then
            if not free then PoseInput.step(s.placement,now,s.camera and not s.camera.fixed and s.options.pose_orbit) end
            update_placement(s)
        end
        local at=s.prepared_time or sample_time(s,now)
        if not at then finish('Leader stopped');return end
        s.time=at
        if s.clip.motion_loop then
            for _,a in ipairs(s.actors) do a.motion_offset=s.motion_offset end
        end
        if s.has_face and not s.prepared_time then
            for _,a in ipairs(s.actors) do sample_face(a,s.time,now) end
        end
        s.prepared_time=nil
    end
    local shared=s.formation and not s.independent and phase=='UpdateMotion' and {}
    local move=phase=='UpdateMotion' and s.placement and s.placement.pending and s.placement
    for i,a in ipairs(s.actors) do
        s.active_slot=i
        a.time=s.time
        drive(a,phase,shared,move)
        if current~=s or s.recovery then return end
    end
    if move then move.pending=false end
    s.active_slot=nil
end

local function observe()
    local s=current
    if not s or s.recovery or not s.pose or s.time<s.next_check then return end
    s.next_check=s.time+1
    local transform=Dancers.resolve(s.dancer)
    if not transform or transform:get_address()~=s.rig.id then return end
    for _,c in ipairs(s.rig.channels) do
        local j=transform:call('getJointByName',c.name)
        if j and j:get_address()==c.id then
            local q=Q.quat(j:call('get_LocalRotation'))
            if q then
                s.angle=math.max(s.angle,Q.angle(q,s.pose[c.name]))
                s.checks=s.checks+1
            end
            if c.name=='Hip' and s.position then
                s.distance=math.max(s.distance,Q.distance(j:call('get_LocalPosition'),s.position))
            elseif c.name=='COG' and c.position then
                s.cog_error=math.max(s.cog_error,Q.distance(j:call('get_LocalPosition'),c.stage or c.position))
            end
        end
    end
    report(s,s.held and 'Paused' or 'Playing')
end

refresh()
log.info('[WDS] Ready: '..#catalog..' dances')
-- Keep NPC contact volumes at their native location between render passes.
re.on_pre_application_entry('UpdateBehavior',function()
    if Link then Link.run(Link.restore) end
    local s=current
    if not s or s.recovery then return end
    local function restore_frame(s)
        if s.gear then Gear.restore(s.gear,Rig.player()) end
        if s.dancer and (s.dancer.virtual or s.dancer.double) or not (s.rig.monster or s.rig.cog and s.rig.cog.stage) then return end
        local xf,context=Dancers.resolve(s.dancer)
        if s.rig.monster then
            if xf then
                Monster.display(s,xf,context,true)
                Rig.restore(s.rig,xf)
            end
            return
        end
        if s.dancer and xf then Dancers.stage_parts(s,xf,true) end
        if xf and Rig.matches(xf,s.rig.target) then Rig.hold_cog(s.rig,xf) end
    end
    for _,a in ipairs(s.actors) do
        local ok,err=pcall(restore_frame,a)
        if not ok then finish(tostring(err));return end
    end
end)
re.on_pre_application_entry('UpdateMotion',function()
    if Link and Link.session then Link.run(Link.poll,catalog) end
    if Link and not Link.session and Link.preview_until then Link.run(Link.preview_pair) end
    local s=current
    if not s or s.recovery or s.end_rendered or not s.has_face or pending and pending.stop then return end
    local ok,err=pcall(function()
        if loading() then return end
        local now=os.clock()
        s.prepared_time=sample_time(s,now)
        if not s.prepared_time then finish('Leader stopped');return end
        for _,a in ipairs(s.actors) do
            a.motion_offset=s.motion_offset
            sample_face(a,s.prepared_time,now)
        end
    end)
    if not ok then finish('Expression: '..tostring(err)) end
end)
local function calibrate(request,step)
    for _,m in ipairs(request.members) do
        local clip=request.clips[m.track]
        if m.origin then
            m.plant=Feet.prepare(clip,m.ground.geometry,m.ground,m.origin,step)
        end
        if not clip.checked_contacts and clip.hand_geometry and not clip.hand_contacts and request.profile then
            clip.checked_contacts=true
            local ok,match=pcall(Hands.identify,clip,request.profile,step)
            if ok and match then clip.hand_contacts,clip.matched_contact=match,match.ranges[1].label end
        end
    end
    local m=request.members[1]
    local camera=request.camera==true and request.clips[1].source_data.camera
    if camera and not m.dancer then
        local ok,frames=pcall(Camera.prepare,camera,request.body,request.clips[m.track],m.plant,step)
        if ok then request.camera_frames=frames end
    end
end

local function finish_preparation(request,multi)
    if request.clips and not Cache.advance(request,function(step)calibrate(request,step)end) then return false end
    if request.swap and (request.opening or current.opening) then
        -- Sample the new floor in LockScene without moving the current cast until binding succeeds.
        local group=current.formation
        local ok,read=pcall(Terrain.ground_reader)
        request.formation=Formation.layout(cast,current.actors,group.origin,group.yaw,ok and read,request.opening)
    end
    if multi and not request.swap then bind_cast(request) end
    return true
end

local function prepare(request)
    local multi=#request.members>1 or request.studio
    if request.follow and not Sync.target(request.follow,request.follow.now()) then error('Leader stopped',0) end
    if request.link_room and request.link_room~=Link.room then error('Room closed',0) end
    if request.link_stage and request.link_stage~=Link.session then error('Room closed',0) end
    if request.work then return finish_preparation(request,multi) end
    if (request.swap or request.pose_tracks or Cache.managed(request.path)) and not read_clips(request) then return false end
    if multi then
        if request.studio and Link and Link.session and #request.members==1
            and not request.members[1].dancer and not request.entry.pose then
            request.link_stage=request.link_stage or Link.session
            assert(request.link_stage==Link.session,'Room closed')
        else assert(Dancers.solo(),'Solo only') end
        local viewer=Rig.player()
        assert(viewer and (not request.viewer or request.viewer==viewer:get_address()),'Hunter changed')
        if not request.viewer then
            request.viewer=viewer:get_address()
            for i,m in ipairs(request.members) do
                if not (m.dancer and m.dancer.virtual) then
                    request.active_slot=i
                    m.target=Rig.target(assert(Dancers.resolve(m.dancer),'Dancer unavailable'))
                end
            end
            request.active_slot=nil
        end
    end
    if request.entry.effects and not request.concert then
        request.concert={alternate=current and current.concert and not current.concert.alternate}
        Concert.prepare(request.concert,json.load_file(request.entry.effects),request.entry.effects)
        return
    end
    if request.studio and not request.studio.ready then
        local room=request.link_room or request.follow and request.follow.invite
        -- Free partners can join after the stage meshes have finished loading.
        local step_slots=request.link_stage and not room and (request.follow and 2 or Formation.limit)
        if request.studio.theme=='DanceStudio' then request.studio.preview=Formation.preview end
        Virtual.prepare_studio(request.studio,request.viewer,room and room.seats or request.members,step_slots)
        return
    end
    if request.loading_slot then
        assert(Dancers.solo(),'Solo only')
        Virtual.prepare(request.members[request.loading_slot].dancer,request.loading_slot)
        if multi then return end
    end
    if request.background then
        local ready,panel=pcall(function()
            local data=request.background==true and json.load_string(request.entry.import.background)
                or json.load_file(request.background)
            return Background.prepare(data)
        end)
        if ready then
            if current and current.background and current.background.object_name==panel.object_name then
                panel.object_name=panel.object_name..' B'
            end
            request.panel=panel
        else request.background_error=tostring(panel) end
    end
    for _,m in ipairs(not request.swap and request.members or {}) do
        local ok,ground=pcall(function()
            local row=m.dancer
            if row and row.virtual then return end
            local xf=Dancers.resolve(row)
            m.target=m.target or Rig.target(xf)
            if row and row.monster then return end
            if row and row.cat then return Cat.measure(xf) end
            local measured=Rig.measure_ground(xf,nil,m.target)
            -- Calibrate and play against the same plane, even if the hunter
            -- was standing on a slope when the stage was opened.
            if request.studio then
                for _,side in ipairs({'L','R'}) do
                    local ref=measured[side]
                    ref.floorFoot,ref.floorToe=0,0
                    if ref.sole then ref.rear,ref.front=0,0 end
                end
            end
            if request.clips then
                local cog=xf:call('getJointByName','COG')
                if cog then m.origin=cog:call('get_LocalPosition').y+xf:call('getJointByName','Hip'):call('get_LocalPosition').y end
            end
            if not row and #request.members==1 and not request.link_room and not request.follow then
                local valid,body=pcall(Camera.measure,xf)
                if valid then request.body=body end
            end
            if not multi then
                local captured,stance=pcall(Rig.return_stance,xf,Walk.bones)
                if captured and stance and (not row or stance.hip.y>=.75) then measured.return_stance=stance end
            end
            return measured
        end)
        if ok then m.ground=ground
        else log.info('[WDS] Grounding unavailable: '..tostring(ground)) end
    end
    if request.clips and request.clips[1].hand_geometry then
        local ok,profile=pcall(json.load_file,'WildsDanceStudio/known_contacts.json')
        if ok then request.profile=profile end
    end
    return finish_preparation(request,multi)
end

local function update_scene(s)
    if s.placement and s.placement.arrange then
        local ok,read=pcall(Terrain.ground_reader)
        Formation.arrange(s.formation,cast,ok and read)
        for i,a in ipairs(s.actors) do
            local point=s.formation.points[i]
            point.pose_lift,a.pose_lift=cast[i].y,cast[i].y
            if a.stage.origin~=point.origin or a.stage.yaw~=point.yaw then a.reposition=point end
        end
        s.placement.arrange,s.placement.pending=nil,true
    end
    if s.placement then update_placement(s) end
    if s.concert and not s.end_rendered then
        local anchor=s.stage or s.formation and s.formation.points[s.link_seat or 1]
        local actor
        if not anchor or s.concert.links then
            actor=assert(Dancers.resolve(s.dancer),'Dancer unavailable')
        end
        if not anchor then
            anchor={origin=Q.vec(actor:call('get_Position')),yaw=Q.quat(actor:call('get_Rotation'))}
        end
        local eye=s.camera and s.camera.last and s.camera.last.p
        if not eye then
            local camera=sdk.get_primary_camera()
            local go=camera and camera:call('get_GameObject')
            if go then eye=Q.vec(go:call('get_Transform'):call('get_Position')) end
        end
        Concert.draw(s.concert,anchor,s.time,s.score_loops or 0,s.options,eye,s.clip,actor)
    end
    if s.studio then return end
    for _,a in ipairs(s.actors) do
        local xf=a.plant and Dancers.resolve(a.dancer)
        if xf and xf:get_address()==a.rig.id then
            if a.rig.monster then Monster.measure(a)
            elseif a.return_model then
                local model=a.return_model
                a.return_model=nil
                local ok,plan,reason=pcall(Walk.prepare,model,a.plant.ground.read,a.plant.ground)
                if ok then a.walk=plan end
                if not ok or reason then log.info('[WDS] Return unavailable: '..tostring(reason or plan)) end
            elseif a.time<a.clip.duration then
                if a.rig.cat then Cat.measure(xf,a.plant.ground) else Rig.measure_ground(xf,a.plant.ground) end
            end
        end
    end
end

re.on_pre_application_entry('LockScene',function()
    Cache.tick()
    if Link and Link.session then
        local kind,value=Link.next_action(not current and not pending and not queued and not importing)
        if kind=='follow' then follow(value)
        elseif kind=='host' then
            pending=link_request(value.entry,value.stage)
            pending.link_room=value
        end
    end
    if (queued or pending and not pending.stop) and loading() then
        cancel_pending()
        queued=nil
        status='Wait for the scene to load'
        return
    end
    if queued and os.clock()>=queued.after then
        local next_song=queued
        queued=nil
        local ok,valid=pcall(function()
            if next_song.viewer then
                local viewer=Rig.player()
                if not viewer or viewer:get_address()~=next_song.viewer or not Dancers.solo() then return false end
            end
            for _,target in ipairs(next_song.targets) do
                if not (target.dancer and (target.dancer.virtual or target.dancer.double)) then
                    local actor=Dancers.resolve(target.dancer)
                    if not actor or not Rig.matches(actor,target.target) then return false end
                end
            end
            return Input.poll()==false
        end)
        if ok and valid then play(next_song.index) else status='Playlist stopped before next dance' end
    end
    if pending and not pending.stop and not pending.measured and not pending.wait_doubles then
        local ok,err=pcall(prepare,pending)
        if not ok then status=failure(err);cancel_pending()
        else pending.measured=err~=false end
    end
    if current and not current.recovery then
        local ok,err=pcall(update_scene,current)
        if not ok then finish('Ground sample failed: '..tostring(err));return end
    end
    local s=current
    if s and not s.recovery and s.pose and not s.camera and (s.placement or s.free_view or s.locked_view) then
        local ok,err=pcall(Camera.hold_view,s,s.placement and not s.options.pose_orbit)
        if not ok then finish(tostring(err));return end
    end
    if s and not s.recovery and s.pose and s.camera then
        local time=math.max(0,s.time-s.options.camera_delay)
        local offset=s.camera_offset
        if s.link_seat then
            s.camera.formation.points[s.link_seat].offset=s.camera_offset
        elseif s.independent then
            for i,p in ipairs(s.formation.points) do p.offset=s.actors[i].camera_offset end
        elseif s.formation and time~=s.time then offset=select(2,Clip.sample(s.clip,time,{})) end
        local ok,err=pcall(function()
            local actor=Dancers.resolve(s.dancer)
            assert(actor and actor:get_address()==s.rig.id,'Camera target changed')
            if Link and (Link.session or s.camera.followers) then Link.frame_followers(s,actor) end
            s.camera.terrain_shift=s.plant and s.plant.measure_slope and s.plant.terrain_shift or nil
            Camera.apply(s.camera,time,offset,s.options.height,s.options.distance,actor,s.options.avoid,
                s.free_view or s.placement,s.options)
            if s.studio then
                local time=s.time
                if s.link_stage then Link.prepare_floor() end
                local levels
                if s.studio.night and not s.studio.preview then
                    local audio=s.audio
                    if audio and audio.stream and audio.api.spectrum then
                        local delay=s.options.music_delay or 0
                        if s.outro then time=audio.seconds+delay end
                        levels=audio.api.spectrum(audio.stream,time-delay)
                    end
                    s.lighting=levels and 'Music spectrum' or 'Timed lights'
                end
                Virtual.show_studio(s.studio,s.camera.followers or s.formation,s.camera.last.p,s.camera_offset,time,levels,s.camera.last)
            end
        end)
        if not ok then
            if s.studio then finish(tostring(err));return end
            local restored=pcall(Camera.restore,s.camera)
            if restored then s.camera=nil end
            s.camera_status=tostring(err)
            if not restored then finish(s.camera_status) end
        end
    end
    if s and s.has_face and not s.recovery and s.pose then
        for _,a in ipairs(s.actors) do
            local face=a.expression
            if face and Eyes.follows(face) then
                local ok=pcall(function()
                    local xf=Dancers.resolve(a.dancer)
                    if not xf or xf:get_address()~=a.rig.id then face.gaze=nil;return end
                    Eyes.capture(face,xf,s.camera and s.camera.last,os.clock())
                end)
                if not ok then face.gaze=nil end
            elseif face then face.gaze=nil end
        end
    end
    if s and not s.recovery and s.pose and s.background then
        local ok,ready=pcall(function()
            if s.formation and (#s.actors>1 or s.camera and s.camera.formation) then
                return Background.apply(s.background,s.time,s.formation.backdrop or s.formation.origin)
            end
            local anchor=s.plant and s.plant.simple and s.plant.anchor or 'Hip'
            local actor=assert(Dancers.resolve(s.dancer)):call('getJointByName',anchor):call('get_Position')
            return Background.apply(s.background,s.time,Q.vec(actor))
        end)
        if ok then s.background_status=ready and 'Playing' or 'Loading'
        else
            s.background_status=tostring(ready)
            if pcall(Background.restore,s.background) then s.background=nil else finish(s.background_status) end
        end
    end
end)

local function cancel_playback()
    if pending then pending.stop=true;status='Stopped' else queued=nil;status='Playlist stopped' end
end

local function shortcut(key)
    if pending or queued then
        if key=='stop' then cancel_playback() end
    elseif not current then
        if key=='play' and entries[index] and #cast>0 and not importing
            and not (Link and (Link.room or Link.joined)) and not loading() and PoseInput.can_start() then
            web_language=Controls.global.language
            play(index)
        end
    elseif not current.recovery then
        if key=='stop' then pending={stop=true}
        elseif not current.end_rendered and not current.follow then
            if key=='pause' then current.paused=not current.paused
            elseif key=='next' and not current.link_room then skip(next_track(current,1)) end
        end
    end
end

for _,phase in ipairs({'UpdateMotion','UpdateConstraintsEnd','UpdateHavok','PrepareRendering'}) do
    re.on_application_entry(phase,function()
        if phase=='UpdateMotion' then Audio.poll_stop(os.clock());Panel.flush() end
        if phase=='UpdateMotion' and Controls.global.shortcuts then
            local ok,key=pcall(Controls.shortcut)
            if ok and key and Input.focused() then shortcut(key) end
        end
        if phase=='UpdateMotion' and importing and not current and not pending then poll_import() end
        if phase=='UpdateMotion' and not current and not pending then Dancers.update(loading) end
        if current or pending then
            local ok,err=pcall(on_phase,phase)
            if not ok then
                status=failure(err)
                log.error('[WDS] '..status)
                cancel_pending()
                finish(status)
            end
        end
        if Link and Link.session then
            if phase=='UpdateMotion' then Link.run(Link.publish,current)
            elseif phase=='PrepareRendering' then Link.run(Link.render) end
        end
        -- Hold through the short gap between songs, including a pending load.
        if not queued and not pending then present(current~=nil and not current.recovery) end
    end)
end
re.on_application_entry('BeginRendering',function()
    local s=current
    if not s or s.recovery then return end
    pcall(observe)
    if s.walk_elapsed then
        s.walk_rendered=s.walk_elapsed>=s.walk.duration
    elseif not s.follow and s.time>=s.last and not s.end_rendered and not s.held and not s.outro then
        if s.options.loop then s.restart=true;return end
        if pending then return end
        if same_scene(s) and not importing and not s.advance_attempted then
            local next_index=next_track(s)
            if next_index then
                s.advance_attempted=true
                play(next_index,true)
                return
            end
        end
        -- Only a natural local finish plays the sign's disappearance.
        -- Never hold a loop, a song change or a synchronized performance.
        local fx=s.concert
        if fx and fx.score.exitFrames and s.last==s.clip.duration and not s.link_stage and not s.link_room then
            if not fx.exitFrame then fx.exitFrame,fx.exitTime=1,0 end
            if fx.exitTime*30<fx.score.exitFrames then return end
        end
        s.end_rendered=true
        PoseInput.stop()
        if s.link_room or s.formation or not s.plant or s.rig.cat or s.rig.monster then return end
        local ok,model=pcall(function()
            local xf=Dancers.resolve(s.dancer)
            if xf and xf:get_address()==s.rig.id then
                return Rig.return_model(s.rig,xf,Walk.bones,s.plant.ground.return_stance)
            end
        end)
        if ok then s.return_model=model end
    end
end)
re.on_application_entry('LateUpdateBehavior',function()
    if not current or current.recovery or loading() then return end
    for _,a in ipairs(current.actors) do
        local row=a.dancer
        if row and row.double and not row.face_error then
            local ok,err=pcall(Double.flush,row)
            if not ok then row.face_error=true;log.error('[WDS] Stand-in: '..tostring(err)) end
        end
    end
end)
re.on_script_reset(function()
    cancel_pending()
    queued=nil
    present(false)
    if Link then Link.stop() end
    finish('Reset')
    Panel.flush(true)
end)
local function face_status(entry)
    if #cast==0 then return 'Choose next dancer' end
    local dancer=cast[1].dancer
    if not entry.expression then return 'No expression' end
    if #cast>1 then return 'Per dancer' end
    if dancer and (dancer.virtual or Controls.global.standins and dancer.kind=='Human NPC') then return 'Check face joints on Play' end
    if dancer and dancer.monster then return 'Monster face not mapped' end
    if dancer and dancer.cat and dancer.kind~='Palico' then return 'Felyne face not mapped' end
    if not face_refresh or os.clock()>=face_refresh then
        face_refresh=os.clock()+1
        local ok,ready=pcall(function()
            if dancer then
                local xf=Dancers.resolve(dancer)
                local api=dancer.kind=='Human NPC' and Expression.actor(xf)
                return api and #api.channels()>0 or NativeFace.available(xf,dancer.kind)
            end
            return Expression.available() or NativeFace.available(Rig.player())
        end)
        face_ready=ok and ready
    end
    if dancer and dancer.kind=='Palico' then return face_ready and 'Palico expression ready' or 'Palico face unavailable' end
    if dancer then return face_ready and 'NPC expression ready' or 'NPC face unavailable' end
    return face_ready and 'Expression track ready' or 'Expression backend unavailable'
end
local function panel_state()
    local entry=current and current.entry or entries[index]
    local selected=current and current.next_row and 0 or index
    if entry and not current and not pending and not importing and not entry.pose
        and not (Link and (Link.room or Link.joined)) then Cache.prefetch(entry.path) end
    if entry and not current and not pending then options=Controls.select(entry,options) end
    return {
        link=Link,catalog=catalog,poses=poses,
        pose_group=entry and entry.pose and #cast>1 and not importing and (not current or same_scene(current) and not current.recovery),
        current=current,pending=pending,queued=queued,entries=entries,names=names,options=options,
        index=selected,group=group,query=query,total=#catalog,importing=importing,errors=import_errors,dancer=cast[1] and cast[1].dancer,cast=cast,
        can_skip=#entries>(selected==0 and 0 or 1) and not (current and current.link_room),
        status=status,expression=entry and face_status(entry),
        audio_ready=rawget(_G,'wds_audio') or (entry and entry.music and Audio.available())
    }
end

local function dispatch(action,value,language)
    local entry=current and current.entry or entries[index]
    if not action then return end
    if action=='follow' then
        follow(value)
        if pending then web_language=language end
    elseif action=='Stop' or action=='Retry restore' then
        if pending then cancel_playback() else pending={stop=true} end
    elseif action=='cancel' then cancel_playback()
    elseif action=='Pause' or action=='Resume' then current.paused=not current.paused
    elseif action=='Next' or action=='Previous' then
        local step=action=='Next' and 1 or -1
        if current and current.link_room then status='Stop the room before changing songs'
        elseif current then skip(next_track(current,step)) else index=Library.next_index(index,#entries,Controls.global.order,step) end
    elseif action=='switch' then skip(value)
    elseif action=='seat_pose' then
        local slot=Formation.slot(cast,cast.index)
        local id=value~='' and value or nil
        if not slot or slot.pose==id or id and not pose_by_id[id] then return end
        if current then play(index,true,{slot=slot,id=id})
        else slot.pose=id end
    elseif action=='Play' then
        web_language=language
        play(index)
    elseif action=='dancer' or action=='hunter' then
        status=Formation.select(cast,action=='dancer' and value or nil) and 'Dancer selected' or 'Already in group'
        face_refresh=nil
    elseif action=='remove' then
        Formation.remove(cast)
        face_refresh=nil;status='Dancer removed'
    elseif action=='solo' then
        local slot=Formation.slot(cast,cast.index)
        local studio=cast.studio
        cast=Formation.new()
        cast.studio=studio
        cast.index,cast[1].seat=slot.seat,slot.seat
        cast[1].dancer,cast[1].angle=slot.dancer,slot.angle
        face_refresh=nil;status='Dancer selected'
    elseif action=='source' then group=value;filter()
    elseif action=='search' then query=value;filter()
    elseif action=='select' then index=value
    elseif action=='Favorite' or action=='Unfavorite' then
        Library.toggle('Favorites',entry)
        if group==5 then filter(true) end
    elseif action=='Add to playlist' or action=='Remove from playlist' then
        Library.toggle('Playlist',entry)
        if group==7 then filter(true) end
    elseif action=='up' or action=='down' then
        Library.move(entry,action=='up' and -1 or 1);filter(true)
    elseif action=='refresh' or action=='clean' then refresh(action=='clean') end
end

local function draw_panel()
    dispatch(Panel.draw(panel_state()))
end

if rawget(_G,'reff_native') then
    local ok,err=pcall(function()
        local web=require('WildsDanceStudio.reff_player')
        web.register(panel_state,dispatch)
    end)
    if not ok then log.error('[WDS] REFF: '..tostring(err)) end
end

if re.on_frame then
    local Widgets=require('WildsDanceStudio.player_widgets')
    re.on_frame(function()
        local s=current
        if s and s.started and not s.recovery then
            Widgets.now_playing(s.entry,os.clock()-s.started,s.formation and #s.formation.points or #s.actors,
                s.formation and s.formation.studio,web_language)
        end
    end)
end

re.on_draw_ui(function()
    imgui.push_id('WildsDanceStudio')
    if imgui.tree_node('Wilds Dance Studio') then
        local ok,err=pcall(draw_panel)
        imgui.tree_pop()
        if not ok then
            imgui.pop_id()
            error(err)
        end
    end
    imgui.pop_id()
end)

-- The optional observer needs the time of the pose just written, not a second clock.
return function()
    local s=current
    if s and s.pose and not s.recovery then
        return s.name,s.time,s.walk_elapsed and 'Return' or 'Dance',s.walk_elapsed,s.walk_step,s.walk_swing,
            s.walk_elapsed and 0 or s.contact,s.contact_label,s.audio and s.audio.seconds,s.audio_status,
            s.camera and s.camera.last,s.camera_status,s.expression_status,s.native_face,s.expression and s.expression.applied,
            s.audio and s.audio.stream,s.held,s.loops,s.proximity,s.actors
    end
end
