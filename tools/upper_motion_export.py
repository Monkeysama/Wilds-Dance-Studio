"""Bake continuous actor-local upper-body orientations for the tested PMX/VMD pair.

The frame-0 actor-local targets are anchored to the already game-validated static
upper snapshot and pelvis bake. This avoids depending on a later overwritten rest
probe. No PMX meshes/textures are copied.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.source_pose import SourcePose, load_vmd, quat_mul
from tools.pelvis_calibration import inverse, normal, reflect_quat, quat_angle_degrees
from tools.upper_calibration import MAPPING

TARGETS = (('Hip', '下半身'), ('Spine_0', '上半身'),
           *((target, source) for target, source, _ in MAPPING))
HEADER = 'frame\tbone\tw\tx\ty\tz'


def parse_static(path: Path):
    rows = {}
    for line in path.read_text(encoding='utf-8').splitlines()[3:]:
        if not line: continue
        frame, name, *values = line.split('\t')
        if len(values) != 4: raise ValueError('invalid static upper snapshot row')
        rows.setdefault(int(frame), {})[name] = tuple(float(x) for x in values)
    if set(rows) != {0, 150}:
        raise ValueError('static upper snapshot must contain frames 0 and 150')
    return rows


def parse_pelvis_frame_zero(path: Path):
    lines = [line for line in path.read_text(encoding='utf-8').splitlines() if line]
    if len(lines) < 4: raise ValueError('pelvis bake missing')
    parts = lines[3].split('\t')
    if len(parts) != 12 or parts[0] != '0': raise ValueError('pelvis frame zero missing')
    numbers = tuple(float(x) for x in parts[1:])
    hip, spine = numbers[3:7], numbers[7:11]
    return normal(hip), normal(spine)


def bake_motion(pmx, motion, reader, static_path: Path, pelvis_path: Path, max_frame: int):
    static = parse_static(static_path)
    hip0, spine_local0 = parse_pelvis_frame_zero(pelvis_path)
    spine0 = normal(quat_mul(hip0, spine_local0))
    anchor = {'Hip': hip0, 'Spine_0': spine0, **static[0]}
    for target, _ in TARGETS:
        if target not in anchor: raise ValueError(f'missing frame-0 anchor {target}')

    pose = SourcePose(pmx, motion, reader)
    rest = SourcePose(pmx).at(0)
    source_rest = {target: rest.bone_world(source)[1] for target, source in TARGETS}
    pose.at(0)
    destinations = {}
    for target, source in TARGETS:
        delta = normal(quat_mul(pose.bone_world(source)[1], inverse(source_rest[target])))
        destinations[target] = normal(quat_mul(inverse(reflect_quat(delta)), anchor[target]))

    lines = ['# MHWS VMD approximate continuous upper-body actor-local world bake v1',
             '# Hip/Spine_0 rotation plus simplified upper FK; root translation omitted',
             '# Anchored to deployed frame-0 static snapshot and pelvis bake; no PMX mesh/physics',
             HEADER]
    previous = None
    for frame in range(max_frame + 1):
        pose.at(frame)
        values = []
        for target, source in TARGETS:
            delta = normal(quat_mul(pose.bone_world(source)[1], inverse(source_rest[target])))
            wanted = normal(quat_mul(reflect_quat(delta), destinations[target]))
            if previous is not None and quat_angle_degrees(wanted, previous[target]) > 125:
                raise ValueError(f'unsafe upper quaternion jump at frame {frame} {target}')
            values.append((target, wanted))
        previous = dict(values)
        for target, q in values:
            lines.append(f'{frame}\t{target}\t'+'\t'.join(f'{x:.8f}' for x in q))
    return '\n'.join(lines) + '\n'


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pmx', type=Path); cli.add_argument('vmd', type=Path)
    cli.add_argument('static', type=Path); cli.add_argument('pelvis', type=Path)
    cli.add_argument('output', type=Path)
    args = cli.parse_args()
    motion, reader = load_vmd(args.vmd)
    text = bake_motion(read_pmx_skeleton(args.pmx), motion, reader,
                       args.static, args.pelvis, motion[b'max_frame'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding='utf-8')
    print(f'Wrote {args.output}: {motion[b"max_frame"]+1} frames, {len(TARGETS)} bones')


if __name__ == '__main__': main()
