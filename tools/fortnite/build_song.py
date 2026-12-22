"""Bake the default Miku Live take into one WDS music cycle.

Run Unity with -executeMethod SampleDance.Run in a scratch project containing
SampleDance.cs under Assets/Editor and only the 0429 FBX with its original meta.
Use the resulting sample.tsv and the serialized CUE4Parse UAnimSequence for
Emote_JadeTowel_CMM. The FBX lacks the independent facial float curves.
"""
import argparse
import json
import math
from pathlib import Path
import wave

import numpy as np


def channels():
    # Unity world orientation -> WDS world orientation. The source skeleton
    # mirrors the limb axes on the right and points its torso down local X.
    h = math.sqrt(.5)
    torso = (0, 0, h, h)
    mapping = {'Hip': ('pelvis', torso), 'Spine_0': ('spine_01', torso),
               'Spine_1': ('spine_03', torso), 'Spine_2': ('spine_05', torso),
               'Neck_0': ('neck_01', torso), 'Head': ('head', torso)}
    for side in ('L', 'R'):
        left = side == 'L'
        leg = torso if left else (h, h, 0, 0)
        arm = (0, 0, 0, 1) if left else (1, 0, 0, 0)
        palm = (h if left else -h, 0, 0, h)
        def add(key, source, q):
            mapping[side+'_'+key] = (source+'_'+side.lower(), q)
        add('Thigh', 'thigh', leg)
        add('Knee', 'calf', leg)
        add('Shin', 'calf', leg)
        add('Foot', 'foot', leg)
        add('Instep', 'foot', leg)
        add('Toe', 'ball', (.5, .5, -.5, -.5) if left else (.5, .5, .5, .5))
        add('Shoulder', 'clavicle', arm)
        add('UpperArm', 'upperarm', arm)
        add('Forearm', 'lowerarm', arm)
        add('Hand', 'hand', palm)
        add('Palm', 'hand', palm)
        for finger in ('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'):
            for j in range(1, 4):
                add(finger+('' if finger == 'Thumb' else 'F')+str(j), f'{finger.lower()}_0{j}', palm)
    return mapping


def bake_motion(path, frames, times, start):
    with path.open() as f:
        names = f.readline().strip().split('\t')
        samples = np.loadtxt(f).reshape(-1, len(names), 7)[1:]
    q = np.stack([samples[:, names.index(source), 3:] for source, _ in channels().values()], axis=1)
    return retarget(q, samples[:, names.index('pelvis'), :3], frames, times, start)


def retarget(rotations, positions, frames, times, start):
    mapping = channels()
    tracks = {}
    for index, (name, (_, basis)) in enumerate(mapping.items()):
        q = rotations[:, index]
        xyz, w = q[:, :3], q[:, 3:]
        v = np.array(basis[:3])
        result = np.column_stack((xyz*basis[3]+w*v+np.cross(xyz, v), w[:, 0]*basis[3]-xyz@v))
        tracks[name] = np.round(result, 7).tolist()
    hips = positions.round(7).tolist()
    rows = []
    for f, t in zip(frames, times):
        bones = {key: {'wrot': r[f]} for key, r in tracks.items()}
        bones['Hip']['wpos'] = hips[f]
        rows.append({'time': t, 'bones': bones})
    return dict(fps=30, frameCount=len(rows), boneList=list(tracks), loopStart=start,
                bindMap={key: [0, 0, 0, 1] for key in tracks}, frames=rows)


def expression(sequence, frames, times):
    curves = sequence['CompressedCurveData']['FloatCurves']
    tracks = {}
    for curve in curves:
        keys = curve['FloatCurve']['Keys']
        assert all(abs(k['Time']-i/30) < .0001 for i, k in enumerate(keys))
        tracks[curve['CurveName']] = [[t, round(max(0, keys[i]['Value']), 6)] for i, t in zip(frames, times)]
    return {'tracks': tracks}


def pcm(path):
    with wave.open(str(path)+'.wav') as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (2, 2, 48000)
        return np.frombuffer(f.readframes(f.getnframes()), '<i2').reshape(-1, 2)


def energy(pcm):
    # Match the stage's three filters, including the wrapped partial last block.
    mono = pcm.mean(axis=1)/32768
    step = 48000//60
    low = mid = 0
    smooth = np.zeros(3)
    levels = []
    for block in np.resize(mono, math.ceil(len(mono)/step)*step).reshape(-1, step):
        x = y = z = 0
        for sample in block:
            low += .015*(sample-low)
            mid += .19*(sample-mid)
            x, y, z = max(x, abs(low)), max(y, abs(mid-low)), max(z, abs(sample-mid))
        smooth += .38*(np.array([x, y, z])-smooth)
        levels.append(np.clip((smooth-[.09, .15, .06])/[.44, .5, .37], 0, 1).round(5).tolist())
    return levels


def build(resources, samples, source, out):
    show = json.loads((resources/'Shows/EID_JadeTowel.json').read_bytes())
    take = show['takes'][0]
    seq = json.loads(source.read_bytes())
    assert seq['Name'] == Path(take['segments'][0]['path']).name.split('_', 1)[1]
    first, last = round(30*take['loop']), round(30*take['end'])
    intro, loop = (pcm(resources/c['path']) for c in take['audio'])
    start = round(48000*take['audio'][1]['start'])
    assert start == first*1600 and not intro[start:].any()
    end = (start+len(loop))/48000
    assert abs(end-(2*last-first)/30) < .0001
    # One full score cycle contains two repeats. Use the exact same boundary
    # sample at both joins, with the final timestamp on the PCM boundary.
    frames = [*range(last), *range(first, last), first]
    times = [i/30 for i in range(len(frames)-1)]+[end]
    out.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out/'music.wav'), 'wb') as f:
        f.setparams((2, 2, 48000, 0, 'NONE', ''))
        f.writeframes(intro[:start].tobytes()+loop.tobytes())
    def save(name, obj):
        (out/(name+'.json')).write_text(json.dumps(obj, separators=(',', ':'), ensure_ascii=False), encoding='utf8')
    save('motion', bake_motion(samples, frames, times, first/30))
    save('expression', expression(seq, frames, times))
    save('camera', dict(source='unity', frames=[
        dict(time=0, pos=[0, 1.04, 3.65], rot=[0, 1, -.01, 0], fov=35)]))
    save('effects', dict(effect='JadeTowel', lowLamps=True, start=start/48000, period=len(loop)/48000, levels=energy(loop)))
    save('credits', dict(original_credit=f"Fortnite / {show['title']} / {show['id']} / {seq['Name']}"))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('resources', 'samples', 'sequence', 'song'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.resources, args.samples, args.sequence, args.song)
