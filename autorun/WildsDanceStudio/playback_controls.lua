local M={}
M.light_max=250
local intensity={0,M.light_max,100}
M.lights={stage_brightness=intensity,effect_brightness=intensity,dancer_light=intensity,
    key_light=intensity,fill_light=intensity,rim_light=intensity,
    key_angle={-90,90,-30},key_height={0,75,25}}
local file='WildsDanceStudio/song_settings.json'
local prefs='WildsDanceStudio/settings.json'
M.speeds={.25,.5,.75,1,1.25,1.5,2}
M.rates={'0.25x','0.5x','0.75x','1x','1.25x','1.5x','2x'}
M.gaze_modes={'Original only','Smart follow','Blend','Always follow'}
M.tuning={
    gaze_strength={0,1},gaze_smooth={0,.4},gaze_horizontal={10,50},gaze_vertical={8,40},
    gaze_lids={0,1},gaze_blend={0,1},terrain_gain={0,1.5},terrain_damping={0,.5},
}
M.global={language='zh',reff_language='auto',midnight=false,music=true,camera=true,fixed_camera=false,free_camera=true,expression=true,contacts=true,speed=1,loop=false,
    terrain=true,terrain_gain=1,terrain_damping=.09,
    gaze_mode=2,gaze_strength=.8,gaze_smooth=.09,gaze_horizontal=25,gaze_vertical=15,
    gaze_lids=.65,gaze_blend=.5,eye_poses=true,ef_mouth=true,
    shared_volume=false,volume=100,
    hide_ui=true,hide_pose_ui=false,pose_orbit=true,hide_equipment=true,shortcuts=false,order=1,npc_at_hunter=false,standins=false}
M.actions={'play','pause','stop','next'}
M.bindings={mod={'Ctrl','Shift','Alt','–'},kbd={},pad={}}
local vk,buttons={},{}
local function key(name,code)
    table.insert(M.bindings.kbd,name)
    vk[name]=code
end
for i=1,12 do key('F'..i,0x6f+i) end
for i=65,90 do key(string.char(i),i) end
for i=48,57 do key(string.char(i),i) end
for i=0,9 do key('Num '..i,0x60+i) end
key('Space',32)
local pad_buttons={'LLeft','LUp','LDown','LRight','RDown','RRight','RLeft','RUp'}
for i,modifier in ipairs({'L3','R3','LB','RB'}) do
    local field=({'LStickPush','RStickPush','LTrigTop','RTrigTop'})[i]
    for j,label in ipairs({'←','↑','↓','→','A','B','X','Y'}) do
        local name=modifier..' + '..label
        table.insert(M.bindings.pad,name)
        buttons[name]={field,pad_buttons[j]}
    end
end
for i,action in ipairs(M.actions) do
    M.global['mod_'..action]='Ctrl'
    M.global['kbd_'..action]='F'..(i+4)
    M.global['pad_'..action]=M.bindings.pad[i]
end

function M.reset_lights()
    for key,range in pairs(M.lights) do M.global[key]=range[3] end
end
M.reset_lights()
M.choreography={'Auto','Original choreography','Custom formation','Unison'}
local defaults={choreography=1,original_camera=true,background=true,height=0,distance=1,volume=100,avoid=false,first=0,last=0,
    music_delay=0,camera_delay=0,expression_delay=0,pitch=false,outro=false}
local store={songs={}}
local function read(path)
    local raw=fs and fs.read and fs.read(path)
    if raw and raw~='' then
        local ok,value=pcall(json.load_string,raw)
        if ok and type(value)=='table' then return value end
    end
    return {}
end

local config=read(prefs)
for k,v in pairs(M.global) do
    local value=config[k]
    local choices=M.bindings[k:match('^(%a+)_')]
    if choices then
        for _,name in ipairs(choices) do if value==name then M.global[k]=name;break end end
    elseif type(value)==type(v) then M.global[k]=value end
end
for key,range in pairs(M.lights) do
    M.global[key]=math.max(range[1],math.min(range[2],M.global[key]))
end
if not M.gaze_modes[M.global.gaze_mode] then M.global.gaze_mode=2 end
for key,range in pairs(M.tuning) do
    M.global[key]=math.max(range[1],math.min(range[2],M.global[key]))
end
M.global.volume=math.max(0,math.min(100,M.global.volume))
local library=require('WildsDanceStudio.implementer_library')
if not library.modes[M.global.order] then M.global.order=1 end
if M.global.language~='en' then M.global.language='zh' end
if M.global.reff_language~='en' and M.global.reff_language~='zh' then M.global.reff_language='auto' end
local data=read(file)
if type(data.songs)=='table' then
    for id,values in pairs(data.songs) do
        local key=library.saved_id(id)
        store.songs[key]=data.songs[key] or values
    end
end

local function save(path,values)
    local ok,wrote=pcall(json.dump_file,path,values)
    return ok and wrote~=false
end

function M.save_global()
    return save(prefs,M.global)
end

function M.volume_source(o)
    return M.global.shared_volume and M.global or o
end

function M.set_global(key,value,o)
    local old=M.global[key]
    if old==value then return true end
    local volume=M.global.volume
    if key=='shared_volume' and value and o then M.global.volume=o.volume end
    M.global[key]=value
    if M.save_global() then return true end
    M.global[key]=old
    M.global.volume=volume
    return false
end

-- The clock reads speed and loop directly from this shared table, including mid-song.
local inherit={__index=M.global}
function M.select(entry,previous)
    local key=entry.import and (entry.source or 2)==2 and 'vmd/'..entry.import.name or entry.id or entry.path
    if previous and key==previous.key then return previous end
    local o=setmetatable({key=key},inherit)
    local saved=store.songs[key]
    for k,v in pairs(defaults) do
        o[k]=v
        if type(saved)=='table' and type(saved[k])==type(v) then o[k]=saved[k] end
    end
    if not M.choreography[o.choreography] then o.choreography=1 end
    return o
end

function M.save_song(o)
    local values={}
    for k in pairs(defaults) do values[k]=o[k] end
    local old=store.songs[o.key]
    store.songs[o.key]=values
    if save(file,store) then return true end
    store.songs[o.key]=old
    return false
end

local priority={'stop','pause','next','play'}
local last_key,pad
function M.rebind(k,value)
    local kind,action=k:match('^(%a+)_(%a+)$')
    local choices=M.bindings[kind]
    local g=M.global
    if not choices or not g[k] then return end
    local valid=false
    for _,name in ipairs(choices) do if value==name then valid=true;break end end
    if not valid then return end
    local mod=kind=='mod' and value or g['mod_'..action]
    local key=kind=='kbd' and value or g['kbd_'..action]
    for _,other in ipairs(M.actions) do
        if other~=action then
            local same=kind=='pad' and value==g['pad_'..other] or
                kind~='pad' and mod==g['mod_'..other] and key==g['kbd_'..other]
            if same then return 'Shortcut already in use' end
        end
    end
    if not M.set_global(k,value) then return 'Save failed' end
    pad=nil
end

local function gamepad()
    local manager=sdk.get_native_singleton('via.hid.GamePad')
    if not manager then return end
    if not pad then
        local fields=sdk.find_type_definition('via.hid.GamePadButton')
        local function value(name)return fields:get_field(name):get_data(nil) end
        pad={type=sdk.find_type_definition('via.hid.GamePad')}
        for _,action in ipairs(M.actions) do
            local pair=buttons[M.global['pad_'..action]]
            local a,b=value(pair[1]),value(pair[2])
            if a and b then pad[action]=a | b end
        end
    end
    local device=sdk.call_native_func(manager,pad.type,'get_MergedDevice')
    if not device or not device:call('get_Connecting') then
        pad.disconnected=true
        return
    end
    local held=device:call('get_Button')
    for _,action in ipairs(priority) do
        local mask=pad[action]
        if mask and held & mask==mask then
            if not pad.disconnected then return action end
            return
        end
    end
    pad.disconnected=false
end

function M.shortcut()
    local key
    local mod=reframework:is_key_down(0x11) and 'Ctrl' or reframework:is_key_down(0x10) and 'Shift'
        or reframework:is_key_down(0x12) and 'Alt' or '–'
    for _,action in ipairs(priority) do
        if M.global['mod_'..action]==mod and reframework:is_key_down(vk[M.global['kbd_'..action]]) then
            key=action
            break
        end
    end
    if not key then
        local ok,result=pcall(gamepad)
        if ok then key=result end
    end
    local old=last_key
    last_key=key
    if key~=old then return key end
end

function M.range(o,duration)
    local last=o.last>0 and math.min(o.last,duration) or duration
    if o.first>=0 and o.first<last then return o.first,last end
end

function M.set_range(o,s,first,last)
    if first==o.first and last==o.last then return true end
    local prev_first,prev_last=o.first,o.last
    o.first,o.last=first,last
    if s then
        local a,b=M.range(o,s.duration or s.clip.duration)
        if not a then
            o.first,o.last=prev_first,prev_last
            return false
        end
        s.first,s.last=a,b
        if s.time<a or s.time>b then s.seek=math.max(a,math.min(b,s.time)) end
    end
    return true
end

return M
