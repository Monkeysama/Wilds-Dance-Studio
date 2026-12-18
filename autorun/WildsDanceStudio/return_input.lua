-- Observe game commands without consuming or injecting input.
local M={}
local names={'ATTACK_00','ATTACK_01','ATTACK_SP','ATTACK_SP_B','DODGE','AIM','DASH',
    'INTERACT_ACTION_START','ITEM','SLINGER_SHOOT','WEAPON_ON','WEAPON_OFF','WEAPON_SP_ON',
    'MOVE_FRONT','MOVE_BACK','MOVE_LEFT','MOVE_RIGHT'}
local devices
local application

function M.focused()
    local app=sdk.get_native_singleton('via.Application')
    application=application or sdk.find_type_definition('via.Application')
    return app and sdk.call_native_func(app,application,'get_HasFocus')
end

local function bindings()
    local result={}
    for _,device in ipairs({{'PAD','get_VirtualInput'},{'MKB','get_VirtualInputPc'}}) do
        local definition=assert(sdk.find_type_definition('app.PlayerKey.'..device[1]))
        local keys={}
        for _,name in ipairs(names) do
            local field=definition:get_field(name)
            if field then keys[#keys+1]={name,field:get_data(nil)} end
        end
        result[#result+1]={device[2],keys}
    end
    return result
end

function M.command()
    local manager=sdk.get_managed_singleton('app.PlayerManager')
    local master=manager and manager:call('getMasterPlayer')
    local controller=master and master:call('get_Controller')
    local holder=controller and controller:call('get_ControllerEntityHolder')
    local player=holder and holder:call('get_PlInput')
    return player and player:call('get_CommandController')
end

function M.poll()
    local command=M.command()
    if not command then return nil end
    local direction=command:call('get_InputWorldDir')
    if direction and direction.x*direction.x+direction.z*direction.z>.01 then return 'Move' end
    local merged=command:call('get_MergedVirtualInput')
    if not merged then return nil end
    if merged:call('get_LStickMagnitude')>.2 then return 'Move' end
    devices=devices or bindings()
    for _,device in ipairs(devices) do
        local input=command:call(device[1])
        for _,binding in ipairs(device[2]) do
            local key=input and input:call('getKey(System.Int32)',binding[2])
            if key and (key:call('get_OnTrigger') or key:call('get_On')) then return binding[1] end
        end
    end
    return false
end

return M
