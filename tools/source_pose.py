"""PMX/VMD leg pose diagnostics only; never export or modify PMX assets.

Computes source-rig FK joint positions and IK-control goals. It deliberately
DOES NOT claim MMD-exact IK: inherit rotations, knee joint limits, after-physics
bones and toe IK are not fully evaluated. This stage checks the coordinate
hierarchy before any source IK bake or MHWS runtime changes.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton


def plus(a, b):
    return tuple(x + y for x, y in zip(a, b))


def minus(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def length(v):
    return math.sqrt(dot(v, v))


def quat_mul(a, b):
    w, x, y, z = a
    v, i, j, k = b
    return (w*v - x*i - y*j - z*k,
            w*i + x*v + y*k - z*j,
            w*j - x*k + y*v + z*i,
            w*k + x*j - y*i + z*v)


def quat_rotate(q, v):
    # Unit quaternion rotation, wxyz. VMD stores xyzw and is reordered at read.
    w, x, y, z = q
    cx = y*v[2] - z*v[1]
    cy = z*v[0] - x*v[2]
    cz = x*v[1] - y*v[0]
    return (v[0] + 2*(w*cx + y*cz - z*cy),
            v[1] + 2*(w*cy + z*cx - x*cz),
            v[2] + 2*(w*cz + x*cy - y*cx))


IDENTITY = (1.0, 0.0, 0.0, 0.0)
ZERO = (0.0, 0.0, 0.0)


class SourcePose:
    def __init__(self, pmx: dict, motion=None, vmd_reader=None):
        self.bones = pmx["bones"]
        self.by_name = {bone["name"]: bone for bone in self.bones}
        self.motion = motion
        self.vmd_reader = vmd_reader
        self._cache = {}
        self._sample_cache = {}
        self._frame = None

    def sample(self, bone_name: str):
        if bone_name not in self._sample_cache:
            frame = None
            if self.motion is not None:
                try:
                    track = self.motion[b"bones"][bone_name.encode("cp932")]
                except (UnicodeEncodeError, KeyError):
                    track = None
                if track is not None:
                    frame = self.vmd_reader[b"sample_track"](track, self._frame, True)
            if frame is None:
                result = ZERO, IDENTITY
            else:
                position, rotation = frame[b"position"], frame[b"rotation"]
                result = (
                    tuple(position[key] for key in (b"x", b"y", b"z")),
                    tuple(rotation[key] for key in (b"w", b"x", b"y", b"z")),
                )
            self._sample_cache[bone_name] = result
        return self._sample_cache[bone_name]

    def at(self, frame: float):
        self._frame = frame
        self._cache = {}
        self._sample_cache = {}
        return self

    def world(self, bone_id: int):
        if bone_id not in self._cache:
            bone = self.bones[bone_id]
            translation, rotation = self.sample(bone["name"])
            if bone["parent"] < 0:
                result = plus(bone["position"], translation), rotation
            else:
                parent = self.bones[bone["parent"]]
                parent_pos, parent_rot = self.world(parent["id"])
                offset = plus(minus(bone["position"], parent["position"]), translation)
                result = (plus(parent_pos, quat_rotate(parent_rot, offset)),
                          quat_mul(parent_rot, rotation))
            self._cache[bone_id] = result
        return self._cache[bone_id]

    def bone_world(self, name: str):
        return self.world(self.by_name[name]["id"])

    def leg(self, side: str):
        hip = self.bone_world(side + "足")[0]
        knee = self.bone_world(side + "ひざ")[0]
        ankle = self.bone_world(side + "足首")[0]
        ik, ik_rotation = self.bone_world(side + "足ＩＫ")
        upper, lower = length(minus(hip, knee)), length(minus(knee, ankle))
        reach = length(minus(hip, ik))
        return {
            "hip": hip, "knee": knee, "fk_ankle": ankle,
            "ik_target": ik, "ik_rotation_wxyz": ik_rotation,
            "upper": upper, "lower": lower,
            "fk_to_target": length(minus(ankle, ik)),
            "hip_to_target": reach,
            "reach_excess": max(0.0, reach-upper-lower),
        }


def load_vmd(path: Path):
    # Use the same binary reader/interpolator as the game, via Lupa, for
    # repeatable offline diagnostics. The PMX and VMD stay on disk locally.
    from lupa import LuaRuntime

    lua = LuaRuntime(encoding=None)
    reader_path = Path(__file__).resolve().parents[1] / "autorun/WildsDanceStudio/vmd_reader.lua"
    reader = lua.execute(reader_path.read_bytes())
    return reader[b"parse"](Path(path).read_bytes()), reader


def diagnose(pmx_path: Path, vmd_path: Path, frames=(0.0, 142.5, 309.0, 317.5)):
    pmx = read_pmx_skeleton(pmx_path)
    motion, reader = load_vmd(vmd_path)
    pose = SourcePose(pmx, motion, reader)
    return {
        "model_name": pmx["model_name"],
        "vmd_model_header": motion[b"model_name"].decode("cp932", errors="replace"),
        "assumption": "FK joint hierarchy only: not MMD-accurate IK or inheritance",
        "frames": {
            str(frame): {
                side: pose.at(frame).leg(side)
                for side in ("左", "右")
            }
            for frame in frames
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path)
    cli.add_argument("vmd", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    report = diagnose(args.pmx, args.vmd)
    content = json.dumps(report, ensure_ascii=True, indent=2)
    if args.out:
        args.out.write_text(content, encoding="utf-8")
        print(args.out)
    else:
        print(content)
