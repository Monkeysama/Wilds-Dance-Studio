"""Convert StagePlayer snapshots to Wilds renderer assets and time-indexed records.

Generate the fragment with stage_shader.py using the project's StageLight.shader.
Use the same ExpTransparent splice as build_effect.py, naming the result
StageSurface.mmtr.240906211 in natives/STM/Art/WildsDanceStudio/Fortnite.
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
from build_effect import mesh


class Art:
    def __init__(self, tools, directory):
        sys.path.insert(0, str(tools))
        import reme_import
        from mdf_clone import Preset
        self.Preset = Preset
        self.reme = reme_import.load()
        self.conv = self.reme.Texconv()
        self.parsed = importlib.import_module('reme.modules.mesh.re_mesh_parse')
        self.writer = importlib.import_module('reme.modules.mesh.file_re_mesh')
        self.directory = directory
        self.path = 'Art/WildsDanceStudio/Fortnite/'
        self.models = {}
        directory.mkdir(parents=True, exist_ok=True)
        self.material('Stage', None)
        self.write('light', np.array([[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]]),
                   np.array([[0,1],[1,1],[1,0],[0,0]]), np.array([[0,1,2],[0,2,3]]))

    def material(self, name, png):
        from png_to_tex import convert
        preset = self.Preset(Path(__file__).resolve().parents[2]/'natives/STM/Art/WildsDanceStudio/Nocturne/sweep.mdf2.45')
        mat = preset.add('Concert')
        mat.master = self.path+'StageSurface.mmtr'
        mat.props.update(ColorParam=[0,0,0,1], Emissive_Intensity=[.36],
                         VFX_Param1=[0,0,0,0], VFX_Param2=[1,1,1,1])
        if png:
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder)/(name+'.png')
                file.write_bytes(png)
                convert(self.reme, self.conv, file, 'BC7_UNORM_SRGB', self.directory, folder)
            for slot in mat.textures:
                if slot[0] == 'BaseDielectricMap':
                    slot[1] = self.path+name+'.tex'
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
            tex = mat.get('pbrMetallicRoughness', {}).get('baseColorTexture')
            if tex is not None:
                image = glb['images'][glb['textures'][tex['index']]['source']]
                view = glb['bufferViews'][image['bufferView']]
                offset = end+8+view.get('byteOffset', 0)
                self.material(tag, data[offset:offset+view['byteLength']])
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
                parts.append((int(bone), name, tag if tex is not None else 'Stage'))
        self.models[file] = parts
        return parts


def convert(art, resources, work, eid, take, dest):
    poses, objects, lights = unpack(work/'Bake'/(eid+'.bin'), take['props'])
    peak = max(map(len, lights))
    parts, matrices = [], []
    for definition, transforms in zip(take['props'], objects):
        model = definition['model']
        for bone, name, material in art.prop(resources/(model+'.stageprop')):
            frames = transforms[:, bone].copy()
            frames[:, [0, 4, 5]] *= -1
            valid = (np.abs(frames[:, 7:]).min(axis=1) > .00001) & np.isfinite(frames).all(axis=1)
            frames[~valid] = 0
            if not valid.any():
                continue
            color = [1, 1, 1] if material != 'Stage' else [.78, .82, .89]
            if model.endswith('Glow_Stick'):
                color = [.2,1,1] if 'left' in definition['socket'].lower() else [1,.28,.69]
            parts.append(dict(kind=name, material=material, color=color))
            matrices.append(frames)
    assert not take['props'] or parts, eid
    assert not take['fx'] or peak, eid
    dest.mkdir(parents=True, exist_ok=True)
    with (dest/'stage.bin').open('wb') as out:
        if parts:
            out.write(np.stack(matrices, axis=1).tobytes())
        if peak:
            for frame in lights:
                assert np.isfinite(frame).all(), eid
                out.write(struct.pack('<I', len(frame)))
                out.write(frame.tobytes())
    first, end = timing(take)
    save(dest/'effects.json', dict(effect='Stage', props=parts, frames=len(poses),
                                   peak=peak, samples=len(lights) if peak else 0,
                                   start=first/HZ, period=(end-first)/HZ))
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
