"""Bake an isolated, current-hunter VMD retarget candidate without replacing validated files.

The PMX is read locally for its skeleton only; no mesh, texture, or PMX data
is copied into the output. An immutable read-only hunter snapshot accompanies
this candidate so later resets cannot silently change its provenance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from tools.leg_motion_export import bake_motion as bake_legs
from tools.pelvis_motion_export import bake_motion as bake_pelvis
from tools.upper_motion_export import bake_motion as bake_upper
from tools.upper_snapshot_export import bake_snapshots
from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe
from tools.retarget_preview import RetargetPreview
from tools.pelvis_calibration import PelvisPreview
from tools.upper_calibration import UpperPreview
from tools.source_pose import load_vmd

# Deliberately less than one millimetre of requested goal displacement.
MAX_GOAL_CLAMP_M = 0.001
FILES = {
    "legs": "retarget_legs_live_30fps.tsv",
    "pelvis": "retarget_pelvis_live_30fps.tsv",
    "snapshots": "upper_snapshots_live.tsv",
    "upper": "upper_motion_live_30fps.tsv",
    "rest": "rest_live.tsv",
    "manifest": "full_live_manifest.json",
}


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build(pmx_path: Path, vmd_path: Path, rest_path: Path):
    rest_bytes = rest_path.read_bytes()
    probe = parse_probe(rest_path)
    pmx = read_pmx_skeleton(pmx_path)
    motion, reader = load_vmd(vmd_path)
    maximum = motion[b"max_frame"]
    legs = RetargetPreview(pmx, probe, motion, reader, MAX_GOAL_CLAMP_M)
    clamps = []
    for frame in range(maximum + 1):
        for side, sample in legs.frame(frame).items():
            if sample["goal_clamp_m"] > 0:
                clamps.append({"frame": frame, "side": side,
                               "meters": round(sample["goal_clamp_m"], 9)})
    pelvis = PelvisPreview(pmx, probe, motion, reader, MAX_GOAL_CLAMP_M)
    outputs = {
        "legs": bake_legs(legs, maximum),
        "pelvis": bake_pelvis(pelvis, maximum),
        "snapshots": bake_snapshots(UpperPreview(pmx, probe, motion, reader)),
    }
    with tempfile.TemporaryDirectory() as td:
        static_path, pelvis_path = Path(td) / "static.tsv", Path(td) / "pelvis.tsv"
        static_path.write_text(outputs["snapshots"], encoding="utf-8")
        pelvis_path.write_text(outputs["pelvis"], encoding="utf-8")
        outputs["upper"] = bake_upper(pmx, motion, reader, static_path, pelvis_path, maximum)
    outputs["rest"] = rest_bytes.decode("utf-8")
    metadata = {
        "description": "Current hunter, opt-in approximate PMX retarget candidate",
        "frames": maximum + 1,
        "max_goal_clamp_m": MAX_GOAL_CLAMP_M,
        "goal_clamps": clamps,
        "source_sha256": {"pmx": sha256(pmx_path.read_bytes()),
                          "vmd": sha256(vmd_path.read_bytes()),
                          "rest": sha256(rest_bytes)},
        "outputs_sha256": {key: sha256(text.encode("utf-8"))
                           for key, text in outputs.items()},
        "leg_lengths_m": {side: {"upper": legs.sides[side]["upper_m"],
                                 "lower": legs.sides[side]["lower_m"]}
                          for side in ("L", "R")},
    }
    outputs["manifest"] = json.dumps(metadata, indent=2, ensure_ascii=False) + "\n"
    return outputs, metadata


def save_new(outputs: dict[str, str], directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    # Refuse accidental replacement of ANY existing variant artifact.
    for key, name in FILES.items():
        path = directory / name
        if path.exists() and path.read_bytes() != outputs[key].encode("utf-8"):
            raise FileExistsError(f"existing live candidate differs: {path}")
    for key, name in FILES.items():
        path = directory / name
        if not path.exists():
            with path.open("x", encoding="utf-8", newline="\n") as f:
                f.write(outputs[key])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path)
    cli.add_argument("vmd", type=Path)
    cli.add_argument("rest", type=Path)
    cli.add_argument("output_dir", type=Path)
    args = cli.parse_args()
    outputs, metadata = build(args.pmx, args.vmd, args.rest)
    save_new(outputs, args.output_dir)
    print(f"Baked {metadata['frames']} frames; {len(metadata['goal_clamps'])} bounded foot-goal projections; "
          f"maximum {max((c['meters'] for c in metadata['goal_clamps']), default=0):.6f} m")
    for key, name in FILES.items():
        print(key, args.output_dir / name)


if __name__ == "__main__":
    main()
