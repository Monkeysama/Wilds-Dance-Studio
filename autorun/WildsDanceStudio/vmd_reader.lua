-- Minimal VMD 0002 binary reader for the Wilds Dance Studio.
-- It intentionally parses bone motion first. Camera, light, shadow and IK
-- blocks are left unread because the first runtime target is the hunter body.

local M = {}

local function fail(message)
    error("VMD: " .. message, 2)
end

local function need(data, offset, size)
    if offset < 1 or offset + size - 1 > #data then
        fail(string.format("truncated data at byte %d (need %d bytes, data length %d)", offset, size, #data))
    end
end

local function read_u8(data, offset)
    need(data, offset, 1)
    return string.byte(data, offset)
end

local function read_u32(data, offset)
    need(data, offset, 4)
    local b1, b2, b3, b4 = string.byte(data, offset, offset + 3)
    return b1 + b2 * 0x100 + b3 * 0x10000 + b4 * 0x1000000
end

local function read_float32(data, offset)
    need(data, offset, 4)
    local b1, b2, b3, b4 = string.byte(data, offset, offset + 3)
    local sign = (b4 >= 128) and -1 or 1
    local exponent = (b4 % 128) * 2 + math.floor(b3 / 128)
    local mantissa = (b3 % 128) * 65536 + b2 * 256 + b1

    if exponent == 0 then
        if mantissa == 0 then
            return sign * 0.0
        end
        return sign * (mantissa / 8388608.0) * 2.0 ^ -126
    end
    if exponent == 255 then
        -- VMD files should not contain NaN/Inf. Returning a finite value keeps
        -- a malformed frame from poisoning all subsequent joint rotations.
        return 0.0
    end
    return sign * (1.0 + mantissa / 8388608.0) * 2.0 ^ (exponent - 127)
end

local function trim_fixed_string(data, offset, length)
    need(data, offset, length)
    local raw = string.sub(data, offset, offset + length - 1)
    local zero = string.find(raw, "\0", 1, true)
    if zero ~= nil then
        raw = string.sub(raw, 1, zero - 1)
    end
    return raw:gsub("%s+$", "")
end

local function read_vec3(data, offset)
    return {
        x = read_float32(data, offset),
        y = read_float32(data, offset + 4),
        z = read_float32(data, offset + 8),
    }
end

local function read_quaternion(data, offset)
    -- VMD stores quaternion components as x, y, z, w.
    return {
        w = read_float32(data, offset + 12),
        x = read_float32(data, offset),
        y = read_float32(data, offset + 4),
        z = read_float32(data, offset + 8),
    }
end

local function append_track(motion, frame)
    local track = motion.bones[frame.name]
    if track == nil then
        track = {}
        motion.bones[frame.name] = track
        motion.bone_names[#motion.bone_names + 1] = frame.name
    end
    track[#track + 1] = frame
end

local function sort_tracks(motion)
    for _, name in ipairs(motion.bone_names) do
        local track = motion.bones[name]
        table.sort(track, function(lhs, rhs)
            return lhs.frame < rhs.frame
        end)
    end
end

function M.parse(data)
    if type(data) ~= "string" then
        fail("parse expects a binary string")
    end
    if #data < 54 then
        fail("file is too small to be a VMD file")
    end

    local motion = {
        version = trim_fixed_string(data, 1, 30),
        model_name = trim_fixed_string(data, 31, 20),
        bones = {},
        bone_names = {},
        bone_frame_count = 0,
        max_frame = 0,
        byte_length = #data,
    }

    local offset = 51
    local bone_count = read_u32(data, offset)
    offset = offset + 4
    motion.bone_frame_count = bone_count
    local required_end = offset + bone_count * 111 - 1
    if required_end > #data then
        fail(string.format("bone count %d requires byte %d, but data length is %d", bone_count, required_end, #data))
    end

    -- A standard VMD bone record is 111 bytes:
    -- name[15], frame[4], position[12], rotation[16], interpolation[64].
    for _ = 1, bone_count do
        local name = trim_fixed_string(data, offset, 15)
        local frame_number = read_u32(data, offset + 15)
        local position = read_vec3(data, offset + 19)
        local rotation = read_quaternion(data, offset + 31)
        -- Store the 64-byte interpolation payload as a string. Control points
        -- are decoded only for the current segment during sampling.
        local interpolation = string.sub(data, offset + 47, offset + 110)
        local frame = {
            name = name,
            frame = frame_number,
            position = position,
            rotation = rotation,
            interpolation = interpolation,
        }
        append_track(motion, frame)
        if frame_number > motion.max_frame then
            motion.max_frame = frame_number
        end
        offset = offset + 111
    end

    sort_tracks(motion)
    return motion
end

function M.load(filename)
    -- VMD is binary. REFramework's fs.read binding uses a text-mode C++
    -- ifstream, and Windows treats byte 0x1A as an EOF marker. Real VMD
    -- files can contain 0x1A in the middle of a float, so use io.open(...,"rb")
    -- instead. REFramework wraps io.open and still keeps it inside data/.
    if io == nil or io.open == nil then
        fail("binary io.open is unavailable")
    end
    local file, open_error = io.open(filename, "rb")
    if file == nil then
        fail("unable to read '" .. tostring(filename) .. "': " .. tostring(open_error))
    end
    local data = file:read("*a")
    file:close()
    if data == nil then
        fail("unable to read binary data from '" .. tostring(filename) .. "'")
    end
    return M.parse(data)
end

-- VMD stores separate X/Y/Z/rotation Bezier handles on the DESTINATION
-- keyframe. Each channel begins 16 bytes apart; each uses x1,y1,x2,y2
-- at offsets base,base+4,base+8,base+12 (zero based).
local function bezier_coordinate(t, p1, p2)
    local one_minus_t = 1.0 - t
    return 3.0 * one_minus_t * one_minus_t * t * p1
        + 3.0 * one_minus_t * t * t * p2 + t * t * t
end

local function bezier_weight(interpolation, channel, alpha)
    if interpolation == nil or #interpolation < 64 or alpha <= 0.0 or alpha >= 1.0 then
        return alpha
    end
    local base = 1 + 16 * channel
    local x1, y1, x2, y2 = string.byte(interpolation, base),
        string.byte(interpolation, base + 4),
        string.byte(interpolation, base + 8),
        string.byte(interpolation, base + 12)
    if x1 == nil or y1 == nil or x2 == nil or y2 == nil
        or x1 > 127 or y1 > 127 or x2 > 127 or y2 > 127 then
        return alpha
    end
    -- The diagonal control points are exactly linear, regardless of their X.
    if x1 == y1 and x2 == y2 then
        return alpha
    end
    local target = alpha
    x1, x2, y1, y2 = x1 / 127.0, x2 / 127.0, y1 / 127.0, y2 / 127.0
    local low, high = 0.0, 1.0
    for _ = 1, 16 do
        local mid = (low + high) * 0.5
        if bezier_coordinate(mid, x1, x2) < target then
            low = mid
        else
            high = mid
        end
    end
    return bezier_coordinate((low + high) * 0.5, y1, y2)
end

function M.sample_track(track, frame, use_bezier)
    if track == nil or #track == 0 then
        return nil
    end
    if frame <= track[1].frame then
        return track[1]
    end
    local last = track[#track]
    if frame >= last.frame then
        return last
    end

    -- Random seeking and looping are supported without per-track cursor state.
    local low, high = 1, #track
    while low + 1 < high do
        local middle = math.floor((low + high) * 0.5)
        if track[middle].frame < frame then
            low = middle
        else
            high = middle
        end
    end
    local left, right = track[low], track[high]
    local span = right.frame - left.frame
    local alpha = span > 0 and (frame - left.frame) / span or 0.0
    local x_weight, y_weight, z_weight, rotation_weight = alpha, alpha, alpha, alpha
    if use_bezier ~= false then
        -- The curve belongs to the destination keyframe (right).
        local interp = right.interpolation
        x_weight = bezier_weight(interp, 0, alpha)
        y_weight = bezier_weight(interp, 1, alpha)
        z_weight = bezier_weight(interp, 2, alpha)
        rotation_weight = bezier_weight(interp, 3, alpha)
    end
    return {
        name = left.name,
        frame = frame,
        position = {
            x = left.position.x + (right.position.x - left.position.x) * x_weight,
            y = left.position.y + (right.position.y - left.position.y) * y_weight,
            z = left.position.z + (right.position.z - left.position.z) * z_weight,
        },
        rotation = M.slerp(left.rotation, right.rotation, rotation_weight),
    }
end

function M.slerp(lhs, rhs, alpha)
    local dot = lhs.w * rhs.w + lhs.x * rhs.x + lhs.y * rhs.y + lhs.z * rhs.z
    local right = { w = rhs.w, x = rhs.x, y = rhs.y, z = rhs.z }
    if dot < 0.0 then
        dot = -dot
        right.w = -right.w
        right.x = -right.x
        right.y = -right.y
        right.z = -right.z
    end

    if dot > 0.9995 then
        local result = {
            w = lhs.w + (right.w - lhs.w) * alpha,
            x = lhs.x + (right.x - lhs.x) * alpha,
            y = lhs.y + (right.y - lhs.y) * alpha,
            z = lhs.z + (right.z - lhs.z) * alpha,
        }
        local length = math.sqrt(result.w * result.w + result.x * result.x + result.y * result.y + result.z * result.z)
        return {
            w = result.w / length,
            x = result.x / length,
            y = result.y / length,
            z = result.z / length,
        }
    end

    local theta = math.acos(dot)
    local sin_theta = math.sin(theta)
    local a = math.sin((1.0 - alpha) * theta) / sin_theta
    local b = math.sin(alpha * theta) / sin_theta
    return {
        w = lhs.w * a + right.w * b,
        x = lhs.x * a + right.x * b,
        y = lhs.y * a + right.y * b,
        z = lhs.z * a + right.z * b,
    }
end

return M
