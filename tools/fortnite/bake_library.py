"""Prepare the default takes for BakeShows.Run, then build the local WDS library.

Use --prepare with an isolated DanceStudio copy at work/Unity. Include the
original FBX meta files and BakeShows.cs under Assets/Editor. After running
Unity, supply work/Faces/<move stem>.json with each sequence's original float
curves as {name: [[seconds, weight], ...]}. An empty map means no curves.
Run without --prepare to emit the songs. Run bake_sockets.py on the same
Unity copy before bake_effects.py to add the stage and attachment tracks.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import unicodedata
import wave
import numpy as np

from build_song import channels, retarget


HZ = 48000


def continuous(cue, take):
    if cue['role'] == 'loop':
        return True
    music = cue['role'] == 'clip' or (cue['role'] == 'intro' and len(take['audio']) == 1)
    return music and (cue['length'] > take['end']-cue['start']+.13 or
                      cue['start'] < take['loop'] and cue['length'] >= take['end']-take['loop']-.12)


def timing(take):
    # Use a full musical phrase even when one phrase contains several motion cycles.
    first = take['loop']
    end = take['end']
    music = max((c for c in take['audio'] if continuous(c, take)),
                key=lambda c: ('music' in c['path'].lower(), c['length']), default=None)
    if music:
        first = max(first, music['start'])
        period = music['length']
        end = first + period*max(1, math.ceil((end-first-.04)/period))
    return round(first*HZ), round(end*HZ)


def entries(resources):
    for path in sorted((resources/'Shows').glob('*.json')):
        show = json.loads(path.read_bytes())
        if show['id'] != 'EID_JadeTowel':
            yield show['id'], show['title'], show['takes'][0]


def prepare(resources, work):
    shows = list(entries(resources))
    shows.sort(key=lambda row: (not row[2]['fx'], not row[2]['props'], row[0]))
    unity = work/'Unity'
    (work/'Bake').mkdir(exist_ok=True)
    (unity/'joints.txt').write_text('\n'.join(src for src, _ in channels().values()))
    (unity/'shows.tsv').write_text(''.join(f'{eid}\t{timing(take)[1]/HZ:.8f}\n' for eid, _, take in shows))


def pcm(resources, key):
    with wave.open(str(resources/key)+'.wav') as source:
        assert source.getsampwidth() == 2
        rate = source.getframerate()
        data = np.frombuffer(source.readframes(source.getnframes()), '<i2').reshape(-1, source.getnchannels())
    if rate != HZ:
        x = np.arange(len(data))
        times = np.arange(round(len(data)*HZ/rate))*rate/HZ
        data = np.column_stack([np.interp(times, x, col) for col in data.T])
    return data.astype(np.float32)/32768


def audio(resources, take, length, out):
    if not take['audio']:
        return
    mix = np.zeros((length, 2), np.float32)
    span = take['end']-take['loop']
    for cue in take['audio']:
        start = round(cue['start']*HZ)
        paths = [cue['path'], *cue['choices']]
        repeat = continuous(cue, take)
        recur = cue['role'] != 'intro' and (cue['start'] >= take['loop']-.012 or take['loop'] < .01)
        clips = {}
        cycle = 0
        while start < length:
            index = cycle % len(paths) if cue['role'] == 'hit' else 0
            if index not in clips:
                clips[index] = pcm(resources, paths[index])*min(1, cue['gain'])
            block = clips[index]
            n = min(len(block), length-start)
            mix[start:start+n] += block[:n]
            cycle += 1
            if repeat:
                start += len(block)
            elif recur:
                start = round((cue['start']+cycle*span)*HZ)
            else:
                break
    mix /= max(1, np.max(abs(mix)))
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(HZ), '-ac', '2',
                    '-i', '-', '-c:a', 'libvorbis', '-q:a', '6', str(out/'music.ogg')],
                   input=mix.tobytes(), check=True)


def unpack(path, props):
    raw = path.read_bytes()
    count, samples = struct.unpack_from('<ii', raw)
    sizes = np.frombuffer(raw, '<i4', len(props), 8).tolist()
    pos = 8+4*len(props)
    poses = np.empty((count, 3+4*len(channels())))
    objects = [np.zeros((count, n, 10), '<f4') for n in sizes]
    lights = []
    for frame in range(samples):
        if frame < count:
            poses[frame] = np.frombuffer(raw, '<f4', poses.shape[1], pos)
            pos += poses.shape[1]*4
            for transforms, n in zip(objects, sizes):
                active = raw[pos]
                pos += 1
                if active:
                    transforms[frame] = np.frombuffer(raw, '<f4', 10*n, pos).reshape(n, 10)
                    pos += n*40
        n, = struct.unpack_from('<i', raw, pos)
        pos += 4
        lights.append(np.frombuffer(raw, '<f4', 15*n, pos).reshape(n, 15))
        pos += n*60
    assert pos == len(raw) and np.isfinite(poses).all()
    return poses, objects, lights


# Newer takes use independent rig controls instead of *_pose names.
RIG = dict(jawopen='jaw_open', jawopenextreme='jaw_open', jawleft='jaw_left', jawright='jaw_right',
           jawfwd='jaw_forward', jawback='jaw_back', mouthup='mouth_up', mouthdown='mouth_down',
           mouthleft='jaw_left', mouthright='jaw_right', tongueout='tongue_forward',
           tonguein='tongue_back', tongueup='tongue_up', tonguedown='tongue_down')
SIDES = dict(eyeblink='blink', eyewiden='wide', eyesquintinner='squint_inner', eyerelax='upperliddown',
             eyeblinkdown='blink', eyelowerlidup='squeeze', eyecheekraise='cheek_up',
             eyeupperlidup='wide', browdown='brow_down', browraiseouter='brow_up',
             browraisein='brow_inner', browdin='brow_squeeze_in', browuin='brow_inner',
             browdout='brow_down', browuout='brow_up', mouthcornerpull='smile', mouthcornerup='smile',
             mouthcornerdown='frown', mouthcornerdepress='frown', mouthcornernarrow='lip_corner_narrow',
             mouthcornerwide='lip_corner_wide', mouthstretch='lip_corner_wide', mouthdimple='dimple',
             mouthlowerlipdepress='lower_lip_down', mouthupperlipraise='upper_lip_raiser',
             nosewrinkle='sneer', nosewrinkleupper='sneer', mouthcheekblow='puff')
for key in ('mouthlipspurse', 'mouthfunnel', 'mouthpress', 'mouthlipstogether', 'mouthlipstowards'):
    for suffix in 'ud':
        SIDES[key+suffix] = 'lip_corner_narrow' if key in ('mouthlipspurse', 'mouthfunnel') else 'lower_lip_up'


def face_key(name):
    if name.endswith('_pose'):
        return name
    if not name.startswith('ctrl_expressions_'):
        return
    ctrl = name.removeprefix('ctrl_expressions_')
    if ctrl in RIG:
        return RIG[ctrl]+'_pose'
    side = ctrl[-1]
    if side not in 'lr':
        return
    if ctrl[:-1] in SIDES:
        return side+'_'+SIDES[ctrl[:-1]]+'_pose'
    if ctrl.startswith('eyelook'):
        return side+'_look_'+ctrl[7:-1]+'_pose'


def face(work, take, times):
    result = {}
    for j, seg in enumerate(take['segments']):
        stop = take['segments'][j+1]['start'] if j+1 < len(take['segments']) else take['end']+1
        mask = (times >= seg['start']) & (times < stop)
        local = np.clip(times[mask]-seg['start'], 0, max(0, seg['stop']-seg['start']-.00001))
        at = seg['offset'] + local % max(.00001, seg['span'])*seg['rate']
        curves = json.loads((work/'Faces'/(Path(seg['path']).name+'.json')).read_bytes())
        for name, keys in curves.items():
            target = face_key(name)
            if not target or not keys:
                continue
            x, y = np.asarray(keys).T
            values = np.interp(at, x, y)
            track = result.setdefault(target, np.zeros(len(times)))
            track[mask] = np.maximum(values, track[mask])
    return {name: np.column_stack((times, v.round(6))).tolist() for name, v in result.items()}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')), encoding='utf8')


def song(resources, work, eid, title, take, dest):
    first, last = timing(take)
    poses, _, _ = unpack(work/'Bake'/(eid+'.bin'), take['props'])
    count = len(poses)
    frames = [*range(count), min(count-1, round(take['loop']*30))]
    keys = [i/30 for i in range(count)]+[float(take['end'])]
    data = retarget(poses[:, 3:].reshape(count, -1, 4), poses[:, :3], frames, keys, first/HZ)
    data.update(scoreDuration=last/HZ, motionLoop=take['loop'])
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/'motion.json', data)
    tracks = face(work, take, np.array(keys))
    if tracks:
        save(dest/'expression.json', dict(tracks=tracks))
    # Wide framing for travelling moves and overhead stage lights.
    distance = 3.65+min(3, max(0, np.ptp(poses[:, 0])-1.25)*.6+max(0, poses[:, 1].max()-1.2))
    if take['fx'] or take['props']:
        distance += .6
    save(dest/'camera.json', dict(source='unity', frames=[
        dict(time=0, pos=[0, 1.24, round(distance, 3)], rot=[0, 1, -.022, 0], fov=36)]))
    save(dest/'credits.json', dict(original_credit=f'Fortnite / {title} / {eid} / {take["label"]}'))
    audio(resources, take, last, dest)
    return len(tracks)


def catalog(resources):
    rows = list(entries(resources))
    def clean(title):
        # REF's Windows glob converts every filename to the system code page.
        # Preserve Unicode in credits, but keep the paths safe for other mods.
        title = unicodedata.normalize('NFKD', title.replace('’', "'")).encode('ascii', 'ignore').decode()
        return re.sub(r'[<>:"/\\|?*]', '_', title).strip().rstrip('.')
    names = Counter(clean(title).casefold() for _, title, _ in rows)
    for eid, title, take in rows:
        name = clean(title)
        if names[name.casefold()] > 1 or name.casefold() == 'miku live':
            name += ' ['+eid.removeprefix('EID_')+']'
        yield eid, title, take, 'Fortnite - '+name


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('resources', 'work', 'out'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if args.prepare:
        prepare(args.resources, args.work)
    else:
        for eid, title, take, folder in catalog(args.resources):
            dest = args.out/folder
            if args.resume and (dest/('music.ogg' if take['audio'] else 'credits.json')).exists():
                continue
            count = song(args.resources, args.work, eid, title, take, dest)
            print(eid, count, folder, sep='\t', flush=True)
