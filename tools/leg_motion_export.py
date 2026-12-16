"""Bake local-only VMD source-PMX → hunter two-leg geometry for 30 FPS.

No PMX vertices, textures, or model file are written. The output contains
only actor-local knee/ankle offsets and bind lengths, for an opt-in runtime
leg playback experiment after validation.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe
from tools.retarget_preview import RetargetPreview
from tools.source_pose import load_vmd, quat_rotate

SIDES = ("L", "R")
CHANNELS = ("knee_x", "knee_y", "knee_z", "foot_x", "foot_y", "foot_z")


def bake_motion(preview: RetargetPreview, max_frame: int):
    if not isinstance(max_frame, int) or not 0 <= max_frame <= 200_000:
        raise ValueError("invalid VMD maximum frame")
    q = preview.probe["actor_rotation"]
    norm = math.sqrt(sum(x*x for x in q))
    if not math.isfinite(norm) or norm < 1e-7:
        raise ValueError("invalid actor rotation")
    inverse = tuple(x/norm if index == 0 else -x/norm
                    for index,x in enumerate(q))
    expected_columns = ["frame"] + [f"{side}_{key}" for side in SIDES for key in CHANNELS]
    lines = ["# MHWS VMD approximate two-leg actor-local bake v1",
             "# VMD 30 FPS; approximate PMX IK, no ankle orientation/toe IK/physics",
             f"# lengths L={preview.sides['L']['upper_m']:.8f},{preview.sides['L']['lower_m']:.8f}"
             f" R={preview.sides['R']['upper_m']:.8f},{preview.sides['R']['lower_m']:.8f}",
             "\t".join(expected_columns)]
    previous = {}
    for frame in range(max_frame+1):
        samples = preview.frame(frame)
        record = [str(frame)]
        for side in SIDES:
            sample = samples[side]
            knee = quat_rotate(inverse, sample["knee_relative_to_hip_m"])
            foot = quat_rotate(inverse, sample["foot_relative_to_hip_m"])
            if not all(math.isfinite(x) for x in (*knee,*foot)):
                raise ValueError(f"non-finite bake frame {frame}")
            if side in previous and max(math.dist(knee,previous[side][0]),
                                        math.dist(foot,previous[side][1])) > .15:
                raise ValueError(f"unsafe frame jump at {frame} {side}")
            upper = math.dist(knee,(0,0,0))
            lower = math.dist(knee,foot)
            config = preview.sides[side]
            if (abs(upper-config["upper_m"]) > 1e-4
                    or abs(lower-config["lower_m"]) > 1e-4):
                raise ValueError(f"bone length drift at {frame} {side}")
            previous[side] = knee,foot
            record.extend(f"{x:.8f}" for x in (*knee,*foot))
        lines.append("\t".join(record))
    return "\n".join(lines)+"\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path)
    cli.add_argument("vmd", type=Path)
    cli.add_argument("probe", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    motion, reader = load_vmd(args.vmd)
    preview = RetargetPreview(read_pmx_skeleton(args.pmx),parse_probe(args.probe),motion,reader)
    text = bake_motion(preview,motion[b"max_frame"])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(text,encoding="utf-8")
    print(f"Wrote {args.output}: {motion[b'max_frame']+1} frames, two legs")


if __name__ == "__main__":
    main()
