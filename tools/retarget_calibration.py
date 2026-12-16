"""Pure-Python, read-only PMX→MHWS bind-pose calibration diagnostics.

Inputs are the user's local PMX skeleton and `MHWS_VMD_RestProbe.tsv` emitted
by the read-only REFramework probe. No runtime joint writes occur here.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.source_pose import plus, minus, dot, length, quat_mul, quat_rotate


class CalibrationError(ValueError):
    pass


def unit(v):
    d = length(v)
    if d < 1e-7 or not math.isfinite(d):
        raise CalibrationError("degenerate skeleton vector")
    return tuple(x/d for x in v)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1],
            a[2]*b[0]-a[0]*b[2],
            a[0]*b[1]-a[1]*b[0])


def scaled(v, factor):
    return tuple(x*factor for x in v)


def basis(hip, knee, foot):
    """Right-handed (chain/down, pole/bend, transverse) basis."""
    down = unit(minus(foot, hip))
    knee_from_hip = minus(knee, hip)
    bend = unit(minus(knee_from_hip, scaled(down, dot(knee_from_hip, down))))
    transverse = unit(cross(down, bend))
    return down, bend, transverse


def map_direction(vector, source_basis, target_basis):
    return tuple(sum(dot(vector, source_axis)*target_axis[i]
                     for source_axis, target_axis in zip(source_basis, target_basis))
                 for i in range(3))


def _decode_floats(columns):
    if any(value == "nil" for value in columns):
        return None
    values = tuple(float(x) for x in columns)
    if not all(math.isfinite(x) for x in values):
        raise CalibrationError("non-finite probe value")
    return values


def parse_probe(path: Path | str):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if len(lines) < 5 or not lines[0].startswith("# MHWS VMD retarget"):
        raise CalibrationError("not a rest calibration probe")
    try:
        actor_position = _decode_floats(lines[1].split("=")[1].split("\t"))
        actor_rotation = _decode_floats(lines[2].split("=")[1].split("\t"))
    except (IndexError, TypeError, ValueError) as err:
        raise CalibrationError("invalid actor transform in probe") from err
    if actor_position is None or actor_rotation is None:
        raise CalibrationError("actor transform unavailable")
    expected_cols = ["name", "parent", "base_px", "base_py", "base_pz",
                     "base_qw", "base_qx", "base_qy", "base_qz",
                     "world_px", "world_py", "world_pz",
                     "world_qw", "world_qx", "world_qy", "world_qz"]
    if lines[3].split("\t") != expected_cols:
        raise CalibrationError("probe column schema mismatch")
    joints = {}
    for line in lines[4:]:
        columns = line.split("\t")
        if len(columns) != len(expected_cols):
            raise CalibrationError(f"malformed joint row with {len(columns)} columns")
        name, parent = columns[:2]
        if name in joints:
            raise CalibrationError(f"duplicate joint {name}")
        joints[name] = {
            "parent": parent,
            "base_position": _decode_floats(columns[2:5]),
            "base_rotation": _decode_floats(columns[5:9]),
            "world_position": _decode_floats(columns[9:12]),
            "world_rotation": _decode_floats(columns[12:16]),
        }
    return {"actor_position": actor_position, "actor_rotation": actor_rotation,
            "joints": joints}


def rest_world(name: str, probe: dict, cache=None, visiting=None):
    if cache is None:
        cache = {}
    if visiting is None:
        visiting = set()
    if name in cache:
        return cache[name]
    if name in visiting:
        raise CalibrationError(f"joint parent cycle at {name}")
    joint = probe["joints"].get(name)
    if joint is None:
        raise CalibrationError(f"missing ancestor joint {name}")
    local_pos, local_rot = joint["base_position"], joint["base_rotation"]
    if local_pos is None or local_rot is None:
        raise CalibrationError(f"missing rest transform {name}")
    visiting.add(name)
    if joint["parent"] == "<none>":
        parent_pos, parent_rot = probe["actor_position"], probe["actor_rotation"]
    else:
        parent_pos, parent_rot = rest_world(joint["parent"], probe, cache, visiting)
    result = plus(parent_pos, quat_rotate(parent_rot, local_pos)), quat_mul(parent_rot, local_rot)
    cache[name] = result
    visiting.remove(name)
    return result


def angle_deg(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(a), unit(b))))))


def leg_calibration(pmx: dict, probe: dict, side: str):
    if side not in ("L", "R"):
        raise CalibrationError("side must be L or R")
    pmx_by_name = {bone["name"]: bone for bone in pmx["bones"]}
    source_side = "左" if side == "L" else "右"
    names = [source_side + part for part in ("足", "ひざ", "足首")]
    try:
        src = [pmx_by_name[name]["position"] for name in names]
    except KeyError as err:
        raise CalibrationError(f"PMX missing source bone {err}") from err
    dst = [rest_world(side + "_" + part, probe)[0]
           for part in ("Thigh", "Knee", "Foot")]
    source_upper = length(minus(src[1], src[0]))
    source_lower = length(minus(src[2], src[1]))
    target_upper = length(minus(dst[1], dst[0]))
    target_lower = length(minus(dst[2], dst[1]))
    src_basis = basis(*src)
    actor_quat = probe["actor_rotation"]
    norm = math.sqrt(sum(value * value for value in actor_quat))
    if norm < 1e-7 or not math.isfinite(norm):
        raise CalibrationError("invalid actor rotation")
    actor_inverse = tuple(value / norm if index == 0 else -value / norm
                          for index, value in enumerate(actor_quat))
    target_actor_local = [quat_rotate(actor_inverse,
                          minus(position, probe["actor_position"])) for position in dst]
    dst_basis = basis(*target_actor_local)
    # These are *candidates*, not a fitted mapping. Unlike mapping both knees
    # into one another, they can report a nonzero orientation disagreement.
    candidates = {}
    for name, z_sign in (("identity", 1), ("mirror_z", -1)):
        source_down = (src_basis[0][0], src_basis[0][1], z_sign * src_basis[0][2])
        source_bend = (src_basis[1][0], src_basis[1][1], z_sign * src_basis[1][2])
        candidates[name] = {
            "chain_angle_deg": angle_deg(source_down, dst_basis[0]),
            "bend_angle_deg": angle_deg(source_bend, dst_basis[1]),
        }
    world_samples = [probe["joints"][side + "_" + part]["world_position"]
                     for part in ("Thigh", "Knee", "Foot")]
    snapshot_deltas = [length(minus(measured, rest)) if measured is not None else None
                       for measured, rest in zip(world_samples, dst)]
    return {
        "source": {"hip": src[0], "knee": src[1], "foot": src[2]},
        "target": {"hip": dst[0], "knee": dst[1], "foot": dst[2]},
        "upper_scale": target_upper / source_upper,
        "lower_scale": target_lower / source_lower,
        "candidate_axis_angles": candidates,
        "snapshot_vs_rest_m": snapshot_deltas,
        "source_basis": src_basis, "target_actor_local_basis": dst_basis,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path, help="Local PMX; read-only and never copied")
    cli.add_argument("probe", type=Path, help="REFramework rest-probe TSV")
    args = cli.parse_args()
    from tools.pmx_skeleton import read_pmx_skeleton
    pmx = read_pmx_skeleton(args.pmx)
    probe = parse_probe(args.probe)
    results = {side: leg_calibration(pmx, probe, side) for side in ("L", "R")}
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
