"""Offline candidate for PMX upper-body world orientations on the hunter rig.

Reads the user's local skeleton and VMD, never copies PMX meshes/textures.
This is simplified FK (no PMX inherit/physics); outputs diagnostics only.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe, rest_world
from tools.source_pose import SourcePose, load_vmd, quat_mul
from tools.pelvis_calibration import inverse, normal, reflect_quat, quat_angle_degrees

# Spine_0 already has a separate pelvis-hierarchy correction bake.
# Spine_1 corresponds to source 上半身3 (unkeyed intermediate), and Spine_2
# to keyed 上半身2. Neck_1 is a target-only intermediate and should carry
# Neck_0's world delta, not a second copy of the neck animation.
MAPPING = (
    ('Spine_1', '上半身3', 'Spine_0'),
    ('Spine_2', '上半身2', 'Spine_1'),
    ('Neck_0', '首', 'Spine_2'),
    ('Neck_1', '首', 'Neck_0'),
    ('Head', '頭', 'Neck_1'),
    ('L_Shoulder', '左肩', 'Spine_2'),
    ('L_UpperArm', '左腕', 'L_Shoulder'),
    ('L_Forearm', '左ひじ', 'L_UpperArm'),
    ('L_Hand', '左手首', 'L_Forearm'),
    ('R_Shoulder', '右肩', 'Spine_2'),
    ('R_UpperArm', '右腕', 'R_Shoulder'),
    ('R_Forearm', '右ひじ', 'R_UpperArm'),
    ('R_Hand', '右手首', 'R_Forearm'),
)


class UpperPreview:
    def __init__(self, pmx, probe, motion, reader):
        self.pose = SourcePose(pmx, motion, reader)
        self.rest_pose = SourcePose(pmx).at(0)
        self.probe = probe
        self.actor = normal(probe['actor_rotation'])
        self.actor_inv = inverse(self.actor)
        self.dest_rest = {}
        self.source_rest = {}
        for target, source, parent in (('Spine_0', '上半身', 'Hip'), *MAPPING):
            if source not in self.pose.by_name:
                raise ValueError(f'missing PMX source bone {source}')
            if probe['joints'].get(target, {}).get('parent') != parent:
                raise ValueError(f'incompatible hunter parent for {target}')
            _, world = rest_world(target, probe)
            self.dest_rest[target] = normal(quat_mul(self.actor_inv, world))
            self.source_rest[source] = normal(self.rest_pose.bone_world(source)[1])
        for source in ('上半身', '下半身', '腰', '腰キャンセル左', '腰キャンセル右'):
            if source in self.pose.by_name and source in ('腰', '腰キャンセル左', '腰キャンセル右'):
                if motion[b'bones'][source.encode('cp932')] is not None:
                    raise ValueError(f'animated PMX inherit/cancel not supported: {source}')

    def at(self, frame):
        self.pose.at(frame)
        desired = {}
        for target, source, _ in (('Spine_0', '上半身', 'Hip'), *MAPPING):
            world = self.pose.bone_world(source)[1]
            delta = quat_mul(world, inverse(self.source_rest[source]))
            desired[target] = normal(quat_mul(reflect_quat(delta), self.dest_rest[target]))
        return desired

    def scan(self, max_frame):
        previous = None
        max_from_rest = {t: 0.0 for t, _, _ in MAPPING}
        max_step = {t: 0.0 for t, _, _ in MAPPING}
        max_local_delta = {t: 0.0 for t, _, _ in MAPPING}
        for frame in range(max_frame + 1):
            desired = self.at(frame)
            for target, _, parent in MAPPING:
                max_from_rest[target] = max(max_from_rest[target],
                    quat_angle_degrees(desired[target], self.dest_rest[target]))
                if previous:
                    max_step[target] = max(max_step[target],
                        quat_angle_degrees(desired[target], previous[target]))
                parent_now = desired[parent]
                parent_rest = self.dest_rest[parent]
                if parent_now:
                    local_now = quat_mul(inverse(parent_now), desired[target])
                    local_rest = quat_mul(inverse(parent_rest), self.dest_rest[target])
                    max_local_delta[target] = max(max_local_delta[target],
                        quat_angle_degrees(local_now,local_rest))
            previous = desired
        return {'frames': max_frame+1, 'max_world_rest_deg': max_from_rest,
                'max_world_step_deg': max_step, 'max_local_rest_deg': max_local_delta}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pmx', type=Path)
    cli.add_argument('vmd', type=Path)
    cli.add_argument('probe', type=Path)
    args = cli.parse_args()
    motion, reader = load_vmd(args.vmd)
    preview = UpperPreview(read_pmx_skeleton(args.pmx), parse_probe(args.probe), motion, reader)
    result = preview.scan(motion[b'max_frame'])
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == '__main__':
    main()
