"""Isolated offline source pipeline: audited sparse/neutral FK and half-frame IK.

No game access. Preserve the original strict legacy exporter and runtime schemas.
If a source gate rejects, write a complete diagnostic report, never a partial
cache or repaired/clamped-target playback file.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
from tools.pmx_skeleton import Reader as PmxReader
from tools.source_pose import SourcePose, length, minus
from tools.source_motion_policy import audit, validate_binary, POLICY
from tools.vmd_sections import inspect_sections, audit_leg_ik
from tools.source_motion_export import build_frame
from tools.source_leg_ik import resolve_leg, SourceLegError
from tools.pelvis_calibration import normal

ROOT = Path(__file__).resolve().parents[1]
CACHE_SCHEMA = 4
CACHE_ALGORITHM = "audited-sparse-neutral-append-source-fk-half-frames-v1"
LEG_NAMES = {"センター", "左足", "右足", "左ひざ", "右ひざ", "左足首", "右足首", "左足ＩＫ", "右足ＩＫ"}
SIDES = {"L": "左", "R": "右"}
SOURCE_CLAMP_LIMIT = .020


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load_inputs(pmx_path, vmd_path):
    # Same immutable bytes supply the hash, numeric validation and parsers.
    pmx_raw, vmd_raw = pmx_path.read_bytes(), vmd_path.read_bytes()
    records = validate_binary(vmd_raw)
    pmx = PmxReader(pmx_raw).parse()
    from lupa.lua54 import LuaRuntime
    lua = LuaRuntime(encoding=None)
    reader_raw = (ROOT / "autorun/WildsDanceStudio/vmd_reader.lua").read_bytes()
    reader = lua.execute(reader_raw)
    motion = reader[b"parse"](vmd_raw)
    return pmx, motion, reader, dict(pmx_sha256=digest(pmx_raw), vmd_sha256=digest(vmd_raw),
        vmd_bone_records=records, pmx_bytes=len(pmx_raw), vmd_bytes=len(vmd_raw),
        reader_sha256=digest(reader_raw), reader_lua_version="5.4", pmx_name=pmx_path.name, vmd_name=vmd_path.name,
        trailing_sections=inspect_sections(vmd_raw))


def scan_legs(pmx, motion, reader):
    policy = audit(pmx, motion, LEG_NAMES, sparse_local_rest=())
    last = int(motion[b"max_frame"])
    out = dict(policy=policy, requested_samples=2 * last + 1, checked_samples=0, checked_sides=0,
        source_units="PMX model units, not metres", source_clamp_limit=SOURCE_CLAMP_LIMIT,
        maxima={s:dict(goal_clamp=0.0, knee_step=0.0, foot_step=0.0, upper=0.0, lower=0.0) for s in SIDES},
        rejection_counts={s:dict(knee_hinge=0, goal_clamp=0, solve_failure=0) for s in SIDES},
        rejections=[], first_rejection_by_rule={s:{} for s in SIDES}, rejection_rows_dropped=0, status="not_evaluated", approved_for_runtime=False, runtime_eligible=False)
    if not policy["fk_compatible"]:
        return out
    pose = SourcePose(pmx, motion, reader)
    previous, failures = {}, 0
    for index in range(2 * last + 1):
        frame = index * .5
        pose.at(frame)
        for side, prefix in SIDES.items():
            reasons = []
            values = {}
            try:
                solved = resolve_leg(pose, prefix)
                numeric = [solved[k] for k in ("goal_clamp_distance", "upper", "lower", "negative_knee_flex_magnitude_rad")]
                numeric += [v for key in ("knee", "foot") for v in solved[key]]
                if not all(math.isfinite(v) for v in numeric):
                    raise SourceLegError("non-finite source leg solution")
                metrics = out["maxima"][side]
                values = dict(goal_clamp=solved["goal_clamp_distance"], knee_x=solved["negative_knee_flex_magnitude_rad"])
                for key, value in (("goal_clamp", values["goal_clamp"]), ("upper", solved["upper"]), ("lower", solved["lower"])):
                    if value > metrics[key]:
                        metrics[key] = value
                        metrics[key + "_frame"] = frame
                if side in previous:
                    for key in ("knee", "foot"):
                        step = length(minus(solved[key], previous[side][key]))
                        if step > metrics[key + "_step"]:
                            metrics[key + "_step"] = step
                            metrics[key + "_step_frame"] = frame
                previous[side] = solved
                if not solved["flex_magnitude_in_hinge_range"]:
                    reasons.append("knee_hinge")
                if values["goal_clamp"] > SOURCE_CLAMP_LIMIT:
                    reasons.append("goal_clamp")
            except (SourceLegError, ValueError, KeyError) as error:
                reasons.append("solve_failure")
                values["error"] = str(error)
            out["checked_sides"] += 1
            if reasons:
                failures += 1
                row = dict(frame=frame, side=side, reasons=reasons, **values)
                for reason in reasons:
                    out["rejection_counts"][side][reason] += 1
                    if reason not in out["first_rejection_by_rule"][side]:
                        out["first_rejection_by_rule"][side][reason] = row
                if len(out["rejections"]) < 64:
                    out["rejections"].append(row)
                else:
                    out["rejection_rows_dropped"] += 1
        out["checked_samples"] += 1
    for side in SIDES:
        metrics = out["maxima"][side]
        reach = metrics["upper"] + metrics["lower"]
        metrics["goal_clamp_over_leg_reach"] = metrics["goal_clamp"] / reach if reach > 0 else None
    out["rejected_sides"] = failures
    out["status"] = "accepted_source_geometry_only" if not failures else "source_geometry_rejected"
    return out


def _cache(pmx, motion, reader, identity):
    from tools.source_motion_export import TARGET_SOURCE
    rest = SourcePose(pmx).at(0)
    pose = SourcePose(pmx, motion, reader)
    center = rest.bone_world("センター")[0]
    hips = {s:rest.bone_world(p + "足")[0] for s,p in SIDES.items()}
    ik = {s:rest.leg(p)["ik_target"] for s,p in SIDES.items()}
    leg = {s:(rest.leg(p)["upper"], rest.leg(p)["lower"]) for s,p in SIDES.items()}
    unit = sum(sum(v) for v in leg.values()) / 2
    if not math.isfinite(unit) or unit <= 1e-6:
        raise ValueError("invalid PMX source unit")
    qrest = {name:normal(rest.bone_world(name)[1]) for _,name in TARGET_SOURCE}
    last = int(motion[b"max_frame"])
    frames = [build_frame(pose, rest, center, hips, ik, qrest, unit, index * .5) for index in range(2 * last + 1)]
    return dict(schema_version=CACHE_SCHEMA, algorithm=CACHE_ALGORITHM, source_policy=POLICY,
        source_pmx_sha256=identity["pmx_sha256"], source_vmd_sha256=identity["vmd_sha256"],
        source_unit_pmx=unit, max_frame=last, step_frames=.5, sample_count=len(frames), frames=frames,
        source_leg_lengths_norm={s:dict(upper=u/unit,lower=l/unit) for s,(u,l) in leg.items()},
        source_only=True, approved_for_runtime=False, runtime_eligible=False,
        limitations="source-only draft; analytic IK, not full PMX CCD; no morph evaluation, switched-IK playback, physics, Toe or target rig")


def analyze_source(pmx, motion, reader, identity, generate_cache=True):
    full_policy = audit(pmx, motion)
    sections = identity.get("trailing_sections", {"ik_states":[]})
    ik_policy = audit_leg_ik(sections, int(motion[b"max_frame"]))
    if ik_policy["analytic_leg_ik_compatible"]:
        leg_scan = scan_legs(pmx, motion, reader)
    else:
        leg_scan = dict(status="not_evaluated_authored_leg_ik_disabled", checked_samples=0,
                        checked_sides=0, requested_samples=2*int(motion[b"max_frame"])+1)
    report = dict(schema_version=1, kind="source-motion-pipeline-preflight", inputs=identity,
        source_range=[0,int(motion[b"max_frame"])], step_frames=.5, policy=full_policy,
        leg_scan=leg_scan, ik_state_policy=ik_policy, cache_generated=False, status="source_preflight_rejected",
        target_rig_bound=False, approved_for_runtime=False, runtime_eligible=False,
        assumptions=["Unkeyed declared intermediates retain local rest and animated parent FK.",
                     "Append transforms accepted only with provably neutral donors or zero ratio.",
                     "Fixed-axis key mismatch is rejected, not projected or repaired.",
                     "Analytic leg IK is approximate, uses original source clamp/hinge gates.",
                     "Explicit leg IK disable rejects analytic mode; Toe switches, morphs and physics not evaluated."])
    cache = None
    if (full_policy["fk_compatible"] and ik_policy["analytic_leg_ik_compatible"]
            and leg_scan["status"] == "accepted_source_geometry_only"):
        report["status"] = "source_preflight_accepted_offline_only"
        if generate_cache:
            cache = _cache(pmx, motion, reader, identity)
            report["cache_generated"] = True
    return report, cache


def analyze(pmx_path, vmd_path, generate_cache=True):
    return analyze_source(*load_inputs(pmx_path, vmd_path), generate_cache=generate_cache)


def export(pmx_path, vmd_path, output):
    if output.exists():
        raise FileExistsError(output)
    report, cache = analyze(pmx_path, vmd_path)
    # Nothing is published until complete numeric analysis finishes.
    output.mkdir(parents=True, exist_ok=False)
    paths = []
    if cache is not None:
        path = output / "source-cache.json"
        path.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
        paths.append(path)
    path = output / "preflight.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    paths.append(path)
    manifest = dict(schema_version=1, kind="offline-source-motion-pipeline-export", status=report["status"],
        cache_generated=report["cache_generated"], inputs=report["inputs"], approved_for_runtime=False, runtime_eligible=False,
        files=[dict(file=p.name,bytes=p.stat().st_size,sha256=digest(p.read_bytes())) for p in paths])
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pmx", type=Path)
    parser.add_argument("vmd", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = export(args.pmx,args.vmd,args.output)
    print(args.output / "preflight.json")
    print(report["status"])
