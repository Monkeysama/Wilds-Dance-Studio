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
M.global={language='zh',reff_language='auto',midnight=false,music=true,camera=true,fixed_camera=false,expression=true,contacts=true,speed=1,loop=false,
    hide_ui=true,hide_pose_ui=false,pose_orbit=true,hide_equipment=true,shortcuts=false,order=1,npc_at_hunter=false}
function M.reset_lights()
    for key,range in pairs(M.lights) do M.global[key]=range[3] end
end
M.reset_lights()
local defaults={background=true,height=0,distance=1,volume=100,avoid=false,first=0,last=0,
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
    if type(config[k])==type(v) then M.global[k]=config[k] end
end
for key,range in pairs(M.lights) do
    M.global[key]=math.max(range[1],math.min(range[2],M.global[key]))
end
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

function M.set_global(key,value)
    local old=M.global[key]
    if old==value then return true end
    M.global[key]=value
    if M.save_global() then return true end
    M.global[key]=old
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

local last_key,pad
local function gamepad()
    local manager=sdk.get_native_singleton('via.hid.GamePad')
    if not manager then return end
    if not pad then
        local buttons=sdk.find_type_definition('via.hid.GamePadButton')
        local function value(name)return buttons:get_field(name):get_data(nil) end
        pad={type=sdk.find_type_definition('via.hid.GamePad'),modifier=value('LStickPush'),
            pause=value('LUp'),stop=value('LDown'),next=value('LRight')}
    end
    local device=sdk.call_native_func(manager,pad.type,'get_MergedDevice')
    if not device or not device:call('get_Connecting') then
        pad.disconnected=true
        return
    end
    local held=device:call('get_Button')
    if pad.disconnected then
        -- A reconnected pad can report the chord that was held at disconnect.
        if held & pad.modifier~=0 and held & (pad.stop | pad.pause | pad.next)~=0 then return end
        pad.disconnected=false
    end
    if held & pad.modifier==0 then return end
    if held & pad.stop~=0 then return 'stop' end
    if held & pad.pause~=0 then return 'pause' end
    if held & pad.next~=0 then return 'next' end
end
function M.shortcut()
    local key
    if reframework:is_key_down(0x11) then
        if reframework:is_key_down(0x76) then key='stop'
        elseif reframework:is_key_down(0x75) then key='pause'
        elseif reframework:is_key_down(0x77) then key='next' end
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
