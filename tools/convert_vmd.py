"""Bake a PMX/VMD dance to the world-rotation tracks read by the Wilds player."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tools.arm_axis_alignment import from_to
from tools.hand_geometry import finger_geometry
from tools.pelvis_calibration import inverse, reflect, reflect_quat, scale
from tools.source_constrained_pose import ConstrainedSourcePose, unit
from tools.source_leg_ik import resolve_leg
from tools.source_motion_export import SIDES, TARGET_SOURCE
from tools.source_motion_pipeline import load_inputs
from tools.source_motion_policy import audit, track_statistics
from tools.source_pose import IDENTITY, SourcePose, dot, length, minus, plus, quat_mul, quat_rotate
from tools.vmd_media import camera_frames, morph_tracks, read_media

FPS = 30
# Mean upper + lower leg length of the two measured hunter rigs, in metres.
LEG_LENGTH = 0.82
FINGERS = {'Thumb': '親指', 'IndexF': '人指', 'MiddleF': '中指', 'RingF': '薬指', 'PinkyF': '小指'}


def tracks(bones):
    mapping = dict(TARGET_SOURCE)
    # A PMX may have only two spine segments. The live rig fills its intermediate joints.
    if '上半身3' not in bones:
        mapping['Spine_1'] = '上半身2'
        del mapping['Spine_2']
    for side, prefix in SIDES.items():
        for target, source in [('Thigh', '足'), ('Knee', 'ひざ'), ('Shin', 'ひざ'),
                               ('Foot', '足首'), ('Toe', 'つま先')]:
            mapping[f'{side}_{target}'] = prefix + source
        for finger, name in FINGERS.items():
            for i in range(3):
                source = prefix + name + '０１２３'[i if finger == 'Thumb' else i + 1]
                if source in bones:
                    mapping[f'{side}_{finger}{i+1}'] = source
    return mapping


def alignments(rest, mapping):
    # The player uses the hunter's local X for arms and -Y for legs.
    def align(axis, start, end):
        direction = minus(rest.bone_world(end)[0], rest.bone_world(start)[0])
        return from_to(axis, reflect(direction))

    result = {}
    for side, prefix in SIDES.items():
        arm = (1 if side == 'L' else -1, 0, 0)
        result[side+'_UpperArm'] = align(arm, prefix+'腕', prefix+'ひじ')
        forearm = align(arm, prefix+'ひじ', prefix+'手首')
        for key in mapping:
            if key.startswith(side+'_') and key.split('_')[1].startswith(('Forearm', 'Hand', *FINGERS)):
                result[key] = forearm
        result[side+'_Thigh'] = align((0,-1,0), prefix+'足', prefix+'ひざ')
        result[side+'_Knee'] = result[side+'_Shin'] = align((0,-1,0), prefix+'ひざ', prefix+'足首')
    return result


def leg_rotations(pose, prefix, chain, enabled):
    thigh, knee, foot, toe = (prefix+n for n in ('足', 'ひざ', '足首', 'つま先'))
    if enabled[prefix+'足ＩＫ']:
        if chain:
            pose.solve_leg(prefix, chain)
        else:
            # Authored knee keys supply the bend plane. Preserve twist when aiming both links.
            solved = resolve_leg(pose, prefix)
            for parent, child, goal in ((thigh, knee, solved['knee']), (knee, foot, solved['foot'])):
                origin, world = pose.bone_world(parent)
                delta = from_to(minus(pose.bone_world(child)[0], origin), minus(goal, origin))
                parent_q = pose.world(pose.by_name[parent]['parent'])[1]
                inv = (parent_q[0], *(-v for v in parent_q[1:]))
                pose.set_local_rotation(parent, quat_mul(inv, quat_mul(delta, world)))

    pos, rotation = pose.bone_world(foot)
    if enabled[prefix+'つま先ＩＫ'] and prefix+'つま先ＩＫ' in pose.by_name:
        target = pose.bone_world(prefix+'つま先ＩＫ')[0]
        delta = from_to(minus(pose.bone_world(toe)[0], pos), minus(target, pos))
        rotation = quat_mul(delta, rotation)
    # 足首D is an additive ankle channel, not a second copy of the inherited leg chain.
    rotation = quat_mul(rotation, pose.sample(foot+'D')[1])
    return {foot: rotation, toe: quat_mul(rotation, pose.sample(toe)[1])}


def exported_rotation(q, correction):
    w, x, y, z = unit(quat_mul(reflect_quat(q), correction))
    # Undo the player's X-axis basis change. JSON stores xyzw.
    return [round(v, 8) for v in (x, -y, -z, w)]


def arm_geometry(rest, mapping, axes, factor):
    chest = 'Spine_2' if 'Spine_2' in mapping else 'Spine_1'
    result = {'version': 1, 'chest': chest}
    shoulders = []
    for side, prefix in SIDES.items():
        palm_keys = [side+'_'+finger+'1' for finger in ('IndexF','MiddleF','PinkyF')]
        if any(key not in mapping for key in palm_keys):
            return None
        collar, shoulder, elbow, wrist = (rest.bone_world(prefix+bone)[0] for bone in ('肩','腕','ひじ','手首'))
        index, middle, pinky = (rest.bone_world(mapping[key])[0] for key in palm_keys)
        forward = reflect(minus(middle,wrist))
        if length(forward)<1e-7:
            return None
        forward = unit(forward)
        across = reflect(minus(index,pinky))
        across = minus(across,scale(forward,dot(across,forward)))
        if length(across)<1e-7:
            return None
        across = unit(across)
        orient = from_to((1 if side=='L' else -1,0,0),forward)
        palm = quat_mul(from_to(quat_rotate(orient,(0,0,1)),across),orient)
        result[side] = dict(upper=length(minus(elbow,shoulder))*factor,
                            lower=length(minus(wrist,elbow))*factor,
                            collar=unit(reflect(minus(shoulder,collar))),
                            palm=quat_mul(inverse(axes[side+'_Hand']),palm),
                            palmOffset=quat_rotate(inverse(palm),reflect(scale(
                                minus(scale(plus(plus(index,middle),pinky),1/3),wrist),factor))))
        shoulders.append(shoulder)
    result['span'] = length(minus(*shoulders))*factor
    return result if result['span']>1e-7 else None


def arm_goals(pose, mapping, calibration, factor):
    chest_q = inverse(unit(pose.bone_world(mapping[calibration['chest']])[1]))
    left, right = (pose.bone_world(prefix+'腕')[0] for prefix in SIDES.values())
    center = scale(plus(left,right),.5)
    def local(point):
        return [round(v,7) for v in scale(reflect(quat_rotate(chest_q,minus(point,center))),factor)]
    return {side:{key:local(pose.bone_world(prefix+name)[0]) for key,name in
                  (('shoulder','腕'),('elbow','ひじ'),('wrist','手首'))} for side,prefix in SIDES.items()}


def bake(pmx, motion, reader, sections):
    rest = SourcePose(pmx).at(0)
    mapping = tracks(rest.by_name)
    names = set(mapping.values())
    for prefix in SIDES.values():
        names.add(prefix+'足ＩＫ')
        if prefix+'つま先ＩＫ' in rest.by_name:
            names.add(prefix+'つま先ＩＫ')
    audit_result = audit(pmx, motion, names, sparse_local_rest=names)
    issues = [v for v in audit_result['issues'] if v['kind'] != 'fixed_axis_key_mismatch']
    if issues:
        raise ValueError(f'Unsupported PMX/VMD dependencies: {issues}')
    # Wilds folds the auxiliary hand twist into the wrist track. Keep its axial
    # component without turning off-axis swing into a roll when the sign flips.
    axial_twists = set()
    for prefix in SIDES.values():
        forearm = rest.by_name[prefix+'ひじ']
        twist = rest.by_name.get(prefix+'手捩')
        wrist = rest.by_name[prefix+'手首']
        if twist and twist['parent'] == forearm['id'] and wrist['parent'] == twist['id']:
            axial_twists.add(twist['name'])
    pose = ConstrainedSourcePose(pmx, motion, reader, names, axial_twists=axial_twists)
    axes = alignments(rest, mapping)
    lengths = [rest.leg(p) for p in SIDES.values()]
    factor = LEG_LENGTH / (sum(leg['upper'] + leg['lower'] for leg in lengths) / 2)
    arm_calibration = arm_geometry(rest,mapping,axes,factor)
    chains = {}
    enabled = {}
    for prefix in SIDES.values():
        if track_statistics(motion, prefix+'ひざ')['local_identity']:
            chains[prefix] = pose.validate_leg(prefix)
        for ik in ('足ＩＫ', 'つま先ＩＫ'):
            enabled[prefix+ik] = motion[b'bones'][(prefix+'足ＩＫ').encode('cp932')] is not None
    events = iter(sorted(sections['ik_states'], key=lambda row: row['frame']))
    event = next(events, None)
    last = int(motion[b'max_frame'])
    if last < 1 or not any(motion[b'bones'][n.encode('cp932')] for n in names | {'センター'}):
        raise ValueError('No playable body animation')
    frames = []
    for i in range(last + 1):
        while event and event['frame'] <= i:
            for change in event['switches']:
                if change['name'] in enabled:
                    enabled[change['name']] = change['enabled']
            event = next(events, None)
        pose.at(i)
        overrides = {}
        for prefix in SIDES.values():
            overrides.update(leg_rotations(pose, prefix, chains.get(prefix), enabled))
        bones = {}
        for key, name in mapping.items():
            q = overrides[name] if name in overrides else pose.bone_world(name)[1]
            bones[key] = {'wrot': exported_rotation(q, axes.get(key, IDENTITY))}
        # The handle marks intended support independently of the hunter's leg lengths.
        for side, prefix in SIDES.items():
            key = prefix+'足ＩＫ'
            if enabled[key]:
                bones[side+'_Foot']['ik'] = scale(reflect(pose.bone_world(key)[0]), factor)
        # Preserve all Center travel. The player subtracts frame zero and mirrors X.
        mid = scale(plus(pose.bone_world('左足')[0], pose.bone_world('右足')[0]), .5)
        x, y, z = scale(reflect(mid), factor)
        bones['Hip']['wpos'] = [-x, y, z]
        frame = {'time': i / FPS, 'bones': bones}
        if arm_calibration:
            frame['arms'] = arm_goals(pose,mapping,arm_calibration,factor)
        frames.append(frame)
    data = dict(fps=FPS, duration=last/FPS, frameCount=len(frames), boneList=list(mapping),
                bindMap={k: [0,0,0,1] for k in mapping}, frames=frames)
    hip = (rest.bone_world('左足')[0][1]+rest.bone_world('右足')[0][1])/2
    shoulder = (rest.bone_world('左肩')[0][1]+rest.bone_world('右肩')[0][1])/2
    data['cameraRig'] = dict(head=(rest.bone_world('頭')[0][1]-hip)*factor,
                             shoulder=(shoulder-hip)*factor)
    if arm_calibration:
        data['armGeometry'] = arm_calibration
        data['handGeometry'] = finger_geometry(rest,mapping,axes,arm_calibration)
    return data


def convert(pmx_path, vmd_path, output, contacts=None):
    pmx, motion, reader, info = load_inputs(pmx_path, vmd_path)
    data = {'source':'vmd',**bake(pmx, motion, reader, info['trailing_sections'])}
    if contacts is not None:
        data['handContacts'] = json.loads(contacts.read_text(encoding='utf-8'))
    data['name'] = vmd_path.stem
    result = json.dumps(data, allow_nan=False, separators=(',', ':'))
    output.write_text(result, encoding='utf-8')
    return data


def export_expression(vmd_path, library, name):
    tracks=morph_tracks(read_media(vmd_path)[0])
    output=library/'expression'/(name+'_morph.json')
    if output.exists():
        try:
            old=json.loads(output.read_bytes())
        except (UnicodeError,ValueError):
            return output
        if not isinstance(old,dict) or old.get('source')!='vmd-converter':
            return output
        if not tracks:
            output.unlink()
    if not tracks:
        return None
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({'source':'vmd-converter','tracks':tracks},ensure_ascii=False,allow_nan=False,separators=(',',':')),
                      encoding='utf-8')
    return output


def export_camera(pmx_path, vmd_path, library, name, origin=(0,0,0)):
    keys=read_media(vmd_path)[1]
    if not keys:
        return None
    from tools.pmx_skeleton import read_pmx_skeleton
    pose=SourcePose(read_pmx_skeleton(pmx_path)).at(0)
    legs=[pose.leg(side) for side in SIDES.values()]
    factor=LEG_LENGTH/(sum(leg['upper']+leg['lower'] for leg in legs)/len(legs))
    frames=camera_frames(keys,factor,origin)
    output=library/'camera'/(name+'_camera.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({'source':'vmd','generator':'vmd-converter','fps':60,'frames':frames},ensure_ascii=False,allow_nan=False,
                                 separators=(',',':')),encoding='utf-8')
    return output


def publish(pmx,vmd,output,contacts=None,camera=None):
    song=output.name=='motion.json'
    if not song and output.parent.name!='animation':
        return convert(pmx,vmd,output,contacts)
    library=output.parent.parent
    name=output.parent.name if song else output.name.removesuffix('_bones.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=library) as directory:
        stage=Path(directory)
        bones=stage/output.name
        clip=convert(pmx,vmd,bones,contacts)
        expression=export_expression(vmd,stage,name)
        lens=export_camera(pmx,camera or vmd,stage,name,clip['frames'][0]['bones']['Hip']['wpos'])
        if camera and not lens:
            raise ValueError('--camera-vmd contains no camera keys')
        changes=[]
        camera_path=output.parent/'camera.json' if song else library/'camera'/(name+'_camera.json')
        face_path=output.parent/'expression.json' if song else library/'expression'/(name+'_morph.json')
        for path,new,tag in ((camera_path,lens,'generator'),(face_path,expression,'source')):
            if path.exists():
                try:
                    old=json.loads(path.read_bytes())
                except (UnicodeError,ValueError):
                    continue
                if not isinstance(old,dict) or old.get(tag)!='vmd-converter':
                    continue
            if new or path.exists():changes.append((path,new))
        undo=[]
        try:
            for path,new in changes+[(output,bones)]:
                path.parent.mkdir(parents=True,exist_ok=True)
                backup=stage/('old-'+path.name) if path.exists() else None
                if backup:shutil.copyfile(path,backup)
                if new:new.replace(path)
                else:path.unlink()
                undo.append((path,backup))
        except OSError:
            for path,backup in reversed(undo):
                if backup:backup.replace(path)
                else:path.unlink()
            raise
        return clip


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pmx', type=Path)
    parser.add_argument('vmd', type=Path)
    parser.add_argument('output', type=Path, help='Songs/VMD/<title>/motion.json or a legacy *_bones.json')
    parser.add_argument('--contacts', type=Path, help='Optional explicit hand contact annotation')
    parser.add_argument('--camera-vmd', type=Path, help='Optional companion camera VMD')
    args = parser.parse_args()
    if args.output.name!='motion.json' and not args.output.name.endswith('_bones.json'):
        parser.error('output must be motion.json or end in _bones.json')
    if args.camera_vmd and args.output.name!='motion.json' and args.output.parent.name!='animation':
        parser.error('--camera-vmd expects motion.json or an output in the library animation folder')
    clip = publish(args.pmx,args.vmd,args.output,args.contacts,args.camera_vmd)
    print(f"{args.output}: {clip['frameCount']} samples, {len(clip['boneList'])} bones, {clip['duration']:.3f} s")
