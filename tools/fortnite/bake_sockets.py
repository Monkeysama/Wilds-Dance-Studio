"""Sample source joints and per-emitter quad ranges in the bake_library scratch copy."""
import argparse
from pathlib import Path
import struct
import subprocess

import numpy as np


def read(directory, eid, frames, lights):
    names = (directory/'bones.txt').read_text(encoding='utf-8-sig').splitlines()
    data = (directory/(eid+'.bin')).read_bytes()
    assert struct.unpack_from('<ii', data) == (frames, len(lights)), eid
    points = np.empty((len(lights), len(names), 3), '<f4')
    layers = []
    at = 8
    for i, quads in enumerate(lights):
        points[i] = np.frombuffer(data, '<f4', len(names)*3, at).reshape(-1, 3)
        at += points[i].nbytes
        count, = struct.unpack_from('<i', data, at)
        at += 4
        ranges = []
        start = 0
        for _ in range(count):
            end, n = struct.unpack_from('<iB', data, at)
            at += 5
            bone = data[at:at+n].decode()
            at += n
            prop, layer, x, y, z = struct.unpack_from('<iifff', data, at)
            at += 20
            ranges.append((start, end, bone, prop, layer, (x, y, z)))
            start = end
        assert start == len(quads), (eid, i, start, len(quads))
        layers.append(ranges)
    assert at == len(data) and np.isfinite(points).all(), eid
    return dict(zip(names, points.transpose(1, 0, 2))), layers


def sample(work, unity):
    project = work / 'Unity'
    assert (project / 'shows.tsv').is_file() and (work / 'Bake').is_dir()
    output = work / 'Sockets'
    output.mkdir(exist_ok=True)
    source = project / 'Assets/Studio/EffectBatch.cs'
    editor = project / 'Assets/Editor/BakeSockets.cs'
    original = source.read_bytes()
    text = original.decode('utf-8')
    decl = 'public sealed partial class StageEffects {'
    emit = 'Particles(l.kind,p);'
    assert decl in text and emit in text and not editor.exists()
    # Record the actual ranges after Unity produces each layer. Particle counts
    # vary with pose and music. Inferring the emitter from proximity loses trails.
    text = text.replace(decl, decl+'\n    public static Action<int,string,int,int,Vector3> OnLayer;')
    text = text.replace(emit, emit+'\n            OnLayer?.Invoke(vertices.Count/4,l.bone??l.joint??l.cue.socket,'
                        'l.bone==null?l.cue.propIndex:0,l.burst&&!l.trail?-l.seed:l.seed,p);')
    # These batches span multiple limbs despite having a single root cue.
    accents = source.with_name('AccentEffects.cs')
    before = accents.read_bytes()
    effects = before.decode('utf-8')
    for last, bone in [('opacity=original;', 'bone+"@water"'),
                       ('Lightning(elbow,wrist,Seed+19,B);', '"lowerarm"+side')]:
        assert effects.count(last) == 1
        effects = effects.replace(last, last+'\n            OnLayer?.Invoke(vertices.Count/4,'
                                  +bone+',0,layer.seed,V.zero);')
    try:
        accents.write_bytes(effects.encode('utf-8'))
        source.write_bytes(text.encode('utf-8'))
        editor.write_bytes(Path(__file__).with_name(editor.name).read_bytes())
        subprocess.run([unity, '-batchmode', '-nographics', '-quit', '-projectPath', project,
                        '-executeMethod', 'BakeSockets.Run', '-logFile', output/'unity.log'], check=True)
    finally:
        accents.write_bytes(before)
        source.write_bytes(original)
        editor.unlink(missing_ok=True)
    failures = [line for line in (output/'sample.log').read_text().splitlines() if line.startswith('FAIL')]
    if failures:
        raise ValueError(failures)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('unity', type=Path)
    args = parser.parse_args()
    sample(args.work.resolve(), args.unity)
