"""Bake calibrated pelvis/root candidates for an opt-in local runtime test.

The root translation is relative to source frame 0 to avoid activation teleport.
The hip quaternion is the actor-local target orientation from the fitted source
lower-body pose; spine is a local correction for the sibling-to-child rig change. This is a candidate geometry bake, not full MMD inheritance.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from tools.pelvis_calibration import PelvisPreview
from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe
from tools.source_pose import load_vmd


def qdot(a,b):
    return sum(x*y for x,y in zip(a,b))


def qangle(a,b):
    return 2*math.degrees(math.acos(max(-1,min(1,abs(qdot(a,b))))))


def normalized(q):
    n=math.sqrt(sum(x*x for x in q))
    if n < 1e-8 or not math.isfinite(n):
        raise ValueError('invalid quaternion')
    return tuple(x/n for x in q)


def bake_motion(preview: PelvisPreview, max_frame: int):
    first=preview.at(0)
    first_root=first['root_delta_actor']
    previous=None
    lines=[
        '# MHWS VMD approximate pelvis actor-local bake v1',
        '# root relative to frame 0; hip actor-local orientation; spine corrected Hip-local',
        'frame\troot_x\troot_y\troot_z\thip_w\thip_x\thip_y\thip_z\tspine_w\tspine_x\tspine_y\tspine_z',
    ]
    for frame in range(max_frame+1):
        row=preview.at(frame)
        root=tuple(a-b for a,b in zip(row['root_delta_actor'],first_root))
        hip=normalized(row['hip_rotation_actor_wxyz'])
        spine=normalized(row['spine_local_corrected_wxyz'])
        if previous is not None:
            if math.dist(root,previous[0]) > .15:
                raise ValueError(f'root jump at frame {frame}')
            if qangle(hip,previous[1]) > 25:
                raise ValueError(f'hip rotation jump at frame {frame}')
            if qangle(spine,previous[2]) > 25:
                raise ValueError(f'spine rotation jump at frame {frame}')
        previous=(root,hip,spine)
        values=(*root,*hip,*spine)
        if not all(math.isfinite(x) for x in values):
            raise ValueError(f'nonfinite pelvis frame {frame}')
        lines.append(str(frame)+'\t'+'\t'.join(f'{x:.8f}' for x in values))
    return '\n'.join(lines)+'\n'


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pmx',type=Path)
    cli.add_argument('vmd',type=Path)
    cli.add_argument('probe',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    motion,reader=load_vmd(args.vmd)
    preview=PelvisPreview(read_pmx_skeleton(args.pmx),parse_probe(args.probe),motion,reader)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    text=bake_motion(preview,motion[b'max_frame'])
    args.output.write_text(text,encoding='utf-8')
    print(f'Wrote {args.output}: {motion[b"max_frame"]+1} frames')


if __name__=='__main__':main()
