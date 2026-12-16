"""Read-only, approximate VMD foot-goal retarget diagnostics.

This does not evaluate PMX inherit/physics/IK constraints or write hunter joints.
Source foot IK controls are sampled from VMD; target rest joint positions come
from a local REFramework read-only snapshot. Actor rotation is held fixed here.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import leg_calibration, parse_probe
from tools.source_pose import SourcePose, dot, length, minus, plus, quat_rotate, load_vmd
from tools.source_leg_ik import resolve_leg


def mirror_z(v):
    return v[0], v[1], -v[2]


def scaled(v, amount):
    return tuple(amount * component for component in v)


def unit(v):
    size = length(v)
    if not math.isfinite(size) or size < 1e-7:
        raise ValueError("degenerate target leg")
    return scaled(v, 1 / size)


def target_knee(hip, foot, source_pole, upper, lower):
    """Fit target segment lengths around goal with mapped source knee pole."""
    direction = unit(minus(foot, hip))
    distance = length(minus(foot, hip))
    if distance >= upper + lower - 1e-5 or distance <= abs(upper - lower) + 1e-5:
        raise ValueError("foot goal outside target leg workspace")
    pole = minus(source_pole, scaled(direction, dot(source_pole, direction)))
    pole = unit(pole)
    along = (upper * upper - lower * lower + distance * distance) / (2 * distance)
    off = math.sqrt(max(0.0, upper * upper - along * along))
    return plus(plus(hip, scaled(direction, along)), scaled(pole, off))


class RetargetPreview:
    def __init__(self, pmx, probe, motion, reader, max_goal_clamp_m=0.0):
        if not math.isfinite(max_goal_clamp_m) or not 0 <= max_goal_clamp_m <= 0.001:
            raise ValueError("foot goal clamp must be between 0 and 1 mm")
        self.max_goal_clamp_m = max_goal_clamp_m
        self.probe = probe
        self.pose = SourcePose(pmx, motion, reader)
        rest = SourcePose(pmx).at(0)
        self.sides = {}
        for side, mmd_side in (("L", "左"), ("R", "右")):
            calibration = leg_calibration(pmx, probe, side)
            source = calibration["source"]
            target = calibration["target"]
            source_reach = length(minus(source["hip"], source["knee"])) + length(
                minus(source["knee"], source["foot"]))
            target_reach = length(minus(target["hip"], target["knee"])) + length(
                minus(target["knee"], target["foot"]))
            target_upper = length(minus(target["hip"], target["knee"]))
            target_lower = length(minus(target["knee"], target["foot"]))
            self.sides[side] = {
                "mmd_side": mmd_side,
                "scale": target_reach / source_reach,
                "reach_m": target_reach,
                "upper_m": target_upper,
                "lower_m": target_lower,
                "target_rest_hip": target["hip"],
                "target_rest_foot": target["foot"],
                "source_rest_hip": rest.leg(mmd_side)["hip"],
                "source_rest_ik": rest.leg(mmd_side)["ik_target"],
            }

    def frame(self, frame):
        self.pose.at(frame)
        result = {}
        for side, config in self.sides.items():
            source = self.pose.leg(config["mmd_side"])
            source_ik = resolve_leg(self.pose, config["mmd_side"])
            def project_delta(delta):
                return quat_rotate(self.probe["actor_rotation"],
                                   scaled(mirror_z(delta), config["scale"]))
            hip = plus(config["target_rest_hip"], project_delta(
                minus(source["hip"], config["source_rest_hip"])))
            goal = plus(config["target_rest_foot"], project_delta(
                minus(source["ik_target"], config["source_rest_ik"])))
            requested_reach = length(minus(goal, hip))
            reach_limit = config["upper_m"] + config["lower_m"]
            clamp_m = 0.0
            # Current-hunter variant only: project sub-millimetre unreachable
            # foot goals just inside the two-bone workspace. Default remains
            # strict, preserving the original tested bake bit-for-bit.
            if self.max_goal_clamp_m and requested_reach >= reach_limit - 1e-5:
                safe_reach = reach_limit - 2e-5
                clamp_m = requested_reach - safe_reach
                if clamp_m > self.max_goal_clamp_m:
                    raise ValueError(f"foot goal clamp {clamp_m:.6f} m exceeds budget")
                goal = plus(hip, scaled(unit(minus(goal, hip)), safe_reach))
            reach = length(minus(goal, hip))
            pole = quat_rotate(self.probe["actor_rotation"],
                               mirror_z(source_ik["knee_pole"]))
            knee = target_knee(hip, goal, pole,
                               config["upper_m"], config["lower_m"])
            result[side] = {
                "knee_world": knee,
                "knee_relative_to_hip_m": minus(knee, hip),
                "foot_relative_to_hip_m": minus(goal, hip),
                "hip_world": hip,
                "foot_goal_world": goal,
                "scale_m_per_pmx": config["scale"],
                "leg_reach_m": config["reach_m"],
                "hip_to_goal_m": reach,
                "reach_excess_m": max(0.0, requested_reach - config["reach_m"]),
                "goal_clamp_m": clamp_m,
                "foot_goal_from_rest_m": length(minus(goal, config["target_rest_foot"])),
                "source_fk_to_ik_m": source["fk_to_target"] * config["scale"],
                "source_negative_knee_flex_magnitude_rad": source_ik["negative_knee_flex_magnitude_rad"],
            }
        return result

    def scan(self, max_frame, sample_frames=(0, 142.5, 309, 317.5, 1078)):
        total = int(max_frame) + 1
        summary = {side: {"unreachable_frames": 0, "max_reach_excess_m": 0.0,
                          "max_foot_goal_from_rest_m": 0.0,
                          "max_source_fk_to_ik_m": 0.0,
                          "max_goal_jump_m_per_frame": 0.0,
                          "max_knee_jump_m_per_frame": 0.0}
                   for side in self.sides}
        previous = {}
        for frame in range(total):
            sample = self.frame(frame)
            for side, values in sample.items():
                row = summary[side]
                row["unreachable_frames"] += int(values["reach_excess_m"] > 0.001)
                for key in ("reach_excess_m", "foot_goal_from_rest_m", "source_fk_to_ik_m"):
                    max_key = "max_" + key
                    row[max_key] = max(row[max_key], values[key])
                if side in previous:
                    row["max_goal_jump_m_per_frame"] = max(
                        row["max_goal_jump_m_per_frame"],
                        length(minus(values["foot_goal_world"], previous[side])))
                    row["max_knee_jump_m_per_frame"] = max(
                        row["max_knee_jump_m_per_frame"],
                        length(minus(values["knee_world"], previous[side + "_knee"])))
                previous[side] = values["foot_goal_world"]
                previous[side + "_knee"] = values["knee_world"]
        return {
            "frames": total,
            "limitations": "Approximate two-bone source IK (not PMX CCD), no physics/inherit; target anatomical joint positions only; fixed actor transform",
            "summary": summary,
            "samples": {str(frame): self.frame(frame) for frame in sample_frames
                        if 0 <= frame <= max_frame},
        }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path)
    cli.add_argument("vmd", type=Path)
    cli.add_argument("probe", type=Path)
    args = cli.parse_args()
    motion, reader = load_vmd(args.vmd)
    preview = RetargetPreview(read_pmx_skeleton(args.pmx), parse_probe(args.probe),
                              motion, reader)
    print(json.dumps(preview.scan(motion[b"max_frame"]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
