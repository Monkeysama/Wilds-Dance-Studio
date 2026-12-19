-- Consume only movement. Camera input is read without changing the game command.
local Input=require('WildsDanceStudio.return_input')
local M={}
local active,installed,keys,voice,voice_priority

local function held(pc,name)
    local id=keys[name]
    local key=id and pc:call('getKey(System.Int32)',id)
    return key and key:call('get_On')
end

local function axis(pc,positive,negative)
    local a=held(pc,positive) or held(pc,positive..'_SUB')
    local b=held(pc,negative) or held(pc,negative..'_SUB')
    return (a and 1 or 0)-(b and 1 or 0)
end

local function stick(input)
    if not input then return end
    local magnitude=input:call('get_LStickMagnitude')
    if magnitude<=.18 then return end
    local v=input:call('get_LStick')
    return v.x,v.y,math.min(1,(magnitude-.18)/.82)
end

local function allowed(gui,overlay_only)
    if not gui then return not overlay_only end
    if gui:call('isOpenFullScreenUI') then return false end
    if gui:call('get_IsHighHudInput') then
        if gui:call('get_CurInput')~=voice_priority or not gui:call('isOpenGUI',voice) then return false end
    elseif overlay_only then return false end
    local text=gui:call('get_TextInput')
    return not text or not (text:call('isInputting') or text:call('isOpenIme'))
end

local function sample(cmd,move)
    local merged=cmd:call('get_MergedVirtualInput')
    local pc=cmd:call('get_VirtualInputPc')
    local x=pc and axis(pc,'MOVE_RIGHT','MOVE_LEFT') or 0
    local y=pc and axis(pc,'MOVE_FRONT','MOVE_BACK') or 0
    local strength=1
    if x==0 and y==0 then
        x,y,strength=stick(cmd:call('get_VirtualInput'))
        if not x then x,y,strength=stick(merged) end
        if not x then return end
    end
    if not allowed(sdk.get_managed_singleton('app.GUIManager')) then return end
    cmd:call('clearLStick')
    if merged then merged:call('clearLStick') end
    cmd:call('lStickToWorldDir',Vector2f.new(0,0))
    -- Entering locomotion suppresses facial joints even while the body is paused.
    if move.bindings then move.input_x,move.input_y,move.strength=x,y,strength end
end

-- The voice panel can mask the command controller. Resolve the game's
-- actual primary and secondary bindings once per pose, before that mask.
local function bindings()
    local manager=sdk.get_managed_singleton('app.GameInputManager')
    local pc=manager and manager:call('get_PcPlayerInput')
    local map=pc and pc:get_field('_GameKeyInfoMKBArray')
    local result={}
    if map then
        for i=0,map:get_size()-1 do
            local row=map:get_element(i)
            local action=row:get_field('_InputIndex')
            for name,id in pairs(keys) do
                if action==id then result[name]=row:get_field('_KeyIndex');break end
            end
        end
    end
    return result
end

local function device(move)
    local m=sdk.get_managed_singleton('app.AppMouseKeyboardManager')
    local kb=m and m:call('getMouseKeyboardInfo(System.Int32)',0)
    if kb then
        local function key(name)
            local main,alt=move.bindings[name],move.bindings[name..'_SUB']
            return (main and kb:call('isOn(ace.ACE_MKB_KEY.INDEX)',main) or
                alt and kb:call('isOn(ace.ACE_MKB_KEY.INDEX)',alt)) and 1 or 0
        end
        local x=key('MOVE_RIGHT')-key('MOVE_LEFT')
        local y=key('MOVE_FRONT')-key('MOVE_BACK')
        if x~=0 or y~=0 then return x,y,1 end
    end
    local pads=sdk.get_managed_singleton('ace.PadManager')
    return stick(pads and pads:call('getPadInfo(System.Int32)',0))
end

local function look(move,dt)
    local m=sdk.get_managed_singleton('app.AppMouseKeyboardManager')
    local kb=m and m:call('getMouseKeyboardInfo(System.Int32)',0)
    local mouse=kb and kb:call('get_MouseRawDeltaPos')
    local x,y=mouse and mouse.x*.003 or 0,mouse and -mouse.y*.003 or 0
    if (move.zoom or move.free) and kb then
        local wheel=kb:call('get_MouseWheelDelta')
        if wheel and wheel~=0 then
            if move.free then move.dolly=wheel>0 and -.2 or .2
            else move.zoom=math.max(.35,math.min(2.5,move.zoom*(wheel>0 and .92 or 1/.92))) end
        end
    end
    local cmd=Input.command()
    local pad=cmd and (not move.command or cmd:get_address()==move.command) and cmd:call('get_VirtualInput')
    local power=pad and pad:call('get_RStickMagnitude')
    if not power or power<=.18 then
        local pads=sdk.get_managed_singleton('ace.PadManager')
        pad=pads and pads:call('getPadInfo(System.Int32)',0)
        power=pad and pad:call('get_RStickMagnitude')
    end
    if power and power>.18 then
        local v=pad:call('get_RStick')
        local speed=dt*2.4*math.min(1,(power-.18)/.82)/math.max(.001,math.sqrt(v.x*v.x+v.y*v.y))
        x,y=x+v.x*speed,y+v.y*speed
    end
    if x~=0 or y~=0 then
        move.look_x=(move.look_x or 0)+x
        move.look_y=(move.look_y or 0)+y
    end
end

local function in_menu(camera)
    if reframework:is_drawing_ui() then return true end
    local reff=rawget(_G,'reff_native')
    if not reff then return false end
    -- REFF can retain a pending key release after the panel closes. Keep
    -- that guard for shortcuts and pose editing, but resume camera controls
    -- once the panel is hidden. fixed_view also discards the first delta.
    local blocked=camera and reff.is_visible or reff.is_input_blocking or reff.is_visible
    return blocked and blocked()
end

function M.can_start(camera)
    return not in_menu(camera) and allowed(sdk.get_managed_singleton('app.GUIManager'))
end

function M.fixed_view(view,now)
    if not M.can_start(true) or not Input.focused() then
        view.input_time=nil
        return
    end
    -- The first delta after switching windows can include a cursor warp.
    if view.input_time then look(view,math.min(.05,now-view.input_time)) end
    view.input_time=now
end

function M.step(move,now,orbit)
    if active~=move then return end
    local x,y,strength=move.input_x,move.input_y,move.strength
    move.input_x,move.input_y,move.strength=nil,nil,nil
    local dt=math.min(.05,now-(move.input_time or now))
    if move.free then
        M.fixed_view(move,now)
        if not move.input_time then return end
    else
        move.input_time=now
        if in_menu() then return end
        if orbit and allowed(sdk.get_managed_singleton('app.GUIManager')) then look(move,dt) end
    end
    local source='command'
    if not x then
        if not allowed(sdk.get_managed_singleton('app.GUIManager'),true) then return end
        x,y,strength=device(move)
        if not x then return end
        source='device'
    end
    local length=math.sqrt(x*x+y*y)
    if length==0 then return end
    local speed=move.free and 2 or 1
    local distance=speed*dt*strength/length
    move.dx,move.dz=x*distance,-y*distance
    if move.free then return end
    move.input_source=source
    move.changed=true
end

local function hook(args)
    local move=active
    if not move or sdk.to_int64(args[2])~=move.command then return end
    local ok,err=pcall(sample,sdk.to_managed_object(args[2]),move)
    if not ok then active=nil;move.input_error=tostring(err) end
end

function M.start(move)
    if not sdk.hook then return end
    local cmd=Input.command()
    if not cmd then return end
    if not installed then
        voice=sdk.find_type_definition('app.GUIID.ID'):get_field('UI040001'):get_data(nil)
        voice_priority=sdk.find_type_definition('ace.GUIDef.INPUT_PRIORITY_SYSTEM'):get_field('PRIO_55'):get_data(nil)
        local mkb=sdk.find_type_definition('app.PlayerKey.MKB')
        keys={}
        for _,name in ipairs({'MOVE_FRONT','MOVE_BACK','MOVE_LEFT','MOVE_RIGHT'}) do
            for _,key in ipairs({name,name..'_SUB'}) do
                local field=mkb:get_field(key)
                if field then keys[key]=field:get_data(nil) end
            end
        end
        sdk.hook(cmd:get_type_definition():get_method('updateCommand'),hook)
        installed=true
    end
    if move then move.bindings=bindings() else move={} end
    move.command=cmd:get_address()
    if not move.free then move.input_time=os.clock() end
    active=move
end

function M.stop()
    active=nil
end

return M
