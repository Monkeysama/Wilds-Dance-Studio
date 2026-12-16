"""Bake two local, static upper-body quaternion snapshots; never copy PMX assets."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe
from tools.source_pose import load_vmd
from tools.upper_calibration import MAPPING, UpperPreview

FRAMES=(0,150)
HEADER='frame\tbone\tw\tx\ty\tz'


def bake_snapshots(preview, frames=FRAMES):
    if tuple(frames)!=FRAMES:
        raise ValueError('unsupported static upper snapshot frames')
    lines=['# MHWS VMD approximate upper-body actor-local world orientations v1',
           '# quaternion targets only; simplified PMX FK; no mesh/IK/physics', HEADER]
    for frame in frames:
        desired=preview.at(frame)
        for target,_,_ in MAPPING:
            q=desired[target]
            if not all(math.isfinite(x) for x in q) or abs(math.sqrt(sum(x*x for x in q))-1)>.001:
                raise ValueError(f'invalid upper quaternion {frame} {target}')
            lines.append(f'{frame}\t{target}\t'+'\t'.join(f'{value:.8f}' for value in q))
    return '\n'.join(lines)+'\n'


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pmx',type=Path);cli.add_argument('vmd',type=Path)
    cli.add_argument('probe',type=Path);cli.add_argument('output',type=Path)
    args=cli.parse_args()
    motion,reader=load_vmd(args.vmd)
    preview=UpperPreview(read_pmx_skeleton(args.pmx),parse_probe(args.probe),motion,reader)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(bake_snapshots(preview),encoding='utf-8')
    print(f'Wrote {args.output}: {len(FRAMES)} static frames, {len(MAPPING)} bones each')

if __name__=='__main__': main()
