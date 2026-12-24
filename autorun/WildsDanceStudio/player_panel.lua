local W=require('WildsDanceStudio.player_widgets')
local Adjust=require('WildsDanceStudio.camera_adjust')
local C=require('WildsDanceStudio.playback_controls')
local Library=require('WildsDanceStudio.implementer_library')
local L=require('WildsDanceStudio.player_text')
local Dancers=require('WildsDanceStudio.dancers')
local Virtual=require('WildsDanceStudio.virtual_dancer')
local Formation=require('WildsDanceStudio.formation')
local M={}
local g=C.global
local version,author='v1.3.3','MK'
local credits={
    zh='版本：'..version..'  ·  作者：'..author,
    en='Version: '..version..'  ·  Author: '..author,
}
local tab,details,song_open,timing='Library',false,false,false
local notice,expires
local function notify(msg)
    notice,expires=msg,os.clock()+2.5
end

local function set(key,value,o)
    notify(C.set_global(key,value,o) and 'Saved' or 'Save failed')
end

local unsaved,deadline
function M.flush(force)
    if Adjust.flush(force)==false then notify('Save failed') end
    if unsaved and (force or os.clock()>=deadline) then
        local write=unsaved==g and C.save_global or C.save_song
        notify(write(unsaved) and 'Saved' or 'Save failed')
        unsaved=nil
    end
end

local function defer_save(values)
    if values~=unsaved then M.flush(true) end
    unsaved,deadline=values,os.clock()+.15
end

local function localized(items)
    if g.language=='en' then return items end
    local out={}
    for i,v in ipairs(items) do out[i]=L(v) end
    return out
end

local function heading(y,title,right)
    W.text(20,y,title,W.paper,19,W.width-210)
    W.text(W.width-184,y+3,right,W.muted,14,164,'right')
end

local solo_tabs={'Library','Dancers','Stage setup','Settings'}
local link_tabs={'Library','Dancers','Stage setup','Link','Settings'}
local function nav(playing,link)
    local w=W.width
    W.box(0,0,w,54,W.ink)
    W.logo(20,27)
    if w>=800 then W.text(59,15,L('Wilds Dance Studio'),W.paper,20,193)
    elseif w>=550 then W.text(59,15,'WDS',W.paper,20,65) end
    local tabs=link and link_tabs or solo_tabs
    local size=math.min(130,(w-(w>=800 and 326 or w>=550 and 198 or 114))/#tabs)
    for i,id in ipairs(tabs) do
        local label=playing and id=='Library' and L('Transport') or id=='Stage setup' and L('Stage')
        if W.tab(id,w-64-(#tabs+1-i)*size,5,size,tab==id,label) then tab=id end
    end
    local zh=g.language=='zh'
    if W.button('Language',w-56,11,44,32,nil,zh and 'EN' or '中') then set('language',zh and 'en' or 'zh') end
end

local function header(v,s,entry)
    local width=W.width
    if not entry then return 54 end
    W.sleeve(54,164,s and s.time*2 or -1.25)
    local max=width-(width>=490 and math.min(width*.40,340) or 100)-36
    local subtitle=L(Library.sources[entry.source])..'   /   '..string.format('%02d',v.index)..'  ·  '..#v.entries
    if s then
        local state=s.walk_elapsed and 'Returning' or (s.paused and 'Paused' or 'Playing')
        subtitle=L(state)..'    /    '..string.format('%.2fx',g.speed)
        if entry.pose then subtitle=L('Hold until stopped') end
        if s.walk_elapsed then subtitle=subtitle..'    '..s.walk_step..' / '..#s.walk.steps end
    end
    if not s and entry.pose then subtitle=subtitle..'    /    '..L('Hold until stopped') end
    if #v.cast>1 then subtitle=L(s and s.opening and 'Original choreography' or Formation.layouts[v.cast.layout])..'  × '..#v.cast..'    /    '..subtitle
    elseif v.dancer then subtitle=v.dancer.name..'    /    '..subtitle end
    local scene=v.cast.studio
    if s and s.link_room then scene=Formation.stages[s.link_room.stage] end
    if scene then subtitle=L(scene)..'    /    '..subtitle end
    W.text(20,73,subtitle,W.peach,15,max)
    W.text(19,97,entry.name:gsub('^%[VMD%] ',''),W.paper,W.compact and 25 or 32,max)
    local x,y=20,153
    local function control(id,size,kind)
        if W.button(id,x,y,size,42,kind) then v.action=id end
        x=x+size+8
    end
    if s and (s.end_rendered or s.recovery) then
        control(s.recovery and 'Retry restore' or 'Stop',154)
        return 218
    end
    if not s and v.importing and entry.import then
        W.text(x,y+11,L('Importing...'),W.muted)
        return 218
    end
    if s and entry.pose then
        control('Stop',128)
    elseif not s and #v.cast==0 then
        local size=W.compact and 102 or 132
        if W.button('Choose next dancer',x,y,size,42,'primaryLang') then tab='Dancers' end
        x=x+size+8
    else
        control(s and (s.paused and 'Resume' or 'Pause') or 'Play',W.compact and 102 or 132,'primary')
    end
    if v.can_skip then control('Previous',42,'icon');control('Next',42,'icon') end
    if s and not entry.pose then
        if width<690 then control('Stop',42,'icon') else control('Stop',96) end
    end
    if not v.importing then
        local fav=Library.index('Favorites',entry)
        local listed=Library.index('Playlist',entry)
        control(fav and 'Unfavorite' or 'Favorite',42,fav and 'selected' or 'icon')
        control(listed and 'Remove from playlist' or 'Add to playlist',42,listed and 'selected' or 'icon')
    end
    return 218
end

local function clock(t)
    return ('%02d:%02d'):format(math.floor(t/60),math.floor(t%60))
end
local function transport(s,y)
    local w=W.width
    W.box(0,y,w,52,W.ink)
    W.text(18,y+17,clock(s.time),W.peach,16)
    W.text(w-68,y+17,clock(s.last),W.muted,16)
    local pos,active=W.slider('Position (s)',80,y+10,w-160,s.seek or s.time,s.first,s.last,'%.3f')
    if pos~=(s.seek or s.time) then s.seek=pos end
    s.drag_until=active and os.clock()+.15 or nil
    return y+52
end

local advanced_lights=false
local function lighting(y)
    local w=W.width
    local stacked=w<600
    local col=(w-64)/3
    W.box(0,y,w,stacked and 162 or 112,W.slate)
    W.box(20,y,w-40,1,W.field)
    W.text(20,y+14,L('Stage lighting'),W.paper,18,w-186)
    if W.button('Reset lights',w-152,y+7,132,32) then C.reset_lights();defer_save(g) end
    local function level(i,label,key,angle)
        local range=C.lights[key]
        local x=stacked and 20 or 20+i%3*(col+12)
        local top=y+46+(stacked and 36*i or 64*(i//3))
        W.text(x,top+(stacked and 8 or 0),L(label),W.muted,15,stacked and 137 or col)
        local value=W.slider(label,stacked and 162 or x,top+(stacked and 0 or 22),
            stacked and w-182 or col,g[key],range[1],range[2],angle and '%.0f°' or '%.0f%%')
        value=math.floor(value+.5)
        if value~=g[key] then g[key]=value;defer_save(g) end
    end
    level(0,'Scene brightness','stage_brightness')
    level(1,'Effect brightness','effect_brightness')
    level(2,'Dancer light','dancer_light')
    y=y+(stacked and 162 or 112)
    W.box(0,y,w,44,W.slate)
    if W.button('Advanced lighting',20,y+2,w-40,34,nil,
        advanced_lights and L('Hide lighting controls') or L('Advanced lighting')) then
        advanced_lights=not advanced_lights
    end
    if advanced_lights then
        local height=stacked and 188 or 132
        W.box(0,y+44,w,height,W.slate)
        level(0,'Key light','key_light')
        level(1,'Fill light','fill_light')
        level(2,'Rim light','rim_light')
        level(3,'Key direction','key_angle',true)
        level(4,'Key elevation','key_height',true)
        y=y+height
    end
    if not W.dragging then M.flush(true) end
    return y+44
end

local function pose_position(s,y)
    local w,move=W.width,s.placement
    W.box(0,y,w,211,W.slate)
    W.text(20,y+13,L(#s.actors>1 and 'Move group' or 'Pose position'),W.paper,19,w-180)
    if W.button('Reset position',w-154,y+7,134,32) then
        move.x,move.y,move.z,move.changed=0,0,0,true
        move.dx,move.dz=nil,nil
    end
    local function axis(k,label,minus,plus)
        local key=k:lower()
        local step=w<500 and 54 or 68
        local x=w<500 and 85 or 125
        W.text(20,y+8,L(label),W.muted,15,x-24)
        local value=W.slider('Pose '..k,x+step+8,y,w-x-step*2-36,move[key],-3,3,'%.2f')
        if W.button('Pose '..minus,x,y,step,32,nil,L(minus)) then value=value-.01 end
        if W.button('Pose '..plus,w-20-step,y,step,32,nil,L(plus)) then value=value+.01 end
        if value~=move[key] then
            move[key]=math.max(-3,math.min(3,math.floor(value*100+.5)/100))
            move.changed=true
        end
        y=y+42
    end
    y=y+49
    axis('X','Side (m)','left','right')
    axis('Z','Depth (m)','farther','closer')
    axis('Y','Vertical (m)','down','up')
    local hint='Close REF · Move keys or left stick'
    if g.pose_orbit then
        hint=w<540 and 'Move: keys / LS · Look: mouse / RS'
            or 'Close REF · Move: keys / L stick · Look: mouse / R stick'
    end
    W.text(20,y+6,L(hint),W.muted,14,w-115)
    W.text(w-92,y+6,clock(s.time),W.muted,14,72,'right')
    return y+36
end

local function playlist_order(v,y,span)
    W.box(0,y,W.width,44,W.slate)
    if W.button('Move up',20,y,span/2-4,32) then v.action='up' end
    if W.button('Move down',24+span/2,y,span/2-4,32) then v.action='down' end
    return y+44
end

local function playback_order(x,y,width)
    local changed,mode=W.combo('Playback order',x,y,width,g.order,localized(Library.modes))
    if changed then set('order',mode) end
end

local function player(s,y)
    local w=W.width
    if s.entry.pose then
        if s.placement and not s.recovery then return pose_position(s,y) end
        W.box(0,y,w,64,W.slate)
        heading(y+20,L('Hold until stopped'),clock(s.time))
        return y+64
    end
    W.box(0,y,w,108,W.slate)
    local x=20
    local function step(id,t)
        local size=math.min(102,(w-72)/5)
        if W.button(id,x,y+14,size,32) then s.seek=math.max(s.first,math.min(s.last,s.time+t)) end
        x=x+size+8
    end
    step('-5 s',-5);step('+5 s',5)
    if W.button('Restart',x,y+14,math.min(102,(w-72)/5),32) then s.seek=s.first end
    x=x+math.min(102,(w-72)/5)+8
    if s.paused then step('-1 frame',-1/s.clip.fps);step('+1 frame',1/s.clip.fps) end
    local desc=('%s  %d / %d     %s  %d / %d'):format(L('Frame'),s.frame,#s.clip.frames,L('Bones'),s.rig.mapped,#s.clip.keys)
    if s.loops>0 then desc=desc..'     '..L('Loop')..'  '..s.loops end
    W.text(20,y+64,desc,W.muted,15,w-40)
    y=y+100
    if s.studio then y=lighting(y) end
    local function detail(label,value)
        if value then
            W.box(0,y,w,25,W.slate)
            W.text(20,y,L(label)..'    '..L(value),W.muted,15,w-40)
            y=y+25
        end
    end
    if s.entry.music then
        local audio=s.audio
        local label=L(s.outro and 'Music tail' or s.audio_status)
        if audio and audio.length then label=label..'   '..clock(audio.seconds)..' / '..clock(audio.length) end
        detail('Music',label)
    end
    if s.entry.camera or s.formation then detail('Camera',s.camera_status) end
    if s.entry.expression or s.virtual_face then detail('Expression',s.expression_status) end
    detail('Background',s.background_status)
    detail('Lights',s.lighting)
    detail('Contact',s.proximity)
    if s.hands then detail('Matched contact',s.matched_contact) end
    if s.camera and s.camera.tail and math.abs(s.camera.tail-s.duration)>1 then
        detail('Check camera version',clock(s.camera.tail)..' / '..clock(s.duration))
    end
    return y
end

local function shortcuts(y)
    local w=W.width
    local col=(w-128)/3
    W.box(0,y,w,212,W.slate)
    W.text(94,y+7,L('Keyboard'),W.muted,14,col*2)
    W.text(94+col*2,y+7,L('Controller'),W.muted,14,col+12)
    y=y+32
    for i,action in ipairs(C.actions) do
        W.text(24,y+8,L(({'Play','Pause','Stop','Next'})[i]),W.paper,15,68)
        for j,kind in ipairs({'mod','kbd','pad'}) do
            local k=kind..'_'..action
            local items=C.bindings[kind]
            local index
            for n,name in ipairs(items) do if name==g[k] then index=n;break end end
            local changed,value=W.combo(k,94+(j-1)*col,y,j==3 and col+14 or col-6,index,items)
            if changed then notify(C.rebind(k,items[value]) or 'Saved') end
        end
        y=y+44
    end
    return y+4
end

local fine_open,gaze_open,slope_open=false,false,false
local function sliders(y,fields,values,a)
    local columns=W.width>=500 and 2 or 1
    local width=(W.width-40-(columns-1)*16)/columns
    local height=math.ceil(#fields/columns)*62
    W.box(0,y,W.width,height,W.slate)
    for i,f in ipairs(fields) do
        local key,id=f[1],f[2]
        local range=C.tuning[key]
        local x=20+(i-1)%columns*(width+16)
        local top=y+math.floor((i-1)/columns)*62
        W.text(x,top,L(id),W.muted,15,width)
        local value=W.slider(id,x,top+22,width,values[key],f[3] or range[1],f[4] or range[2],
            a and key~='fov' and '%.1f' or '%.2f')
        if value~=values[key] then
            if a then Adjust.edit(a,key,value)
            else g[key]=value;defer_save(g) end
        end
    end
    return y+height
end

local function fine_camera(y,s)
    local w=W.width
    local col=(w-56)/2
    W.box(0,y,w,48,W.slate)
    if W.button('Camera fine-tuning',20,y+4,w-40,34,fine_open and 'primaryLang') then fine_open=not fine_open end
    y=y+48
    if not fine_open then return y end
    local a=Adjust.active(s)
    if not a then
        W.box(0,y,w,32,W.slate)
        W.text(24,y+3,L('Play with the song camera to adjust.'),W.peach,14,w-44)
        return y+32
    end
    W.box(0,y,w,130,W.slate)
    W.text(24,y+2,a.model..string.format('  ·  FOV %.1f°',a.raw),W.muted,14,col)
    W.text(36+col,y+2,L('Shot')..string.format(' %.3f s',a.at),W.peach,14,col,'right')
    if W.button('Whole song',20,y+25,col,33,not a.pin and 'primaryLang') then Adjust.edit(a,'whole') end
    if W.button('Pin current shot',36+col,y+25,col,33,a.pin and 'primaryLang') then Adjust.edit(a,'pin') end
    if W.switch('Apply edits',20,y+61,col,a.enabled) then Adjust.edit(a,'enabled',not a.enabled) end
    if W.button('Reset layer',36+col,y+64,col,32) then Adjust.edit(a,'reset') end
    local hint=a.pin and L('Pinned shot')..string.format(' %.3f s',a.pin) or L('All shots for this model')
    if a.pin and a.at~=a.pin then hint=hint..'   ·   '..L('Viewing another shot')
    elseif a.terrain then hint=hint..string.format('   ·   %s %+.1f cm',L('Terrain'),a.terrain*100) end
    W.text(24,y+103,hint,W.peach,14,w-44)
    return sliders(y+130,Adjust.fields,Adjust.view(a).values,a)
end

local function advanced(y)
    local w=W.width
    local col=(w-56)/2
    W.box(0,y,w,96,W.slate)
    W.box(20,y,w-40,1,W.field)
    W.text(24,y+15,L('Eye tracking'),W.paper,16,col)
    local changed,mode=W.combo('Eye tracking',36+col,y+9,col,g.gaze_mode,localized(C.gaze_modes))
    if changed then set('gaze_mode',mode) end
    if W.button('Eye and mouth settings',20,y+50,w-40,34,gaze_open and 'primaryLang') then gaze_open=not gaze_open end
    y=y+96
    if gaze_open then
        W.box(0,y,w,116,W.slate)
        W.text(24,y,L('Smart follows only without authored gaze.'),W.peach,14,w-44)
        if W.switch('Endfield eye poses',20,y+25,w-40,g.eye_poses) then set('eye_poses',not g.eye_poses) end
        if W.switch('Endfield vowels',20,y+65,w-40,g.ef_mouth) then set('ef_mouth',not g.ef_mouth) end
        y=y+116
        if g.gaze_mode~=1 then
            local fields={{'gaze_strength','Strength'},{'gaze_smooth','Smoothing (s)'},
                {'gaze_horizontal','Horizontal (deg)'},{'gaze_vertical','Vertical (deg)'},{'gaze_lids','Eyelids'}}
            if g.gaze_mode==3 then fields[#fields+1]={'gaze_blend','Follow weight'} end
            y=sliders(y,fields,g)
        end
    end
    W.box(0,y,w,50,W.slate)
    if W.switch('Slope correction',20,y,col,g.terrain) then set('terrain',not g.terrain) end
    if W.button('Slope settings',36+col,y+3,col,32,slope_open and 'primaryLang') then slope_open=not slope_open end
    y=y+50
    if slope_open then
        W.box(0,y,w,28,W.slate)
        W.text(24,y,L('Solo song camera at the original location.'),W.muted,14,w-44)
        y=sliders(y+28,{{'terrain_gain','Correction gain'},{'terrain_damping','Damping (s)'}},g)
    end
    return y
end

local function settings(y,s,o)
    local w=W.width
    local col=(w-56)/2
    local right=36+col
    W.box(0,y,w,524,W.slate)
    heading(y+19,L('All songs'),L('Saved automatically'))
    local zh=g.language=='zh'
    if W.button('Chinese',20,y+55,col,34,zh and 'primaryLang' or nil,(zh and '●  ' or '')..'简体中文') then set('language','zh') end
    if W.button('English',right,y+55,col,34,not zh and 'primaryLang' or nil,(not zh and '●  ' or '')..'English') then set('language','en') end
    local function switch(id,key,offset,x)
        if W.switch(id,x or 20,y+offset,x and col or w-40,g[key]) then set(key,not g[key],o) end
    end
    switch('Music','music',100,20)
    switch('Camera','camera',100,right)
    switch('Expression','expression',140,20)
    switch('Auto contacts','contacts',140,right)
    switch('Loop','loop',180,20)
    local i=4
    for k,n in ipairs(C.speeds) do if n==g.speed then i=k end end
    W.text(right+6,y+191,L('Speed'),W.paper,16,col-102)
    local width=math.min(116,col-78)
    local changed,next_rate=W.combo('Speed',right+col-width-6,y+183,width,i,C.rates)
    if changed then set('speed',C.speeds[next_rate]) end
    switch('Use one volume for all songs','shared_volume',220)
    y=y+40
    W.box(20,y+229,w-40,1,W.field)
    switch('Hide UI during dances','hide_ui',237)
    switch('Hide UI during poses','hide_pose_ui',277)
    switch('Rotate camera during poses','pose_orbit',317)
    switch('Hide weapons during playback','hide_equipment',357)
    switch('Free camera','free_camera',397)
    local row=y+437
    if g.free_camera then
        W.box(0,row,w,56,W.slate)
        W.text(24,row+4,L('Turn off Camera or enable Fixed camera'),W.peach,14,w-44)
        W.text(24,row+27,L('Move keys / left stick · Mouse / right stick to look'),W.muted,14,w-44)
        row=row+56
    end
    switch('Playback shortcuts','shortcuts',row-y)
    row=row+44
    if g.shortcuts then row=shortcuts(row) end
    row=advanced(row)
    if s then
        W.box(0,row,w,30,W.slate)
        W.text(24,row,L('Track switches take effect on next play.'),W.peach,14,w-44)
        row=row+25
    end
    return row+8
end

local function group_camera(o,y)
    local w=W.width
    local col=(w-56)/2
    W.box(0,y,w,44,W.slate)
    W.text(20,y+8,L('Group camera mode'),W.paper,15,col)
    local edit,k=W.combo('Group camera',36+col,y,col,o.original_camera and 1 or 2,localized({'Original camera','Frame group'}))
    if edit then o.original_camera=k==1;defer_save(o) end
    return y+44
end

local function song(o,entry,s,y,multi)
    if not entry or (entry.pose and not entry.camera and not multi) then return y end
    if W.song_header(y,song_open) then song_open=not song_open end
    y=y+48
    if not song_open then return y end
    local w=W.width
    W.box(0,y,w,12,W.slate)
    y=y+12
    local col=(w-56)/2
    local right=36+col
    local function change(key,value)
        if o[key]~=value then o[key]=value;o.dirty=true end
    end
    local function switch(id,key,x)
        if W.switch(id,x,y,col,o[key]) then change(key,not o[key]) end
    end
    local function slider(id,key,x,width,a,b,format)
        W.text(x,y,L(id),W.muted,15,width)
        local value=W.slider(id,x,y+22,width,o[key],a,b,format)
        change(key,value)
    end
    if not entry.pose then
        W.box(0,y,w,70,W.slate)
        local source=C.volume_source(o)
        W.text(20,y,L(g.shared_volume and 'Global volume (%)' or 'Volume (%)'),W.muted,15,w-40)
        local value=W.slider('Volume (%)',20,y+22,w-40,source.volume,0,100,'%.0f%%')
        if value~=source.volume then source.volume=value;defer_save(source) end
        y=y+65
    end
    if entry.camera or multi then
        W.box(0,y,w,116,W.slate)
        slider('Camera height (m)','height',20,col,-.8,1.2,'%.2f')
        slider('Camera distance (x)','distance',right,col,.65,1.8,'%.2f')
        y=y+62
        switch('Camera collision','avoid',20)
        if W.button('Reset camera adjustments',right,y+3,col,32) then change('height',0);change('distance',1) end
        y=y+44
        if s and s.opening and Adjust.active(s) then y=group_camera(o,y) end
        if entry.camera then y=fine_camera(y,s) end
    end
    if entry.pose then
        if o.dirty then defer_save(o);o.dirty=nil end
        W.box(0,y,w,44,W.slate)
        W.text(20,y+12,L('Hold until stopped'),W.peach,16,w-40)
        return y+44
    end
    if not s then
        W.box(0,y,w,50,W.slate)
        switch('Keep pitch','pitch',20)
        switch('Music outro','outro',right)
        y=y+42
        if entry.background then
            W.box(0,y,w,48,W.slate)
            switch('Background','background',20)
            y=y+42
        end
    end
    W.box(0,y,w,52,W.slate)
    if W.button(timing and 'Hide timing' or 'Timing and range',20,y+4,w-40,34) then timing=not timing end
    y=y+50
    if timing then
        local max=s and s.duration or math.max(600,o.first,o.last)
        W.box(0,y,w,72,W.slate)
        W.text(20,y,L('Start (s)'),W.muted)
        W.text(right,y,L('End (s)'),W.muted)
        local first=W.slider('Start (s)',20,y+23,col,o.first,0,max,'%.3f')
        local last=W.slider('End (s)',right,y+23,col,o.last,0,max,'%.3f')
        y=y+67
        if s then
            W.box(0,y,w,45,W.slate)
            if W.button('Set start here',20,y,col,32) then first=s.time end
            if W.button('Set end here',right,y,col,32) then last=s.time end
            y=y+42
        end
        local stacked=w<560
        W.box(0,y,w,stacked and 278 or 151,W.slate)
        W.text(20,y,L('End 0 plays to the end. Positive delays start later.'),W.muted,14,w-40)
        y=y+28
        local third=stacked and w-40 or (w-64)/3
        for i,label in ipairs({'Music','Camera','Expression'}) do
            if stacked and i>1 then y=y+64 end
            slider(label..' delay (s)',label:lower()..'_delay',stacked and 20 or 20+(i-1)*(third+12),third,-30,30,'%.3f')
        end
        y=y+68
        if W.button('Reset timing',20,y,w-40,32) then
            first,last=0,0
            change('music_delay',0);change('camera_delay',0);change('expression_delay',0)
        end
        if first~=o.first or last~=o.last then
            if C.set_range(o,s,first,last) then o.dirty=true else notify('Start must be before end') end
        end
        y=y+44
    end
    if o.dirty then
        defer_save(o)
        o.dirty=nil
    end
    if not W.dragging then M.flush(true) end
    return y
end
local function cache_button(v,y)
    local api=rawget(_G,'wds_import')
    if v.group<=4 and not v.importing and api and api.canClean then
        W.box(0,y,W.width,49,W.slate)
        if W.button('Clean unused cache',20,y+7,W.width-40,33) then v.action='clean' end
        y=y+49
    end
    return y
end

local function track_picker(v,entry,y)
    local w=W.width
    local col=math.min(210,(w-40)*.34)
    local refresh=W.compact and 78 or 102
    W.box(0,y,w,142,W.slate)
    W.text(20,y+9,L('Source'),W.muted,14)
    W.text(32+col,y+9,L('Search'),W.muted,14)
    local changed,value=W.combo('Source',20,y+30,col,v.group,localized(Library.sources))
    if changed then v.action='source';v.value=value end
    local edited,query=W.search(32+col,y+30,w-col-52-(v.current and 0 or refresh+12),v.query)
    if edited then v.action='search';v.value=query end
    if not v.current and not v.importing and W.button('Refresh',w-refresh-20,y+30,refresh,32) then v.action='refresh' end
    local span=w-col-52
    W.text(20,y+78,L('Dance'),W.muted,14)
    if entry and entry.import and v.index>0 then
        local offset=g.language=='zh' and 86 or 60
        W.text(20+offset,y+78,L(entry.import.cached and 'Cached' or 'Imported'),W.peach,14,span-offset)
    end
    W.text(32+span,y+78,L('Playback order'),W.muted,14,col)
    if #v.entries>0 then
        -- REF treats index zero as the first row. Keep that row selectable after filtering.
        local offset=v.index==0 and 1 or 0
        local items=offset==1 and table.move(v.names,1,#v.names,2,{L('Choose')..'…'}) or v.names
        local selected,i=W.combo('Dance',20,y+99,span,v.index+offset,items)
        if selected and i>offset then v.action=v.current and 'switch' or 'select';v.value=i-offset end
    else
        W.text(20,y+108,L(v.total==0 and 'Add actions to Songs and refresh' or 'No matching dances'),W.muted,15,span)
    end
    playback_order(32+span,y+99,col)
    return y+142,span
end

local function choreography(v,entry,y)
    local w,o,n=W.width,v.options,#entry.tracks
    local col=(w-56)/2
    W.box(0,y,w,78,W.slate)
    W.text(20,y+10,L('Motion tracks')..' × '..n,W.peach,15,col)
    local changed,i=W.combo('Track mode',36+col,y+3,col,o.choreography,localized(C.choreography))
    if changed then o.choreography=i;defer_save(o) end
    local distinct=Formation.distinct(v.cast,n)
    local hint
    if o.choreography<=2 and not distinct then hint=L('Repeated tracks use the preset')
    elseif #v.cast<n and o.choreography~=4 then hint=L('Add dancers for all tracks') end
    local names={}
    for j,slot in ipairs(v.cast) do
        local track=entry.tracks[o.choreography==4 and 1 or (slot.seat-1)%n+1]
        names[j]=slot.seat..' / '..(track.file or track.path)
    end
    W.text(20,y+46,hint or table.concat(names,'     '),W.muted,14,w-40)
    y=y+78
    if entry.camera and o.choreography<=2 and distinct and #v.cast>1 then
        y=group_camera(o,y)
    end
    return y
end

local function library(v,entry,y)
    local w,small,pose=W.width,W.compact,entry and entry.pose
    local span
    y,span=track_picker(v,entry,y)
    if not entry then return cache_button(v,y) end
    if entry.tracks then y=choreography(v,entry,y) end
    if v.group==7 then y=playlist_order(v,y,span) end
    W.box(0,y,w,54,W.slate)
    local x=20
    local function tag(label,available,enabled)
        local c=available and (enabled and W.peach or W.muted) or W.line
        W.box(x,y+22,7,7,c,4)
        W.text(x+14,y+18,L(label),available and W.paper or W.muted,14)
        x=x+(g.language=='zh' and 68 or (label=='Expression' and 112 or 85))
    end
    if not pose then tag('Music',entry.music,g.music) end
    tag('Camera',entry.camera or #v.cast>1 or v.cast.studio,g.camera or v.cast.studio)
    if not pose then tag('Expression',entry.expression,g.expression) end
    if entry.background and not small then tag('Background',true,v.options.background) end
    local more=details and 'Hide details' or 'Track details'
    if x+140>w then
        W.box(0,y+54,w,44,W.slate)
        y=y+42
    end
    if W.button(more,w-150,y+9,130,32) then details=not details end
    y=y+54
    if details then
        local function row(label,value)
            if type(value)~='string' then return end
            W.box(0,y,w,26,W.slate)
            W.text(20,y+4,L(label),W.muted,14,110)
            W.text(135,y+4,value,W.paper,14,w-155)
            y=y+26
        end
        if entry.credits then
            for _,line in ipairs(W.credit_lines(entry.credits,w-155)) do row(line.label,line.value) end
            W.box(20,y-1,w-40,1,W.line)
        end
        local unity=entry.import and entry.source~=2
        if not entry.import then row('Motion',entry.path) end
        row('Music',entry.music)
        local camera=unity and entry.camera and 'camera.json' or entry.camera or #v.cast>1 and L('Group camera')
        if g.free_camera and (not g.camera or v.cast.studio and g.fixed_camera) then camera=L('Free camera')
        elseif v.cast.studio then
            if g.fixed_camera then camera=L('Fixed camera')
            elseif not (entry.camera and g.camera) then camera=L('Auto framing') end
        end
        row('Camera',camera)
        row('Expression',unity and entry.expression and 'expression.json' or entry.expression)
        row('Background',unity and entry.background and 'background.json' or entry.background)
        if entry.import then
            row('Reference',L(entry.import.reference))
            if entry.tracks then
                for i,t in ipairs(entry.tracks) do row(L('Seat')..' '..i,t.file) end
            else row('Motion',entry.import.motion) end
            row('Camera',entry.import.cameraFile)
        end
        if entry.music and not v.audio_ready then row('Music',L('REFAudio unavailable')) end
        if entry.expression then row('Expression',L(v.expression)) end
        y=cache_button(v,y)
    end
    return y
end

local category,radius,search,page=1,4,'',1
local group,query=1,''
local groups={'All','Large monster','Small monster','Wildlife','Fish'}
local radii={5,10,20,30,50,100,math.huge}
local adjust,previous=false,nil

local function pose_picker(v,slot,y)
    local items,index={L('Follow library')},1
    for i,entry in ipairs(v.poses) do
        items[i+1]=entry.name
        if Library.key(entry)==slot.pose then index=i+1 end
    end
    W.box(0,y,W.width,44,W.slate)
    W.text(20,y+8,L('Seat pose'),W.muted,15,95)
    local picked,n=W.combo('Seat pose',118,y,W.width-138,index,items)
    if picked then v.action,v.value='seat_pose',n==1 and '' or Library.key(v.poses[n-1]) end
    return y+44
end

local function lineup(v,y)
    local w,cast=W.width,v.cast
    local live=v.current
    W.box(0,y,w,54,W.slate)
    W.text(20,y+16,L('Lineup')..'   '..#cast..' / '..Formation.limit,W.paper,19,w-170)
    if live then
        W.text(w-210,y+17,L('Stop to change dancers'),W.muted,14,190,'right')
    elseif Formation.slot(cast,cast.index) then
        if W.button('Remove dancer',w-164,y+9,144,34) then v.action='remove' end
    elseif previous and W.button('Cancel add',w-148,y+9,128,34) then
        cast.index,previous=previous,nil
    end
    y=y+54
    local cols=W.compact and 2 or 3
    local width=(w-40+8)/cols
    local count=live and #cast or Formation.limit
    for j=1,count do
        local i=live and cast[j].seat or j
        local col=(j-1)%cols
        if col==0 then W.box(0,y,w,50,W.slate) end
        local slot=Formation.slot(cast,i)
        local name=slot and (slot.dancer and slot.dancer.name or L('Hunter'))
        if W.seat(i,20+col*width,y,width-8,name,i==cast.index) then
            if Formation.slot(cast,cast.index) then previous=cast.index end
            cast.index=i
        end
        if col==cols-1 or j==count then y=y+50 end
    end
    local slot=Formation.slot(cast,cast.index)
    if slot then previous=nil end
    local entry=not live and v.entries[v.index]
    local original=false
    if entry and entry.tracks then
        y=choreography(v,entry,y)
        original=v.options.choreography==2 and Formation.distinct(cast,#entry.tracks)
    end
    if #cast>1 and original then
        if slot and W.button('Solo',w-164,y,144,32) then v.action='solo' end
        y=y+40
    elseif #cast>1 then
        W.box(0,y,w,44,W.slate)
        local controls=(W.compact or live) and 0 or v.pose_group and 152 or 284
        local col=math.min(150,(w-controls)*.34)
        if live then W.text(20,y+8,L(Formation.layouts[cast.layout]),W.paper,15,col)
        else
            local picked,n=W.combo('Formation',20,y,col,cast.layout,localized(Formation.layouts))
            if picked then cast.layout=n end
        end
        W.text(32+col,y+8,L('Spacing'),W.muted,14,60)
        local spacing=W.slider('Spacing',94+col,y,w-controls-114-col,cast.spacing,.6,2.5,'%.2fx')
        if live and spacing~=cast.spacing then live.placement.arrange=true end
        cast.spacing=spacing
        if W.compact and slot and not live then
            y=y+44
            W.box(0,y,w,44,W.slate)
        end
        if slot and not live then
            local x=W.compact and 20 or w-292
            local size=(w-x-54)/2
            if not v.pose_group and W.button('Adjust',x,y,size,32,nil,L(adjust and 'Close offsets' or 'Adjust')) then adjust=not adjust end
            if W.button('Solo',x+size+8,y,size+26,32) then v.action='solo' end
        end
        y=y+44
    end
    if v.pose_group and slot then y=pose_picker(v,slot,y) end
    if not original and (adjust or v.pose_group) and #cast>1 and slot then
        local function axis(key,label,limit)
            W.box(0,y,w,42,W.slate)
            W.text(20,y+8,L(label),W.muted,15,95)
            local value=W.slider(label,118,y,w-138,slot[key] or 0,-limit,limit,key=='angle' and '%.0f°' or '%.2f')
            if live and value~=(slot[key] or 0) then live.placement.arrange=true end
            slot[key]=value
            y=y+42
        end
        axis('angle','Facing',180)
        axis('x','Side (m)',12)
        axis('z','Depth (m)',12)
        if v.pose_group then axis('y','Height (m)',3) end
        W.box(0,y,w,42,W.slate)
        if W.button('Reset slot',w-128,y,108,32) then
            slot.x,slot.y,slot.z,slot.angle=nil,nil,nil,nil
            if live then live.placement.arrange=true end
        end
        y=y+42
    end
    return y
end

local function catalog(v,y)
    local w,cast=W.width,v.cast
    local col=math.min(152,(w-140)*.32)
    W.box(0,y,w,W.compact and 100 or 56,W.slate)
    W.box(20,y,w-40,1,W.line)
    W.text(20,y+18,L('Summon'),W.paper,17,88)
    local changed,i=W.combo('Model category',116,y+12,col,group,localized(groups))
    if changed then group=i end
    local width=W.compact and w-146-col or math.min(190,(w-146-col)*.38)
    local edited,value=W.search(126+col,y+12,width,query,'Search by name or ID','Model search')
    if edited then query=value end
    local rows=Virtual.filter(groups[group],query)
    local prompt=L('Choose for seat')..' '..cast.index
    local labels={#rows==0 and L('No matching model') or prompt}
    for j,row in ipairs(rows) do
        local label=('%03d   %s   /   %s'):format(row.id,row.name,row.code)
        if row.addon then label=label..'   ·   '..L('Add-on') end
        if row.reason then label=L(row.reason)..'   ·   '..label
        elseif row.family then label=label..'   ·   '..L(row.family)
        else label=label..'   ·   '..L('Simple')..L(row.motion) end
        labels[j+1]=label
    end
    local x=W.compact and 20 or 136+col+width
    if W.compact then y=y+44 end
    local picked,n=W.combo('Catalog',x,y+12,w-x-20,1,labels)
    local row=picked and rows[n-1]
    if row then
        if row.reason then notify(row.reason)
        else v.action,v.value='dancer',Virtual.selection(row,row.name..L(' (virtual)')) end
    end
    return y+56
end

local function nearby(v,y,selected)
    local w,cast=W.width,v.cast
    local col=math.min(152,(w-140)*.55)
    W.box(0,y,w,W.compact and 100 or 56,W.slate)
    W.box(20,y,w-40,1,W.line)
    W.text(20,y+18,L('Nearby'),W.paper,17,88)
    local changed,next_kind=W.combo('Category',116,y+12,col,category,localized(Dancers.kinds))
    if changed then category,page=next_kind,1 end
    local distance=W.compact and w-146-col or 102
    local resized,next_radius=W.combo('Radius',126+col,y+12,distance,radius,{'5 m','10 m','20 m','30 m','50 m','100 m',L('All')})
    if resized then radius,page=next_radius,1 end
    local x=W.compact and 20 or 136+col+distance
    if W.compact then y=y+44 end
    local edited,value=W.search(x,y+12,w-x-110,search,'Search by name or ID','Nearby search')
    if edited then search,page=value,1 end
    Dancers.request(W.button('Refresh',w-100,y+12,80,32))
    y=y+56
    W.box(0,y,w,46,W.slate)
    if W.switch('NPC stand-ins (experimental)',20,y,w-40,g.standins) then
        set('standins',not g.standins)
        Dancers.request(true)
    end
    y=y+46
    local rows=Dancers.filter(Dancers.rows or {},Dancers.kinds[category],radii[radius],search)
    local pages=math.max(1,math.ceil(#rows/5))
    page=math.min(page,pages)
    if #rows==0 then
        W.box(0,y,w,54,W.slate)
        W.text(20,y+14,L(Dancers.error or (Dancers.rows and 'No dancers nearby' or 'Scanning...')),W.muted)
        return y+54
    end
    for i=(page-1)*5+1,math.min(page*5,#rows) do
        local row=rows[i]
        local used=Formation.occupied(cast,row.kind~='Hunter' and row or nil)
        local active=used==cast.index and (row.kind=='Hunter' or selected and row.context==selected.context and row.unique==selected.unique)
        local taken=used and used~=cast.index
        W.box(0,y,w,54,W.slate)
        W.box(20,y,w-40,1,W.field)
        if active then W.box(8,y+9,3,36,W.peach) end
        W.text(20,y+7,row.name,active and W.peach or W.paper,17,w-226)
        local sub=L(row.kind)
        if row.family then sub=sub..'   ·   '..L(row.family) end
        if row.low then sub=sub..'   ·   '..L('Low stance') end
        if row.name~=row.code and row.kind~='Hunter' and row.kind~='Palico' then sub=sub..'   /   '..row.code end
        W.text(20,y+31,sub,row.low and W.peach or W.muted,13,w-156)
        W.text(w-216,y+9,('%.1f m'):format(row.distance),W.muted,15,76,'right')
        local reason=Dancers.reason(row,C.global.standins)
        if active or taken or reason then
            W.text(w-136,y+18,taken and L('In group')..' '..used or L(reason or 'Selected'),active and W.peach or W.muted,14,116,'right')
        elseif W.button('Choose '..row.code,w-118,y+10,98,34,nil,L(Formation.slot(cast,cast.index) and 'Replace' or 'Add')..' '..cast.index) then
            v.action=row.kind=='Hunter' and 'hunter' or 'dancer'
            v.value=row
        end
        y=y+54
    end
    W.box(0,y,w,50,W.slate)
    if page>1 and W.button('Previous page',20,y+6,96,32) then page=page-1 end
    if page<pages and W.button('Next page',w-116,y+6,96,32) then page=page+1 end
    if pages>1 then
        local labels={}
        for i=1,pages do labels[i]=i..' / '..pages end
        local picked,n=W.combo('Page',w/2-52,y+6,104,page,labels)
        if picked then page=n end
    end
    return y+50
end

local stages=Formation.stages
M.themes={Sakura='Veranda',Jade='Festival',Eclipse='Dock',Rooftop='Rooftop',Garden='Garden',
    Dollhouse='Dollhouse',['Pumpkin Castle']='Castle',['Sunset Studio']='Sundown',['Moonlit Garden']='Moonlit',
    ['Dark stage']='DanceStudio',['Blue preview']='DanceStudio'}
local descriptions={'Original location','Soft shadows and neutral light','Mirror floor and music spectrum',
    'Cherry boughs above a moonlit lake','Lantern festival above the city','Orbital dock and a rising planet',
    'Cafe lights above the city skyline','Sunset through the conservatory arches',
    'A lavender dollhouse with soft lights','Floating pumpkins and a moonlit iron gate',
    'Sunset clouds and suspended lights','White roses and moonlight on wet stone',
    'Cyan ring and a fading grid','Blue backdrop with a soft central glow'}
M.descriptions=descriptions
local function stage(v,y)
    local w,cast=W.width,v.cast
    local i=1
    for j,id in ipairs(stages) do if id==cast.studio then i=j end end
    W.box(0,y,w,119,W.slate)
    if v.current then
        heading(y+18,L(stages[i]),L('Stop to change stage'))
    else
        W.text(20,y+20,L('Stage preview'),W.paper,17,w*.4)
        local changed,choice=W.combo('Stage',w*.42,y+11,w*.58-20,i,localized(stages))
        if changed then i=choice;cast.studio=choice>1 and stages[choice] or nil end
    end
    W.text(20,y+57,L(descriptions[i]),W.peach,16,w-40)
    if cast.studio then
        W.box(0,y+80,w,84,W.slate)
        if W.switch('Fixed camera',20,y+80,w-40,g.fixed_camera) then set('fixed_camera',not g.fixed_camera) end
        local free=g.free_camera and (not g.camera or g.fixed_camera)
        local hint=free and 'Move keys / left stick · Mouse / right stick to look'
            or g.fixed_camera and 'Mouse or right stick to orbit · Scroll to zoom' or 'Studio camera'
        W.text(20,y+128,L(hint),W.muted,14,w-40)
        y=y+45
    end
    y=y+119
    if i>1 then y=lighting(y) end
    return y
end

local function dancers(v,y)
    local w,cast=W.width,v.cast
    if v.current then
        if v.pose_group then y=lineup(v,y) end
        if v.current.studio then y=lighting(y) end
        if v.pose_group then return y end
        W.box(0,y,w,54+32*#v.current.actors,W.slate)
        heading(y+16,L('Stop to change dancers'),'')
        for i,a in ipairs(v.current.actors) do
            local name=a.dancer and a.dancer.name or L('Hunter')
            W.text(20,y+16+32*i,(a.seat or i)..'    '..name,W.paper,15,w*.55-24)
            W.text(w*.55,y+16+32*i,L(a.expression_status),W.muted,14,w*.45-20,'right')
        end
        return y+54+32*#v.current.actors
    end
    y=lineup(v,y)
    local slot=Formation.slot(cast,cast.index)
    local selected=slot and slot.dancer
    local hunter=not Formation.occupied(cast,nil)
    local right=hunter and 134 or 0
    W.box(0,y,w,46,W.slate)
    if cast.studio or #cast>1 or not slot or selected and (selected.virtual or g.standins and selected.kind=='Human NPC') then
        local hint=cast.studio and (g.fixed_camera and 'Fixed camera' or 'Studio camera') or (#cast>1 or not slot) and 'Group at hunter' or 'Summon at hunter on Play'
        W.text(20,y+9,L(hint),W.muted,15,w-40-right)
    elseif W.switch('NPC at hunter',20,y-3,w-40-right,g.npc_at_hunter) then set('npc_at_hunter',not g.npc_at_hunter) end
    if hunter and W.button('Back to hunter',w-144,y,124,32,nil,L(slot and 'Back to hunter' or 'Add hunter')) then v.action='hunter' end
    y=y+46
    if selected and #cast==1 then
        W.box(0,y,w,44,W.slate)
        W.text(26,y+7,L('Stage rotation'),W.paper,16,w-182)
        slot.angle=W.slider('Stage rotation',180,y,w-200,slot.angle or 0,-180,180,'%.0f°')
        y=y+44
    end
    y=catalog(v,y)
    return nearby(v,y,selected)
end

local function body(v)
    nav(v.current,v.link)
    local s=v.current
    local entry=s and s.entry or v.entries[v.index]
    local y=54
    if v.queued or v.pending then
        W.box(0,y,W.width,70,W.slate)
        local label=v.queued and L('Up next')..'   '..v.names[v.queued.index] or L('Loading')
        if v.pending and v.pending.loading_slot then
            local i=v.pending.loading_slot
            label=label..'  '..i..' / '..#v.pending.members..'    '..v.pending.members[i].dancer.name
        end
        W.text(20,y+23,label,W.paper,18,W.width-155)
        if (v.queued or v.pending and not v.pending.stop) and W.button('Stop',W.width-120,y+18,100,34) then v.action='cancel' end
        return y+70
    end
    if s and s.follow and not s.recovery and not (v.link and tab=='Link') then
        W.box(0,y,W.width,84,W.slate)
        W.text(20,y+18,L('Following')..'   '..s.entry.name,W.paper,18,W.width-172)
        W.text(20,y+49,string.format('%.2f s    ·    %.2fx',s.time,s.speed),W.peach,15,W.width-172)
        if W.button('Leave dance',W.width-142,y+18,122,38) then v.action='Stop' end
        return y+84
    end
    if v.link and tab=='Link' and not (s and s.recovery) then return v.link.draw(v,y) end
    y=header(v,s,entry)
    local playing=s and not s.end_rendered and not s.recovery
    if playing and not entry.pose then y=transport(s,y) end
    if tab=='Settings' then y=settings(y,s,s and s.options or v.options)
    elseif tab=='Stage setup' then y=stage(v,y)
    elseif tab=='Dancers' then y=dancers(v,y)
    else
        if playing and not s.link_room then y=track_picker(v,entry,y) end
        if playing and v.group==7 and v.index>0 then y=playlist_order(v,y,W.width-40) end
        if s then y=player(s,y) else y=library(v,entry,y) end
        if tab=='Library' and (not s or (playing and not s.link_room)) then
            y=song(s and s.options or v.options,entry,s,y,#v.cast>1 or v.cast.studio)
        end
    end

    local status=v.status
    if notice and os.clock()<expires then status=notice
    elseif Library.error then status=Library.error
    elseif v.importing then status='Importing...'
    elseif s and s.paused then status='Paused'
    elseif not s and v.group<=4 and not rawget(_G,'wds_import') then status='Import requires WDSImport.dll and game restart'
    end
    if entry and entry.import and entry.import.warning then status=entry.import.warning end
    local w=W.width
    W.box(0,y,w,40,W.ink)
    local width=g.language=='en' and 268 or 246
    W.text(20,y+12,L(status),W.muted,14,w-width-52)
    W.text(w-width-20,y+12,credits[g.language] or credits.zh,W.muted,14,width,'right')
    y=y+40
    for _,err in ipairs(v.errors) do
        W.box(0,y,w,29,W.slate)
        W.text(18,y+6,L('Import failed')..'   '..err.name..'  ·  '..L(err.error),W.peach,14,w-36)
        y=y+29
    end
    return y
end

function M.draw(v)
    W.dragging=false
    W.begin()
    local ok,height=pcall(body,v)
    W.finish(ok and height or 30)
    if not ok then error(height) end
    return v.action,v.value
end
return M
