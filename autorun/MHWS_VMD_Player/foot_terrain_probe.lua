-- Opt-in read-only terrain ray probe for foot-contact evidence.
-- It does not pause Motion, write joints, or label every hit as a sole contact.
local M = {}
local ROOT = 'MHWS_VMD_Player\\'
local STATIC_REPORT = ROOT .. 'foot_terrain_contacts_readonly.tsv'
local DYNAMIC_REPORT = ROOT .. 'foot_terrain_dynamic_readonly.tsv'
local VMD_REPORT = ROOT .. 'foot_terrain_vmd_readonly.tsv'
local STATIC_MAX_TICKS, DYNAMIC_MAX_TICKS, VMD_MAX_TICKS = 120, 360, 1200
local RAY_UP, RAY_DOWN = .15, .40
local SIDES = {'L', 'R'}
local RAY_POINTS = {'Foot', 'Toe'}
local POSE_POINTS = {'Shin', 'Foot', 'Instep', 'Toe'}
local SIGNATURE_NAMES = {'L_Shin', 'R_Shin', 'L_Instep', 'R_Instep'}
local SIGNATURE_CHAINS = {
    {'L_Shin', 'L_Foot'}, {'R_Shin', 'R_Foot'},
    {'L_Foot', 'L_Instep'}, {'R_Foot', 'R_Instep'},
    {'L_Instep', 'L_Toe'}, {'R_Instep', 'R_Toe'},
}
local capture, status = nil, 'Terrain foot probe off (read-only)'

local function call(object, method, ...)
    if object == nil then return nil end
    local ok, result = pcall(object.call, object, method, ...)
    return ok and result or nil
end

local function finite(value)
    return type(value) == 'number' and value == value
        and value ~= math.huge and value ~= -math.huge
end

local function vec(value)
    if value == nil then return nil end
    local ok, x, y, z = pcall(function() return value.x, value.y, value.z end)
    if not ok or not finite(x) or not finite(y) or not finite(z) then return nil end
    return {x=x, y=y, z=z}
end

local function add(a, b)
    return {x=a.x+b.x, y=a.y+b.y, z=a.z+b.z}
end

local function sub(a, b)
    return {x=a.x-b.x, y=a.y-b.y, z=a.z-b.z}
end

local function scale(a, value)
    return {x=a.x*value, y=a.y*value, z=a.z*value}
end

local function length(a)
    return math.sqrt(a.x*a.x + a.y*a.y + a.z*a.z)
end

local function fmt(value)
    return value and string.format('%.7f,%.7f,%.7f', value.x, value.y, value.z) or '?'
end

local function quat(value)
    if value == nil then return nil end
    local ok, w, x, y, z = pcall(function()
        return value.w, value.x, value.y, value.z
    end)
    if not ok or not finite(w) or not finite(x) or not finite(y) or not finite(z) then
        return nil
    end
    return {w=w, x=x, y=y, z=z}
end

local function fmt_quat(value)
    return value and string.format('%.7f,%.7f,%.7f,%.7f', value.w, value.x, value.y, value.z) or '?'
end

local function number(value)
    return finite(value) and value or nil
end

local function value_field(object, name)
    if object == nil then return nil end
    if type(object.get_field) == 'function' then
        local ok, value = pcall(object.get_field, object, name)
        if ok and value ~= nil then return value end
    end
    local ok, value = pcall(function() return object[name] end)
    return ok and value or nil
end

local function read_field(field, name)
    if field == nil then return nil end
    -- Static enum fields require a nil owner; passing the REField itself can
    -- return an unreadable value on some REFramework builds.
    local ok, value = pcall(field.get_data, field, nil)
    if ok and value ~= nil then return value end
    ok, value = pcall(field.get_value, field)
    if ok and value ~= nil then return value end
    return nil
end

local function enum_number(value)
    if type(value) == 'number' then return value end
    if value ~= nil and type(value.get_field) == 'function' then
        local ok, raw = pcall(value.get_field, value, 'value__')
        if ok and type(raw) == 'number' then return raw end
    end
    if value ~= nil and type(value.call) == 'function' then
        local ok, raw = pcall(value.call, value, 'GetValue')
        if ok and type(raw) == 'number' then return raw end
    end
    return nil
end

local function ray_type(name)
    name=name or 'TERRAIN_PLAYER'
    local ok, definition = pcall(sdk.find_type_definition, 'app.RAY_CAST_TYPE')
    if not ok or definition == nil then return nil, 'app.RAY_CAST_TYPE unavailable' end
    local ok_field, field = pcall(definition.get_field, definition, name)
    if not ok_field or field == nil then return nil, 'TERRAIN_PLAYER enum unavailable' end
    local value = read_field(field, name)
    local numeric = enum_number(value)
    if numeric ~= nil then return numeric end
    if type(sdk.to_int64) == 'function' then
        local ok_number, converted = pcall(sdk.to_int64, value)
        if ok_number and type(converted) == 'number' then return converted end
    end
    return nil, 'TERRAIN_PLAYER enum value unreadable'
end

local function player_transform()
    local manager = sdk.get_managed_singleton('app.PlayerManager')
    local master = call(manager, 'getMasterPlayer')
    local object = call(master, 'get_Object')
    return call(object, 'get_Transform')
end

local function get_joints(transform)
    local joints = {}
    for _, side in ipairs(SIDES) do
        for _, point in ipairs(POSE_POINTS) do
            local name = side .. '_' .. point
            joints[name] = call(transform, 'getJointByName', name)
            if joints[name] == nil then return nil, 'missing joint ' .. name end
        end
    end
    for _, name in ipairs(SIGNATURE_NAMES) do
        joints[name] = call(transform, 'getJointByName', name)
        if joints[name] == nil then return nil, 'missing joint ' .. name end
    end
    return joints
end

local function signature_lines(joints)
    local lines = {'# live rig signature; distances are world-space samples, not a model identity hash'}
    for _, chain in ipairs(SIGNATURE_CHAINS) do
        local a = vec(call(joints[chain[1]], 'get_Position'))
        local b = vec(call(joints[chain[2]], 'get_Position'))
        if a == nil or b == nil then return nil, 'rig signature pose unavailable' end
        lines[#lines + 1] = string.format('# rig_length\t%s->%s\t%.7f', chain[1], chain[2], length(sub(a, b)))
    end
    return lines
end

local function enum_ray(manager, kind, origin, finish)
    local start = Vector3f.new(origin.x, origin.y, origin.z)
    local stop = Vector3f.new(finish.x, finish.y, finish.z)
    local signature = 'castRayImmediate(app.RAY_CAST_TYPE, via.vec3, via.vec3, System.Action`1<via.physics.CastRayResult>)'
    local ok, result = pcall(manager.call, manager, signature, kind, start, stop, nil)
    if ok and result ~= nil then return result end
    -- Some builds accept the resolved enum value only through the int overload.
    signature = 'castRayImmediate(System.Int32, via.vec3, via.vec3, System.Action`1<via.physics.CastRayResult>)'
    ok, result = pcall(manager.call, manager, signature, kind, start, stop, nil)
    if ok and result ~= nil then return result end
    ok, result = pcall(manager.call, manager, 'castRayImmediate', kind, start, stop, nil)
    if ok and result ~= nil then return result end
    return nil, 'castRayImmediate failed'
end

local function contact(result)
    if result == nil then return nil, 'raycast returned nil' end
    local finished = call(result, 'get_Finished')
    local count = call(result, 'get_NumContactPoints')
    if finished == false then return nil, 'raycast result not finished' end
    if type(count) ~= 'number' or count < 0 or count > 64 then
        return nil, 'raycast contact count invalid'
    end
    if count == 0 then return {hit=false, count=0} end
    local point = call(result, 'getContactPoint', 0)
    if point == nil then return nil, 'raycast contact point unavailable' end
    local position = vec(value_field(point, 'Position'))
    local normal = vec(value_field(point, 'Normal'))
    local distance = number(value_field(point, 'Distance'))
    if position == nil or normal == nil or distance == nil then
        return nil, 'raycast contact point fields unavailable'
    end
    return {hit=true, count=count, position=position, normal=normal, distance=distance}
end

-- Query directly below a previously observed world point at pre-LockScene.
function M.camera_reader()
    local kind=ray_type('TERRAIN_CAMERA')
    if not kind then return end
    return function(start,stop)
        local manager=sdk.get_managed_singleton('app.AppRaycastManager')
        local point=contact(enum_ray(manager,kind,start,stop))
        return point and point.hit and point.distance or nil
    end
end

function M.ground_reader()
    local kind = assert(ray_type())
    return function(position)
        local manager = sdk.get_managed_singleton('app.AppRaycastManager')
        local result = enum_ray(manager, kind, add(position, {x=0,y=.35,z=0}),
            add(position, {x=0,y=-1.8,z=0}))
        local point = contact(result)
        if point and point.hit and point.normal.y > .7 then return point.position.y end
    end
end

local function validate_identity()
    local transform = player_transform()
    if transform == nil then return nil, 'player transform unavailable' end
    local joints, err = get_joints(transform)
    if joints == nil then return nil, err end
    return {transform=transform, joints=joints}
end

local function row(frame, side, point, origin, result, local_rotation, world_rotation, err)
    if result == nil then
        return table.concat({'sample', frame, side, point, fmt(origin), '?', '?', '?', '?', '?',
            err or 'unknown', fmt_quat(local_rotation), fmt_quat(world_rotation)}, '\t')
    end
    return table.concat({'sample', frame, side, point, fmt(origin), tostring(result.hit),
        tostring(result.count), result.position and fmt(result.position) or '?',
        result.normal and fmt(result.normal) or '?', result.distance and string.format('%.7f', result.distance) or '',
        '', fmt_quat(local_rotation), fmt_quat(world_rotation)}, '\t')
end

local function pose_row(frame, side, point, position, local_rotation, world_rotation)
    return table.concat({'pose', frame, side, point, fmt(position), '?', '?', '?', '?', '?',
        '', fmt_quat(local_rotation), fmt_quat(world_rotation)}, '\t')
end

local function finish(reason, save)
    if capture == nil then return end
    local active = capture
    capture = nil
    status = reason
    if save and #active.lines > 0 then
        local ok, err = pcall(fs.write, active.report, table.concat(active.lines, '\n') .. '\n')
        if not ok or err == false then
            status = 'Terrain probe report write failed: ' .. tostring(err)
        end
    end
end

local function request_capture(mode)
    if capture then
        status = 'Terrain probe already running'
        return false, status
    end
    local report = mode == 'dynamic' and DYNAMIC_REPORT
        or mode == 'vmd' and VMD_REPORT or STATIC_REPORT
    if mode == 'vmd' then
        -- Preserve earlier playback attempts so a failed candidate-rig run
        -- cannot block the next reference-rig capture.
        for index = 0, 99 do
            local candidate = index == 0 and VMD_REPORT
                or string.format('%sfoot_terrain_vmd_readonly_%03d.tsv', ROOT, index)
            local existing = io.open(candidate, 'rb')
            if existing then
                pcall(existing.close, existing)
            else
                report = candidate
                break
            end
        end
    else
        local existing = io.open(report, 'rb')
        if existing then
            pcall(existing.close, existing)
            status = 'Terrain report exists; move it before recapturing'
            return false, status
        end
    end
    local state, err = validate_identity()
    if state == nil then
        status = 'Terrain probe unavailable: ' .. tostring(err)
        return false, status
    end
    local kind, kind_err = ray_type()
    if kind == nil then
        status = 'Terrain probe unavailable: ' .. tostring(kind_err)
        return false, status
    end
    local signature, signature_err = signature_lines(state.joints)
    if signature == nil then
        status = 'Terrain probe unavailable: ' .. tostring(signature_err)
        return false, status
    end
    local max_ticks = mode == 'dynamic' and DYNAMIC_MAX_TICKS
        or mode == 'vmd' and VMD_MAX_TICKS or STATIC_MAX_TICKS
    capture = {state=state, ray_type=kind, ticks=0, max_ticks=max_ticks,
        report=report, mode=mode, playback_started=false, lines={
        '# MHWS VMD terrain foot contact diagnostic v2; read-only',
        '# TERRAIN_PLAYER raycast; hit is terrain-ray evidence, not sole contact approval',
        '# mode=' .. mode .. '; read-only terrain evidence; no pose writes',
        '# report=' .. report,
    }}
    for _, line in ipairs(signature) do capture.lines[#capture.lines + 1] = line end
    capture.lines[#capture.lines + 1] = 'kind\tframe\tside\tpoint\torigin\thit\tcontact_count\tposition\tnormal\tdistance\terror\tlocal_rotation\tworld_rotation'
    status = (mode == 'dynamic' and 'Dynamic terrain probe armed; move normally during capture'
        or mode == 'vmd' and 'VMD terrain probe armed; start calibrated playback'
        or 'Terrain probe armed; waiting for LockScene')
    return true
end

function M.request() return request_capture('static') end
function M.request_dynamic() return request_capture('dynamic') end
function M.request_vmd() return request_capture('vmd') end

function M.is_running() return capture ~= nil end
function M.status() return status end
function M.mode() return capture and capture.mode or nil end
function M.cancel(reason)
    if capture then capture=nil; status=reason or 'Terrain probe cancelled; no game state changed' end
end

function M.playback_started()
    if capture and capture.mode == 'vmd' and not capture.playback_started then
        capture.playback_started = true
        capture.lines[#capture.lines + 1] = '# playback_started=true'
    end
end

function M.playback_stopped(reason)
    if capture and capture.mode == 'vmd' then
        capture.lines[#capture.lines + 1] = '# playback_started=' .. tostring(capture.playback_started)
        capture.lines[#capture.lines + 1] = '# playback_stop_reason=' .. tostring(reason or 'stopped'):gsub('[\r\n]', ' ')
        finish('VMD terrain probe ended with playback; report saved: ' .. capture.report, true)
    end
end

function M.watchdog_tick()
    if capture and capture.ticks > capture.max_ticks + 5 then
        finish(capture.mode == 'dynamic' and 'Dynamic terrain probe watchdog; safely stopped'
            or 'Terrain probe watchdog; safely stopped')
    end
end

function M.tick()
    if not capture then return end
    local state, err = validate_identity()
    if state == nil or state.transform ~= capture.state.transform then
        finish('Terrain probe stopped: ' .. tostring(err or 'player changed'))
        return
    end
    local lines = capture.lines
    for _, side in ipairs(SIDES) do
        for _, point in ipairs(POSE_POINTS) do
            local name = side .. '_' .. point
            local position = vec(call(state.joints[name], 'get_Position'))
            if position == nil then finish('Terrain probe stopped: ' .. name .. ' pose unavailable'); return end
            local local_rotation = quat(call(state.joints[name], 'get_LocalRotation'))
            local world_rotation = quat(call(state.joints[name], 'get_Rotation'))
            if local_rotation == nil or world_rotation == nil then
                finish('Terrain probe stopped: ' .. name .. ' rotation unavailable')
                return
            end
            lines[#lines + 1] = pose_row(capture.ticks, side, point, position,
                local_rotation, world_rotation)
        end
        for _, point in ipairs(RAY_POINTS) do
            local name = side .. '_' .. point
            local position = vec(call(state.joints[name], 'get_Position'))
            local local_rotation = quat(call(state.joints[name], 'get_LocalRotation'))
            local world_rotation = quat(call(state.joints[name], 'get_Rotation'))
            if position == nil then finish('Terrain probe stopped: ' .. name .. ' pose unavailable'); return end
            if local_rotation == nil or world_rotation == nil then
                finish('Terrain probe stopped: ' .. name .. ' rotation unavailable')
                return
            end
            local origin = add(position, {x=0, y=RAY_UP, z=0})
            local finish_point = add(position, {x=0, y=-RAY_DOWN, z=0})
            local manager = sdk.get_managed_singleton('app.AppRaycastManager')
            local result, ray_err = enum_ray(manager,
                capture.ray_type, origin, finish_point)
            local hit, contact_err = contact(result)
            lines[#lines+1] = row(capture.ticks, side, point, origin, hit,
                local_rotation, world_rotation, ray_err or contact_err)
        end
    end
    capture.ticks = capture.ticks + 1
    if capture.ticks >= capture.max_ticks then
        local label = capture.mode == 'dynamic' and 'Dynamic terrain probe completed'
            or 'Terrain probe completed'
        finish(label .. '; report saved; no pose writes', true)
    end
end

return M
