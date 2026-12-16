-- Independent, pure-Lua two-segment leg solver. No RE Engine calls or writes.
-- Positions and rotations are world-space; lengths are measured from the live
-- pose. Callers may provide a fixed world-space pole point to keep the knee
-- bend plane stable while the target moves.
local M = {}
local sqrt, abs, max, min = math.sqrt, math.abs, math.max, math.min
local EPS = 1e-8

local function add(a, b)
    return { x = a.x + b.x, y = a.y + b.y, z = a.z + b.z }
end

local function sub(a, b)
    return { x = a.x - b.x, y = a.y - b.y, z = a.z - b.z }
end

local function scale(v, s)
    return { x = v.x * s, y = v.y * s, z = v.z * s }
end

local function dot(a, b)
    return a.x * b.x + a.y * b.y + a.z * b.z
end

local function cross(a, b)
    return {
        x = a.y * b.z - a.z * b.y,
        y = a.z * b.x - a.x * b.z,
        z = a.x * b.y - a.y * b.x,
    }
end

local function length(v)
    return sqrt(dot(v, v))
end

local function unit(v)
    local len = length(v)
    if len < EPS then return nil end
    return scale(v, 1.0 / len)
end

local function finite_vec(v)
    if v == nil then return false end
    for _, n in ipairs({ v.x, v.y, v.z }) do
        if type(n) ~= "number" or n ~= n or abs(n) == math.huge then
            return false
        end
    end
    return true
end

local function conjugate(q)
    return { w = q.w, x = -q.x, y = -q.y, z = -q.z }
end

local function normalize_quat(q)
    if q == nil then return nil end
    local size = sqrt(q.w*q.w + q.x*q.x + q.y*q.y + q.z*q.z)
    if size ~= size or size < EPS or size == math.huge then return nil end
    return { w=q.w/size, x=q.x/size, y=q.y/size, z=q.z/size }
end

local function mul(a, b)
    return {
        w = a.w*b.w - a.x*b.x - a.y*b.y - a.z*b.z,
        x = a.w*b.x + a.x*b.w + a.y*b.z - a.z*b.y,
        y = a.w*b.y - a.x*b.z + a.y*b.w + a.z*b.x,
        z = a.w*b.z + a.x*b.y - a.y*b.x + a.z*b.w,
    }
end

local function rotate(q, v)
    local vector = { w=0, x=v.x, y=v.y, z=v.z }
    local rotated = mul(mul(q, vector), conjugate(q))
    return { x=rotated.x, y=rotated.y, z=rotated.z }
end

local function fallback_perpendicular(axis)
    local basis
    if abs(axis.x) < abs(axis.y) and abs(axis.x) < abs(axis.z) then
        basis = {x=1, y=0, z=0}
    elseif abs(axis.y) < abs(axis.z) then
        basis = {x=0, y=1, z=0}
    else
        basis = {x=0, y=0, z=1}
    end
    return unit(cross(axis, basis))
end

local function rotation_between(before, after)
    local a, b = unit(before), unit(after)
    if a == nil or b == nil then return nil end
    local d = max(-1.0, min(1.0, dot(a, b)))
    if d > 1.0 - 1e-7 then return {w=1, x=0, y=0, z=0} end
    if d < -1.0 + 1e-7 then
        local axis = fallback_perpendicular(a)
        return { w=0, x=axis.x, y=axis.y, z=axis.z }
    end
    local axis = cross(a, b)
    return normalize_quat({ w=1.0+d, x=axis.x, y=axis.y, z=axis.z })
end
M.rotation_between = rotation_between

-- solve(hip, knee, foot, target[, pole[, max_offset]]) -> solution | nil, reason
-- max_offset, when provided, rejects sudden/unsafe target jumps rather than
-- silently normalizing a malformed VMD coordinate or a wrong-space value.
function M.solve(hip, knee, foot, target, pole, max_offset)
    if not finite_vec(hip) or not finite_vec(knee) or not finite_vec(foot) or not finite_vec(target) then
        return nil, "non-finite position"
    end
    if max_offset ~= nil and length(sub(target, foot)) > max_offset then
        return nil, "target offset exceeds safety limit"
    end
    local upper, lower = length(sub(knee, hip)), length(sub(foot, knee))
    if upper < EPS or lower < EPS then return nil, "degenerate leg segment" end
    local direction = unit(sub(target, hip)) or unit(sub(foot, hip))
    if direction == nil then return nil, "target coincides with hip" end
    local distance = length(sub(target, hip))
    local margin = min(1e-5, upper * 0.1, lower * 0.1)
    local reach = max(abs(upper - lower) + margin, min(distance, upper + lower - margin))
    local bend_direction
    -- Prefer the caller's fixed pole whenever it is usable. Re-deriving the
    -- plane from the already-written knee makes the pole follow numerical or
    -- engine-side pose changes and can turn a smooth target path into a
    -- visible knee/foot oscillation.
    if finite_vec(pole) then
        local from_hip = sub(pole, hip)
        bend_direction = unit(sub(from_hip, scale(direction, dot(from_hip, direction))))
    end
    if bend_direction == nil then
        local bend = sub(knee, hip)
        bend = sub(bend, scale(direction, dot(bend, direction)))
        bend_direction = unit(bend)
    end
    bend_direction = bend_direction or fallback_perpendicular(direction)
    local along = (upper*upper - lower*lower + reach*reach) / (2.0*reach)
    local off_axis = sqrt(max(0.0, upper*upper - along*along))
    local knee_target = add(add(hip, scale(direction, along)), scale(bend_direction, off_axis))
    return {
        knee = knee_target,
        foot = add(hip, scale(direction, reach)),
        upper_length = upper,
        lower_length = lower,
        clamped = abs(distance - reach) > 1e-7,
    }
end

-- Convert a solved geometric pose into the exact world and local rotations for
-- thigh and knee. An intermediate shin joint may retain its previous rotation:
-- its offset is carried along by the knee world-space delta.
-- Requires knee to be a direct child of thigh; parent_world is thigh's parent.
function M.rotations(hip, knee, foot, solution, parent_world, thigh_world, knee_world)
    local parent_q = normalize_quat(parent_world)
    local thigh_q = normalize_quat(thigh_world)
    local knee_q = normalize_quat(knee_world)
    if parent_q == nil or thigh_q == nil or knee_q == nil or solution == nil then
        return nil, "invalid input rotations"
    end
    local thigh_delta = rotation_between(sub(knee, hip), sub(solution.knee, hip))
    if thigh_delta == nil then return nil, "degenerate thigh rotation" end
    local thigh_new = normalize_quat(mul(thigh_delta, thigh_q))
    local carried_lower = rotate(thigh_delta, sub(foot, knee))
    local knee_delta = rotation_between(carried_lower, sub(solution.foot, solution.knee))
    if knee_delta == nil then return nil, "degenerate knee rotation" end
    local knee_new = normalize_quat(mul(mul(knee_delta, thigh_delta), knee_q))
    return {
        thigh_local = normalize_quat(mul(conjugate(parent_q), thigh_new)),
        knee_local = normalize_quat(mul(conjugate(thigh_new), knee_new)),
        thigh_world = thigh_new,
        knee_world = knee_new,
        thigh_delta = thigh_delta,
        knee_delta = knee_delta,
    }
end

-- Preserve the authored knee/foot goal at a near-miss safety boundary.
-- Scale both world-space correction deltas toward the measured starting pose,
-- then verify the reconstructed knee AND foot. Larger overshoots fail closed.
-- No RE Engine calls and no increase to the caller's angular limit.
function M.limit_near_correction(hip, knee, foot, target, rotations,
                                 parent_world, thigh_world, knee_world,
                                 max_degrees, max_excess, max_residual)
    if not finite_vec(hip) or not finite_vec(knee) or not finite_vec(foot)
        or target == nil or not finite_vec(target.knee) or not finite_vec(target.foot)
        or type(max_degrees) ~= 'number' or max_degrees <= 0 or max_degrees > 180
        or type(max_excess) ~= 'number' or max_excess <= 0 or max_excess > 2
        or type(max_residual) ~= 'number' or max_residual <= 0 or max_residual > .01 then
        return nil, 'invalid correction cap input'
    end
    local parent = normalize_quat(parent_world)
    local thigh = normalize_quat(thigh_world)
    local original_knee = normalize_quat(knee_world)
    local td = rotations and normalize_quat(rotations.thigh_delta)
    local kd = rotations and normalize_quat(rotations.knee_delta)
    if not parent or not thigh or not original_knee or not td or not kd then
        return nil, 'invalid correction quaternion'
    end
    local function degrees(q)
        return 2 * math.deg(math.acos(min(1, abs(q.w))))
    end
    local thigh_degrees, knee_degrees = degrees(td), degrees(kd)
    local worst = max(thigh_degrees, knee_degrees)
    if worst <= max_degrees then return rotations, nil end
    if worst > max_degrees + max_excess then
        return nil, 'correction too far beyond near-limit cap'
    end
    -- A 0.05-degree margin prevents numerical rounding from crossing the guard.
    local factor = (max_degrees - .05) / worst
    local function partial(q)
        if q.w < 0 then q = {w=-q.w,x=-q.x,y=-q.y,z=-q.z} end
        local half = math.acos(min(1, max(-1, q.w)))
        if half < EPS then return {w=1,x=0,y=0,z=0} end
        local ratio = math.sin(half * factor) / math.sin(half)
        return normalize_quat({w=math.cos(half * factor), x=q.x*ratio,
                               y=q.y*ratio, z=q.z*ratio})
    end
    local limited_thigh, limited_knee = partial(td), partial(kd)
    if not limited_thigh or not limited_knee then return nil, 'invalid partial correction' end
    local knee_pos = add(hip, rotate(limited_thigh, sub(knee, hip)))
    local foot_pos = add(knee_pos, rotate(mul(limited_knee, limited_thigh), sub(foot, knee)))
    local knee_error = length(sub(knee_pos, target.knee))
    local foot_error = length(sub(foot_pos, target.foot))
    if knee_error > max_residual or foot_error > max_residual then
        return nil, 'near-limit correction exceeds knee/foot residual cap'
    end
    local new_thigh = normalize_quat(mul(limited_thigh, thigh))
    local new_knee = normalize_quat(mul(mul(limited_knee, limited_thigh), original_knee))
    local result = {
        thigh_local = normalize_quat(mul(conjugate(parent), new_thigh)),
        knee_local = normalize_quat(mul(conjugate(new_thigh), new_knee)),
        thigh_world = new_thigh, knee_world = new_knee,
        thigh_delta = limited_thigh, knee_delta = limited_knee,
        limited = {original_thigh_deg=thigh_degrees, original_knee_deg=knee_degrees,
                   knee_error_m=knee_error, foot_error_m=foot_error},
    }
    if degrees(limited_thigh) > max_degrees or degrees(limited_knee) > max_degrees
        or not result.thigh_local or not result.knee_local then
        return nil, 'near-limit correction numeric guard failed'
    end
    return result
end

-- A frame-relative VMD IK translation in actor-local axes, anchored to
-- a measured world-space foot. Rest/bind coordinates are deliberately not
-- inferred from the source MMD model. Center inheritance is NOT assumed.
function M.target_from_vmd(foot_anchor, sample_anchor, sample, factor, invert_z, actor_rotation)
    if not finite_vec(foot_anchor) or not finite_vec(sample_anchor)
        or not finite_vec(sample) or type(factor) ~= "number"
        or factor ~= factor or factor < 0 or factor > 2 then
        return nil, "invalid VMD target calibration"
    end
    local actor_q = normalize_quat(actor_rotation)
    if actor_q == nil then return nil, "invalid actor world rotation" end
    local delta = scale(sub(sample, sample_anchor), factor)
    if invert_z then delta.z = -delta.z end
    return add(foot_anchor, rotate(actor_q, delta))
end

-- Follow an arbitrary desired foot target as far as the caller's safety
-- budgets permit. Keep the original target intact for residual reporting.
-- A bounded bisection along the current-foot -> target ray gives continuous
-- partial tracking rather than disabling the entire dance at 51 degrees.
-- Return value: { solution, rotations, factor, desired_gap, residual,
--                 thigh_degrees, knee_degrees } or nil, reason.
function M.solve_bounded(hip, knee, foot, target, parent_world, thigh_world,
                         knee_world, max_gap, max_degrees, max_reach_error,
                         pole)
    if not finite_vec(hip) or not finite_vec(knee) or not finite_vec(foot)
        or not finite_vec(target) then
        return nil, "non-finite position"
    end
    if type(max_gap) ~= "number" or max_gap <= 0 or max_gap ~= max_gap
        or type(max_degrees) ~= "number" or max_degrees <= 0
        or max_degrees > 180 or max_degrees ~= max_degrees
        or type(max_reach_error) ~= "number" or max_reach_error < 0
        or max_reach_error ~= max_reach_error then
        return nil, "invalid IK safety budget"
    end
    local offset = sub(target, foot)
    local gap = length(offset)
    local high = gap > max_gap and max_gap / gap or 1.0
    local function candidate(factor)
        local goal = add(foot, scale(offset, factor))
        local solution, reason = M.solve(hip, knee, foot, goal, pole)
        if solution == nil then return nil, reason end
        if length(sub(solution.foot, goal)) > max_reach_error then
            return nil, "target outside leg reach"
        end
        local rotations, rotation_error = M.rotations(
            hip, knee, foot, solution, parent_world, thigh_world, knee_world)
        if rotations == nil then return nil, rotation_error end
        local thigh_angle = 2.0 * math.deg(math.acos(min(1.0, abs(rotations.thigh_delta.w))))
        local knee_angle = 2.0 * math.deg(math.acos(min(1.0, abs(rotations.knee_delta.w))))
        if thigh_angle > max_degrees or knee_angle > max_degrees then
            return nil, "joint correction exceeds angle budget"
        end
        return {
            solution=solution, rotations=rotations, factor=factor,
            desired_gap=gap, residual=length(sub(solution.foot, target)),
            thigh_degrees=thigh_angle, knee_degrees=knee_angle,
        }
    end
    local full, reason = candidate(high)
    if full ~= nil then return full end
    local low = 0.0
    local best = candidate(0.0)
    if best == nil then return nil, "FK starting pose cannot be solved" end
    -- 10 steps yield <1 mm target precision at the normal 40 cm gap bound.
    for _ = 1, 10 do
        local mid = (low + high) * 0.5
        local trial = candidate(mid)
        if trial ~= nil then
            best, low = trial, mid
        else
            high = mid
        end
    end
    return best
end

return M
