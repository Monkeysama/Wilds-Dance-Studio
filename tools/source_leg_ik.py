"""Approximate, read-only PMX two-bone leg IK in source model space.

Uses the VMD-sampled IK handle and the FK knee as the bend-pole. Preserves
PMX segment lengths and checks a hinge *magnitude* heuristic, but is not a
full MMD CCD solver (the local knee X rotation and inherit/physics/toe IK
are not evaluated).
"""
from __future__ import annotations

import math

from tools.source_pose import SourcePose, dot, length, minus, plus


class SourceLegError(ValueError):
    pass


def scale(v, factor):
    return tuple(x * factor for x in v)


def normalized(v):
    n = length(v)
    if not math.isfinite(n) or n < 1e-8:
        raise SourceLegError("degenerate leg vector")
    return scale(v, 1 / n)


def resolve_leg(pose: SourcePose, side: str):
    if side not in ("左", "右"):
        raise SourceLegError("side must be 左 or 右")
    by_name = pose.by_name
    try:
        ik = by_name[side + "足ＩＫ"]
        knee_bone = by_name[side + "ひざ"]
        thigh_bone = by_name[side + "足"]
        foot_bone = by_name[side + "足首"]
    except KeyError as err:
        raise SourceLegError(f"missing PMX leg bone: {err}") from err
    ik_meta = ik.get("ik")
    if (ik_meta is None or ik_meta["effector"] != foot_bone["id"]
            or [link["bone"] for link in ik_meta["links"]] !=
            [knee_bone["id"], thigh_bone["id"]]):
        raise SourceLegError("unsupported PMX leg IK chain")
    knee_limits = ik_meta["links"][0]
    if ("min" not in knee_limits or "max" not in knee_limits
            or knee_limits["min"][0] >= knee_limits["max"][0]
            or any(abs(x) > 1e-5 for x in
                   (*knee_limits["min"][1:], *knee_limits["max"][1:]))):
        raise SourceLegError("unsupported PMX knee hinge constraint")
    leg = pose.leg(side)
    hip, fk_knee, fk_foot = leg["hip"], leg["knee"], leg["fk_ankle"]
    goal = leg["ik_target"]
    upper, lower = leg["upper"], leg["lower"]
    to_goal = minus(goal, hip)
    distance = length(to_goal)
    direction = normalized(to_goal)
    margin = max(1e-5, min(upper, lower) * 1e-5)
    reach = max(abs(upper - lower) + margin,
                min(distance, upper + lower - margin))
    actual_goal = plus(hip, scale(direction, reach))
    # FK knee gives the bend direction for this frame, not an arbitrary
    # world-axis pole. A straight-leg singularity is an explicit failure.
    fk_relative = minus(fk_knee, hip)
    knee_pole = minus(fk_relative, scale(direction, dot(fk_relative, direction)))
    pole_direction = normalized(knee_pole)
    along = (upper * upper - lower * lower + reach * reach) / (2 * reach)
    off = math.sqrt(max(0.0, upper * upper - along * along))
    solved_knee = plus(plus(hip, scale(direction, along)),
                       scale(pole_direction, off))
    upper_direction = normalized(minus(solved_knee, hip))
    lower_direction = normalized(minus(actual_goal, solved_knee))
    flex = math.acos(max(-1.0, min(1.0, dot(upper_direction, lower_direction))))
    estimated_knee_x = -flex
    flex_magnitude_in_hinge_range = (knee_limits["min"][0] - 1e-4 <= estimated_knee_x
                         <= knee_limits["max"][0] + 1e-4)
    return {
        "hip": hip,
        "knee": solved_knee,
        "foot": actual_goal,
        "requested_foot": goal,
        "foot_ik_rotation_wxyz": leg["ik_rotation_wxyz"],
        "upper": upper,
        "lower": lower,
        "knee_pole": pole_direction,
        "negative_knee_flex_magnitude_rad": estimated_knee_x,
        "flex_magnitude_in_hinge_range": flex_magnitude_in_hinge_range,
        "goal_clamp_distance": length(minus(goal, actual_goal)),
        "fk_knee_correction": length(minus(fk_knee, solved_knee)),
        "fk_foot_correction": length(minus(fk_foot, actual_goal)),
        "method": "two-bone analytic approximation; not PMX CCD",
    }
