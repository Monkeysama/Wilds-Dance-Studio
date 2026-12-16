"""Export target-independent PMX/VMD source-motion numbers (no PMX asset data).

Approximate two-bone source IK and simplified PMX FK only. This local cache is
NOT MMD-exact and is NOT a playable hunter bake. Never package user inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.source_pose import SourcePose, load_vmd, length, minus, plus, quat_mul
from tools.source_leg_ik import resolve_leg
from tools.pelvis_calibration import inverse, normal
from tools.upper_calibration import MAPPING

SIDES = {"L": "左", "R": "右"}
TARGET_SOURCE = (("Hip", "下半身"), ("Spine_0", "上半身"),
                 *((target, source) for target, source, _ in MAPPING))
# Parent/child pairs whose source segment direction determines target local axis.
ARM_SEGMENTS = (("L_Shoulder", "L_UpperArm", "左肩", "左腕"),
                ("L_UpperArm", "L_Forearm", "左腕", "左ひじ"),
                ("L_Forearm", "L_Hand", "左ひじ", "左手首"),
                ("R_Shoulder", "R_UpperArm", "右肩", "右腕"),
                ("R_UpperArm", "R_Forearm", "右腕", "右ひじ"),
                ("R_Forearm", "R_Hand", "右ひじ", "右手首"))
SCHEMA = 3
ALGORITHM = "pmx-vmd-source-fk-analytic-ik-goals-arm-directions-v3"


def _midpoint(lhs, rhs):
    return tuple((a + b) * .5 for a, b in zip(lhs, rhs))


def _divide(values, unit):
    return [v / unit for v in values]


def _finite(values):
    if not all(math.isfinite(x) for x in values):
        raise ValueError("non-finite source motion")
    return values


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_source(pmx: dict, motion) -> None:
    bone_names = {bone["name"] for bone in pmx["bones"]}
    required = {"センター", "左足", "右足", "左足首", "右足首",
                "左足ＩＫ", "右足ＩＫ", "左ひざ", "右ひざ"}
    required.update(source for _, source in TARGET_SOURCE)
    required.update(name for _, _, parent, child in ARM_SEGMENTS for name in (parent, child))
    missing = required - bone_names
    if missing:
        raise ValueError(f"missing PMX source bones: {sorted(missing)}")
    for name in ("腰", "腰キャンセル左", "腰キャンセル右"):
        if name in bone_names and motion[b"bones"][name.encode("cp932")] is not None:
            raise ValueError(f"animated PMX inherit/cancel unsupported: {name}")


def build_frame(animated: SourcePose, source_rest: SourcePose, center_rest,
                hip_rest, ik_rest, source_quat_rest, unit: float,
                frame: float) -> dict:
    """Build one exact VMD-reader sample for integer or half-integer frames."""
    animated.at(frame)
    left = animated.bone_world("左足")[0]
    right = animated.bone_world("右足")[0]
    mean_hip = _midpoint(left, right)
    item = {"frame": frame,
            "center_delta_norm": _finite(_divide(minus(animated.bone_world("センター")[0],
                                                   center_rest), unit)),
            "hip_midpoint_delta_norm": _finite(_divide(minus(mean_hip,
                _midpoint(hip_rest["L"], hip_rest["R"])), unit)),
            "legs": {}, "world_rotation_delta": {}, "arm_segment_direction": {}}
    for side, prefix in SIDES.items():
        solved = resolve_leg(animated, prefix)
        if not solved["flex_magnitude_in_hinge_range"]:
            raise ValueError(f"source knee hinge unsupported at frame {frame} {side}")
        if solved["goal_clamp_distance"] > .02:
            raise ValueError(f"source IK clamp too large at frame {frame} {side}")
        item["legs"][side] = {
            "hip_delta_norm": _finite(_divide(minus(solved["hip"], hip_rest[side]), unit)),
            "ik_target_delta_norm": _finite(_divide(minus(animated.leg(prefix)["ik_target"],
                                                         ik_rest[side]), unit)),
            "knee_pole_direction": _finite(list(solved["knee_pole"])),
            "knee_from_hip_norm": _finite(_divide(minus(solved["knee"], solved["hip"]), unit)),
            "foot_from_hip_norm": _finite(_divide(minus(solved["foot"], solved["hip"]), unit)),
            "upper_norm": solved["upper"] / unit,
            "lower_norm": solved["lower"] / unit,
            "ik_clamp_norm": solved["goal_clamp_distance"] / unit,
        }
    for target, source in TARGET_SOURCE:
        world = normal(animated.bone_world(source)[1])
        delta = normal(quat_mul(world, inverse(source_quat_rest[source])))
        if delta[0] < 0:
            delta = tuple(-v for v in delta)
        item["world_rotation_delta"][target] = _finite(list(delta))
    for target, _, parent, child in ARM_SEGMENTS:
        direction = minus(animated.bone_world(child)[0], animated.bone_world(parent)[0])
        magnitude = length(direction)
        if not math.isfinite(magnitude) or magnitude <= 1e-7:
            raise ValueError(f"degenerate source arm segment at frame {frame}: {target}")
        item["arm_segment_direction"][target] = _finite(_divide(direction, magnitude))
    return item


def build_cache(pmx: dict, motion, reader, pmx_sha: str, vmd_sha: str,
                frames: tuple[int, ...] | None = None) -> dict:
    validate_source(pmx, motion)
    source_rest = SourcePose(pmx).at(0)
    animated = SourcePose(pmx, motion, reader)
    center_rest = source_rest.bone_world("センター")[0]
    hip_rest = {side: source_rest.bone_world(prefix + "足")[0]
                for side, prefix in SIDES.items()}
    ik_rest = {side: source_rest.leg(prefix)["ik_target"]
               for side, prefix in SIDES.items()}
    rest_leg = {side: (length(minus(source_rest.bone_world(prefix + "足")[0],
                                  source_rest.bone_world(prefix + "ひざ")[0])),
                       length(minus(source_rest.bone_world(prefix + "ひざ")[0],
                                    source_rest.bone_world(prefix + "足首")[0])))
                for side, prefix in SIDES.items()}
    unit = sum(sum(pair) for pair in rest_leg.values()) / 2
    if not math.isfinite(unit) or unit <= 1e-6:
        raise ValueError("invalid PMX source leg length")
    source_quat_rest = {source: normal(source_rest.bone_world(source)[1])
                        for source in {name for _, name in TARGET_SOURCE}}
    max_frame = motion[b"max_frame"]
    if frames is None:
        frame_ids = tuple(range(max_frame + 1))
    else:
        frame_ids = tuple(frames)
        if not frame_ids or any(not isinstance(i, int) or i < 0 or i > max_frame for i in frame_ids):
            raise ValueError("invalid source frame selection")
    output = []
    for frame in frame_ids:
        output.append(build_frame(animated, source_rest, center_rest, hip_rest,
                                  ik_rest, source_quat_rest, unit, frame))
    return {"schema_version": SCHEMA, "algorithm": ALGORITHM,
            "source_pmx_sha256": pmx_sha, "source_vmd_sha256": vmd_sha,
            "source_unit_pmx": unit, "max_frame": max_frame,
            "source_leg_lengths_norm": {side: {"upper": pair[0] / unit, "lower": pair[1] / unit}
                                        for side, pair in rest_leg.items()},
            "limitations": "simplified PMX FK; approximate analytic leg IK; no inherit/toe IK/physics; not a playable bake",
            "frames": output}


def export(pmx_path: Path, vmd_path: Path, output_path: Path, profile_path: Path) -> dict:
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    pmx_sha, vmd_sha = _sha(pmx_path), _sha(vmd_path)
    if pmx_sha != profile["source"]["pmx_sha256"] or vmd_sha != profile["vmd"]["sha256"]:
        raise ValueError("PMX/VMD source hash differs from validated profile")
    motion, reader = load_vmd(vmd_path)
    cache = build_cache(read_pmx_skeleton(pmx_path), motion, reader, pmx_sha, vmd_sha)
    encoded = (json.dumps(cache, ensure_ascii=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    if output_path.exists():
        if output_path.read_bytes() != encoded:
            raise FileExistsError(f"source cache exists with different bytes: {output_path}")
        return cache
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(encoded)
    return cache


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path)
    cli.add_argument("vmd", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--profile", type=Path, default=Path("profiles/dance-current-hunter.json"))
    args = cli.parse_args()
    cache = export(args.pmx, args.vmd, args.output, args.profile)
    print(f"Source-only cache: {len(cache['frames'])} frames, source unit {cache['source_unit_pmx']:.6f} PMX units, no target rig")


if __name__ == "__main__":
    main()
