"""Read-only PMX-to-hunter arm-axis correction for an isolated VMD candidate.

Keeps every joint's keyed world-rotation delta. Only the target arm-segment
rest-axis is aligned to the source segment, separately for left and right.
No PMX meshes, textures, or model bytes are exported.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.live_variant_export import sha256
from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe
from tools.source_pose import SourcePose, dot, length, minus, quat_mul, quat_rotate, load_vmd
from tools.pelvis_calibration import inverse, normal, quat_angle_degrees

FILE = 'upper_motion_arm_aligned_30fps.tsv'
MANIFEST = 'arm_axis_alignment_manifest.json'
# Target joint, target child, corresponding source PMX joint and child.
SEGMENTS = (
    ('L_Shoulder', 'L_UpperArm', '左肩', '左腕'),
    ('L_UpperArm', 'L_Forearm', '左腕', '左ひじ'),
    ('L_Forearm', 'L_Hand', '左ひじ', '左手首'),
    ('R_Shoulder', 'R_UpperArm', '右肩', '右腕'),
    ('R_UpperArm', 'R_Forearm', '右腕', '右ひじ'),
    ('R_Forearm', 'R_Hand', '右ひじ', '右手首'),
)


def unit(v):
    n = length(v)
    if not math.isfinite(n) or n < 1e-7:
        raise ValueError('degenerate arm segment')
    return tuple(x / n for x in v)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def from_to(a, b):
    a, b = unit(a), unit(b)
    cosine = max(-1.0, min(1.0, dot(a, b)))
    if cosine < -0.999:
        raise ValueError('antiparallel arm axis; manual calibration required')
    return normal((1 + cosine, *cross(a, b)))


def angle(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(a), unit(b))))))


def reflected_source_segment(pose, parent, child):
    p, c = pose.bone_world(parent)[0], pose.bone_world(child)[0]
    x, y, z = minus(c, p)
    return x, y, -z


def parse_upper(text):
    lines = text.splitlines()
    if len(lines) < 5 or lines[0] != '# MHWS VMD approximate continuous upper-body actor-local world bake v1':
        raise ValueError('unexpected upper bake header')
    if lines[3] != 'frame\tbone\tw\tx\ty\tz':
        raise ValueError('unexpected upper bake columns')
    frames = {}
    for line in lines[4:]:
        parts = line.split('\t')
        if len(parts) != 6:
            raise ValueError('invalid upper bake row')
        frame, name = int(parts[0]), parts[1]
        if name in frames.setdefault(frame, {}):
            raise ValueError('duplicate upper bake bone')
        frames[frame][name] = tuple(float(x) for x in parts[2:])
    if list(frames) != list(range(len(frames))):
        raise ValueError('upper frames nonsequential')
    return lines, frames


def build(pmx_path: Path, vmd_path: Path, rest_path: Path, base_path: Path,
          live_manifest_path: Path):
    manifest = json.loads(live_manifest_path.read_text(encoding='utf-8'))
    sources = {'pmx': pmx_path, 'vmd': vmd_path, 'rest': rest_path}
    for key, path in sources.items():
        if sha256(path.read_bytes()) != manifest['source_sha256'][key]:
            raise ValueError(f'{key} differs from full-body live calibration')
    base_text = base_path.read_text(encoding='utf-8')
    if sha256(base_text.encode('utf-8')) != manifest['outputs_sha256']['upper']:
        raise ValueError('upper bake differs from full-body live calibration')
    lines, frames = parse_upper(base_text)
    motion, reader = load_vmd(vmd_path)
    if len(frames) != motion[b'max_frame'] + 1:
        raise ValueError('VMD/upper frame counts differ')
    pose = SourcePose(read_pmx_skeleton(pmx_path), motion, reader)
    rest = parse_probe(rest_path)
    pose.at(0)
    corrections, stats = {}, {}
    for target, child, source, source_child in SEGMENTS:
        local_offset = rest['joints'][child]['base_position']
        old_q = frames[0][target]
        source_vector = reflected_source_segment(pose, source, source_child)
        wanted_local = quat_rotate(inverse(old_q), unit(source_vector))
        correction = from_to(local_offset, wanted_local)
        degree = quat_angle_degrees(correction, (1, 0, 0, 0))
        if degree > 45.0:
            raise ValueError(f'{target} needs unsafe rest-axis correction {degree:.2f} deg')
        corrections[target] = correction
        stats[target] = {'rest_axis_correction_deg': degree,
                         'source_length_at_0_units': length(source_vector),
                         'target_length_m': length(local_offset),
                         'max_segment_direction_error_deg': 0.0}
    out = lines[:4]
    for frame in range(len(frames)):
        pose.at(frame)
        for target, child, source, source_child in SEGMENTS:
            old_q = frames[frame][target]
            corrected = normal(quat_mul(old_q, corrections[target]))
            source_vector = reflected_source_segment(pose, source, source_child)
            target_vector = quat_rotate(corrected, rest['joints'][child]['base_position'])
            residual = angle(source_vector, target_vector)
            stats[target]['max_segment_direction_error_deg'] = max(
                stats[target]['max_segment_direction_error_deg'], residual)
            if residual > 0.01:
                raise ValueError(f'{target} non-rigid axis correction at frame {frame}: {residual:.4f} deg')
    # Preserve the original text byte-for-byte for all non-arm bones.
    for row in lines[4:]:
        fields = row.split('\t')
        frame, target = int(fields[0]), fields[1]
        if target in corrections:
            q = normal(quat_mul(frames[frame][target], corrections[target]))
            out.append('\t'.join(fields[:2])+'\t'+'\t'.join(f'{x:.8f}' for x in q))
        else:
            out.append(row)
    candidate = '\n'.join(out) + '\n'
    metadata = {'description': 'Opt-in arm segment axis alignment; not angular gain scaling',
                'frames': len(frames), 'changed_bones': list(corrections),
                'corrections': stats,
                'source_upper_sha256': sha256(base_text.encode('utf-8')),
                'aligned_upper_sha256': sha256(candidate.encode('utf-8')),
                'live_manifest_sha256': sha256(live_manifest_path.read_bytes())}
    return candidate, metadata


def save_new(text, metadata, directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    outputs = {FILE: text, MANIFEST: json.dumps(metadata, ensure_ascii=False, indent=2)+'\n'}
    for name, content in outputs.items():
        path = directory / name
        if path.exists() and path.read_bytes() != content.encode('utf-8'):
            raise FileExistsError(f'existing arm-alignment candidate differs: {path}')
    for name, content in outputs.items():
        path = directory / name
        if not path.exists():
            with path.open('x', encoding='utf-8', newline='\n') as f:
                f.write(content)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pmx', type=Path)
    cli.add_argument('vmd', type=Path)
    cli.add_argument('data_dir', type=Path)
    args = cli.parse_args()
    d = args.data_dir
    text, meta = build(args.pmx, args.vmd, d/'rest_live.tsv',
                       d/'upper_motion_live_30fps.tsv', d/'full_live_manifest.json')
    save_new(text, meta, d)
    print(f'Created isolated arm-axis candidate: {d/FILE}')
    for bone, row in meta['corrections'].items():
        print(bone, f"axis={row['rest_axis_correction_deg']:.2f} deg",
              f"residual={row['max_segment_direction_error_deg']:.6f} deg")


if __name__ == '__main__':
    main()
