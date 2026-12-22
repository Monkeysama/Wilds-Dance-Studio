"""Convert StagePlayer snapshots to Wilds renderer assets and time-indexed records.

Generate the fragment with stage_shader.py using the project's StageLight.shader.
Use the same ExpTransparent splice as build_effect.py, naming the result
StageSurface.mmtr.240906211 in natives/STM/Art/WildsDanceStudio/Fortnite.
Splice prop.hlsl with build_room.py's room target as PropSurface.mmtr.240906211.
"""
import argparse
import importlib
import json
from pathlib import Path
import struct
import sys
import tempfile

import numpy as np

from bake_library import catalog, save, timing, unpack, HZ
from bake_sockets import read
from build_effect import mesh
from build_song import channels


def surface(tag, mat):
    pbr = mat.get('pbrMetallicRoughness', {})
    textured = 'baseColorTexture' in pbr
    blend = mat.get('alphaMode') == 'BLEND'
    name = tag if textured else ('Stage' if blend else 'Solid')
    color = list(pbr.get('baseColorFactor', [1, 1, 1] if textured else [.78, .82, .89]))
    if blend:
        # Glass and the elemental platform have no opacity in their GLB.
        if 'glass' in mat.get('name', '').lower():
            return name, color[:3]+[.28]
        if tag == 'g063p0':
            return name, [.14, .74, 1, .38]
        if len(color) == 3:
            color.append(.7)
    return name, color


class Art:
    def __init__(self, tools, directory):
        sys.path.insert(0, str(tools))
        import reme_import
        from mdf_clone import Preset
        self.Preset = Preset
        self.solid = tools/'../../assets/materials/self-luminous.mdf2.45'
        self.reme = reme_import.load()
        self.conv = self.reme.Texconv()
        self.parsed = importlib.import_module('reme.modules.mesh.re_mesh_parse')
        self.writer = importlib.import_module('reme.modules.mesh.file_re_mesh')
        self.directory = directory
        self.path = 'Art/WildsDanceStudio/Fortnite/'
        self.models = {}
        directory.mkdir(parents=True, exist_ok=True)
        self.material('Stage', None, {'alphaMode': 'BLEND'})
        self.material('Solid', None, {})
        self.write('light', np.array([[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]]),
                   np.array([[0,1],[1,1],[1,0],[0,0]]), np.array([[0,1,2],[0,2,3]]))

    def material(self, name, png, source):
        from png_to_tex import convert
        mode = source.get('alphaMode', 'OPAQUE')
        vfx = Path(__file__).resolve().parents[2]/'natives/STM/Art/WildsDanceStudio/Nocturne/sweep.mdf2.45'
        preset = self.Preset(vfx if mode == 'BLEND' else self.solid)
        mat = preset.add('Concert')
        slots = {}
        if mode == 'BLEND':
            mat.master = self.path+'StageSurface.mmtr'
            mat.props.update(ColorParam=[0,0,0,1], Emissive_Intensity=[.36],
                             VFX_Param1=[0,0,0,0], VFX_Param2=[1,1,1,1])
        else:
            mat.master = self.path+'PropSurface.mmtr'
            mat.flags[0] = (mat.flags[0] | 5) & ~2
            mat.props.update(Emissive_Power=[0], Emissive_Intensity=[.31], UseDetail=[0],
                             Use_VertexColor_Offset=[0], Film_Blend=[0], Emissive_Color=[0,0,0,1],
                             Ripple_Emit_Pos=[0,22,0,int(bool(png))], Ripple_Color=[1,1,1,1])
            slots.update(EmissiveMap='Art/WildsDanceStudio/Scenes/Shared/black_em.tex',
                         NormalRoughnessOcclusionMap='Art/WildsDanceStudio/WhiteStudio/nrro180.tex',
                         AlphaTranslucentOcclusionSSSMap='Art/WildsDanceStudio/WhiteStudio/atos.tex')
        if png:
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder)/(name+'.png')
                file.write_bytes(png)
                convert(self.reme, self.conv, file, 'BC7_UNORM_SRGB', self.directory, folder)
                slots['BaseDielectricMap'] = self.path+name+'.tex'
                if mode == 'MASK':
                    from PIL import Image
                    alpha = Image.open(file).convert('RGBA').getchannel('A')
                    if alpha.getextrema()[0] < 255:
                        # The native depth pass reads ATOS.R before our V flip.
                        mask = file.with_stem(name+'_atos')
                        zero = Image.new('L', alpha.size)
                        packed = Image.merge('RGBA', (alpha.transpose(Image.Transpose.FLIP_TOP_BOTTOM),
                                                      zero, Image.new('L', alpha.size, 255), zero))
                        packed.save(mask)
                        convert(self.reme, self.conv, mask, 'BC7_UNORM', self.directory, folder)
                        slots['AlphaTranslucentOcclusionSSSMap'] = self.path+mask.stem+'.tex'
                        mat.flags[0] |= 2
                        mat.props['AlphaTest_Ref'] = [source.get('alphaCutoff', .5)]
        for slot in mat.textures:
            if slot[0] in slots:
                slot[1] = slots[slot[0]]
        preset.write(self.directory/(name+'.mdf2.45'))

    def write(self, name, xyz, uv, faces, normals=None, tangents=None):
        model = mesh(self.parsed, xyz, uv, faces)
        if normals is not None:
            part = model.mainMeshLODList[0].visconGroupList[0].subMeshList[0]
            part.normalList = normals
            part.tangentList = np.rint(tangents.clip(-1, 1)*127).astype(np.int8)
        result = self.writer.ParsedREMeshToREMesh(model, 241111606)
        self.writer.writeREMesh(result, str(self.directory/(name+'.mesh.241111606')))

    def prop(self, file):
        if file in self.models:
            return self.models[file]
        data = file.read_bytes()
        end = 20+struct.unpack_from('<I', data, 12)[0]
        glb = json.loads(data[20:end])

        def array(key, width):
            a = glb['accessors'][key]
            v = glb['bufferViews'][a['bufferView']]
            dtype = np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
            return np.ndarray((a['count'], width), dtype, data,
                              end+8+v.get('byteOffset', 0)+a.get('byteOffset', 0),
                              strides=(v.get('byteStride', dtype.itemsize*width), dtype.itemsize))

        parts = []
        for i, part in enumerate(glb['meshes'][0]['primitives']):
            tag = file.stem.split('_')[0]+'p'+str(i)
            mat = glb.get('materials', [{}])[part.get('material', 0)]
            material, color = surface(tag, mat)
            tex = mat.get('pbrMetallicRoughness', {}).get('baseColorTexture')
            if tex is not None:
                image = glb['images'][glb['textures'][tex['index']]['source']]
                view = glb['bufferViews'][image['bufferView']]
                offset = end+8+view.get('byteOffset', 0)
                self.material(tag, data[offset:offset+view['byteLength']], mat)
            at = part['attributes']
            xyz = array(at['POSITION'], 3)
            normals = array(at['NORMAL'], 3)
            tangents = array(at['TANGENT'], 4)
            uv = array(at['TEXCOORD_0'], 2)
            faces = array(part['indices'], 1).reshape(-1, 3)
            # Carry rigid components on their animated joints. Assign each
            # mixed-weight triangle to its strongest joint, keeping it whole.
            joint = np.zeros(len(faces), int)
            if 'JOINTS_0' in at:
                ids = array(at['JOINTS_0'], 4)[faces].reshape(-1, 12)
                w = array(at['WEIGHTS_0'], 4)[faces].reshape(-1, 12)
                weights = np.zeros((len(faces), int(ids.max())+1), np.float32)
                np.add.at(weights, (np.arange(len(faces))[:,None], ids), w)
                joint = weights.argmax(axis=1)
            for bone in np.unique(joint):
                indices, local = np.unique(faces[joint == bone], return_inverse=True)
                name = tag+'b'+str(bone)
                self.write(name, xyz[indices], uv[indices], local.reshape(-1, 3),
                           normals[indices], tangents[indices])
                parts.append((int(bone), name, material, color))
        self.models[file] = parts
        return parts


# The source rig uses both UE sockets and StagePlayer aliases. Preserve each
# socket's authored offset from its anatomical landmark, including weapon bones
# that have their own animation relative to the hand.
def landmark(socket):
    key = socket.lower()
    side = 'L' if 'left' in key or key.endswith(('_l', '_lsocket')) or '_lsword' in key else 'R'
    if key in ('head', 'neck_02'):
        return 'Head'
    if key in ('spine_04', 'fx_chest'):
        return 'Spine_2'
    if key.startswith('pelvis'):
        return 'Hip'
    if 'foot' in key:
        return side+'_Foot'
    if key.startswith(('toe_', 'ball_')):
        return side+'_Toe'
    if key.startswith('lowerarm'):
        return side+'_Forearm'
    if key.startswith('index_03'):
        return side+'_IndexF3'
    if key in ('fx_snap', 'hand_l', 'hand_r') or key.startswith('fx_contrail_hand'):
        return side+'_Hand'
    if any(k in key for k in ('hand', 'weapon', 'sword', 'middle_', 'ring_')):
        return side+'_MiddleF1'


# Some GLBs contain two independently animated handheld objects under a
# single root. The joint numbers refer to skin.joints, not scene node ids.
# These sides follow the hands in the sampled takes (the PPAP pens and Fang
# Dance blades in particular cross over from their nominal sides).
HAND_PARTS = {
    'g056': {4:'L', 5:'R'},  # Snare Solo, keep the drum independent
    'g088': {3:'L', 4:'R'},  # Miner's Shanty
    'g103': {3:'L', 4:'R'},  # Sandstorm drumsticks
    'g108': {10:'R', 'FX_HammerSwing':'R'},  # Ringer hammer and bell
    # Houdini passes A and B between hands. Only C and D stay in the left.
    'g114': {**dict.fromkeys(range(41, 49), 'L'), 'JNT_FlagPole_C':'L', 'JNT_FlagPole_D':'L'},
    'g115': {3:'R', 4:'L', 'JNT_Sword_01':'R', 'JNT_Sword_02':'L'},  # BeatzBunny
    'g130': {5:'R', 6:'L', 'JNT_L_Pen':'R', 'JNT_R_Pen':'L'},
    'g145': {14:'L'},  # Moonlit Mystery arrow
    'g146': {3:'L', 4:'R'},  # I Am Evil Homer forks
    'g166': {i:'L' if i < 10 else 'R' for i in range(3, 17)},  # Frolic
    'g222': {i:'L' for i in range(4, 18)},  # Cupid's Arrow bow
}

# Top faces in the original skinned meshes, before each joint's scale.
DECKS = {'g063': .005, 'g123': .163, 'g159': .159, 'g163': .023}
SEATS = {'g085', 'g089', 'g092', 'g117', 'g121', 'g127', 'g139', 'g150'}
SKATES = {'g137': 'L_Toe', 'g138': 'R_Toe', 'g173': 'L_Toe', 'g174': 'R_Toe'}


def ride_track(model, points, origin, frames, loop):
    # A seated actor follows the original pelvis track. A standing rider
    # additionally needs the support plane, including during a full flip.
    ride = dict(hip=float(points['pelvis'][0, 1]))
    if model not in DECKS:
        return ride
    x, y, z, w = frames[:, 3:7].T
    normal = np.stack((2*(x*y-z*w), 1-2*(x*x+z*z), 2*(y*z+x*w)), axis=1)
    height = (frames[:, :3]*normal).sum(axis=1)+DECKS[model]*frames[:, 8]
    gap = np.minimum.reduce([((points[k][:len(frames)]-origin)*normal).sum(axis=1)-height
                             for k in ('ball_l', 'ball_r')])
    # Release on jumps, throws and spawn/despawn, using the source pose
    # rather than the retargeted feet to decide when contact is intended.
    weight = np.clip((.14-np.abs(gap))/.06, 0, 1)
    weight *= np.clip((frames[:, 8]-.4)/.3, 0, 1)
    weight = np.convolve(np.pad(weight, 1, mode='edge'), [.25, .5, .25], mode='valid')
    planes = np.column_stack((normal, height, weight)).round(6).tolist()
    ride['planes'] = planes+[planes[min(len(frames)-1, round(loop*30))]]
    return ride


def attachments(take, points, layers, lights):
    mapping = channels()
    names, sources = [], []

    def slot(name):
        if not name:
            return 0
        if name not in names:
            names.append(name)
            # Glow sticks pivot on the source wrist. Place that pivot inside
            # the closed hand, keeping the authored tip and trail together.
            key = name.removesuffix('_Surface').replace('_Grip', '_Hand')
            sources.append(points[mapping[key][0]])
        return names.index(name)+1

    props, sticks = [], {}
    for p in take['props']:
        socket = p['socket']
        model = Path(p['model']).name.split('_')[0]
        name = landmark(socket)
        other = None
        if model == 'g164':
            name = name[0]+'_Grip'
            sticks[socket] = name
        elif model in ('g062', 'g324', 'g198'):
            name, other = 'R_MiddleF1', 'L_MiddleF1'
        elif model == 'g142':  # Fang Dance holds the blades crosswise.
            name = 'R_MiddleF1' if socket == 'weapon_l' else 'L_MiddleF1'
        elif model == 'g152':
            name = 'L_MiddleF1' if socket.endswith('02') else 'R_MiddleF1'
        elif model in SKATES:
            name = SKATES[model]
        elif model in ('g154', 'g157'):
            name = 'L_MiddleF1'
        elif model in ('g094', 'g099', 'g131', 'g156'):
            name = 'R_MiddleF1'
        elif model in ('g091', 'g223'):
            name, other = 'R_MiddleF1', 'L_MiddleF1'
        overrides = {k:slot(side+'_MiddleF1') for k, side in HAND_PARTS.get(model, {}).items()}
        props.append((slot(name), slot(other), overrides))

    ids, hits, emitters = [], {}, {}
    for i, (groups, frame) in enumerate(zip(layers, lights)):
        keys = np.zeros(len(frame), '<i2')
        for start, end, socket, prop, layer, point in groups:
            if prop:
                base, _, overrides = props[prop-1]
                key = overrides.get(socket, base)
            else:
                bone, _, plane = socket.partition('@')
                name = sticks.get(bone) or landmark(bone)
                key = slot(name+'_Surface' if plane == 'water' else name)
            if key and layer < 0:
                # A burst stays at its first contact even when the dancer
                # steps away. The layer id distinguishes overlapping impacts.
                if layer not in hits:
                    hits[layer] = (-len(hits)-1, key, i)
                key = hits[layer][0]
            elif key and (prop or socket in sticks):
                # Two ends of one rotating prop can move in opposite
                # directions between 30 Hz samples. Track each emitter.
                if layer not in emitters:
                    emitters[layer] = (key, np.full((len(lights), 3), np.nan, '<f4'))
                emitters[layer][1][i] = point
            keys[start:end] = key
        ids.append(keys)
    owners = []
    for layer, (key, positions) in emitters.items():
        relative = positions-sources[key-1]
        if names[key-1].endswith('_Grip'):
            # Absolute tip relative to the grip. Runtime rotates the rigid
            # shaft about its grip, including the last partial sample.
            track = relative
        else:
            track = np.pad(np.diff(relative, axis=0), ((0, 1), (0, 0)))
        track[~np.isfinite(track)] = 0
        if np.max(np.abs(track), initial=0) < .0001:
            continue
        owners.append(key)
        sources.append(track)
        for i, groups in enumerate(layers):
            for start, end, _, _, source, _ in groups:
                if source == layer:
                    ids[i][start:end] = len(sources)
    return props, ids, names, sources, [v[1:] for v in hits.values()], owners


def convert(art, resources, work, eid, take, dest):
    poses, objects, lights = unpack(work/'Bake'/(eid+'.bin'), take['props'])
    points, layers = read(work/'Sockets', eid, len(poses), lights)
    exit_props = {cue['propIndex']: cue for cue in take['fx'] if cue.get('onExit')}
    bindings, ids, names, sources, hits, owners = attachments(take, points, layers, lights)
    # Clip.sample centers motion on the initial hip in the horizontal plane.
    origin = points['pelvis'][0].copy()
    origin[1] = 0
    peak = max(map(len, lights))
    parts, matrices = [], []
    for prop_index, (definition, transforms, (base, other, overrides)) in enumerate(zip(take['props'], objects, bindings), 1):
        model = definition['model']
        for bone, name, material, color in art.prop(resources/(model+'.stageprop')):
            frames = transforms[:, bone].copy()
            frames[:, [0, 4, 5]] *= -1
            frames[:, :3] -= origin
            valid = (np.abs(frames[:, 7:]).min(axis=1) > .00001) & np.isfinite(frames).all(axis=1)
            frames[~valid] = 0
            if not valid.any():
                continue
            if model.endswith('Glow_Stick'):
                color = [.2,1,1] if 'left' in definition['socket'].lower() else [1,.28,.69]
            part = dict(kind=name, material=material, color=color)
            if prop_index in exit_props:
                part['hideOnExit'] = True
            socket = overrides.get(bone, base)
            if socket:
                part['socket'] = socket
            if other:
                part['support'] = other
            if model.endswith('Glow_Stick'):
                # Metres along local Y in StageEffects.PropInstance.Pose.
                part.update(grip=.075, tip=.294)
            parts.append(part)
            matrices.append(frames)
    assert not take['props'] or parts, eid
    assert not take['fx'] or peak, eid
    dest.mkdir(parents=True, exist_ok=True)
    with (dest/'stage.bin').open('wb') as out:
        if parts:
            out.write(np.stack(matrices, axis=1).tobytes())
        if peak:
            for frame, keys, ranges in zip(lights, ids, layers):
                assert np.isfinite(frame).all(), eid
                out.write(struct.pack('<I', len(frame)))
                frame = frame.copy()
                frame[:, :3] -= origin
                # 22 is the existing WDS prop shader. Move only StarPanel.
                frame[frame[:, 9] == 22, 9] = 28
                if exit_props:
                    for begin, stop, socket, prop, _, _ in ranges:
                        if prop in exit_props and socket == 'JNT_Sign':
                            # Clean Up estimates the 45 cm sign's centre in
                            # metres. StagePlayer applied its usual cm scale.
                            center = exit_props[prop]['pos'][1]
                            burst = frame[begin:stop]
                            burst[:, 1] += center*(1-.01)
                            burst[burst[:, 9] == 3, 7:9] *= center/.39
                out.write(frame.tobytes())
                if names:
                    out.write(keys.tobytes())
        if names:
            refs = np.stack(sources, axis=1)
            refs[:, :len(names)] -= origin
            out.write(refs.tobytes())
    first, end = timing(take)
    score = dict(effect='Stage', props=parts, frames=len(poses), peak=peak,
                 samples=len(lights) if peak else 0, start=first/HZ, period=(end-first)/HZ)
    if parts:
        model = parts[0]['kind'].split('p')[0]
        if model in DECKS or model in SEATS:
            score['ride'] = ride_track(model, points, origin, matrices[0], take['loop'])
        elif model in SKATES:
            # Distance below sole, then source toe clearance above the binding.
            score['skates'] = [.081, .02] if model in ('g137', 'g138') else [.055, .03]
    if exit_props:
        score['exitFrames'] = len(lights) - max(len(poses), round(end*30/HZ))
        assert score['exitFrames'] == 28, eid
    if names:
        score.update(sockets=names, bursts=hits, emitters=owners)
    save(dest/'effects.json', score)
    print('BAKED', eid, peak, len(parts), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('resources','work','songs','art','tools'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    art = Art(args.tools, args.art)
    for eid, _, take, folder in catalog(args.resources):
        if take['props'] or take['fx']:
            convert(art, args.resources, args.work, eid, take, args.songs/folder)
