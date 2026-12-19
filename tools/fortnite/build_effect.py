"""Convert the Unity ring and three illumination textures to loose Wilds assets.

Use the re-engine-modding MDF tools for mdf_tools. Build the companion shader
with the skill's MMTR Workbench backend from Base_ATOS_Emit_VFX_ExpTransparent:

python -I -B <mmtr>/build_spliced_mmtr.py <original.mmtr.240906211>
    --target exptransparent --targets <mmtr>/splice_targets.py --app-dir <workbench>
    --fragment tools/fortnite/concert.hlsl --work <empty> --out <out>/Concert.mmtr.240906211
"""
import argparse
import importlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile

import numpy as np


def ring(file):
    # StagePropImporter reads this prop as a single indexed GLB primitive.
    data = file.read_bytes()
    end = 20+struct.unpack_from('<I', data, 12)[0]
    glb = json.loads(data[20:end])
    part = glb['meshes'][0]['primitives'][0]
    def view(index, dtype, width):
        a = glb['accessors'][index]
        v = glb['bufferViews'][a['bufferView']]
        offset = end+8+v.get('byteOffset', 0)+a.get('byteOffset', 0)
        return np.ndarray((a['count'], width), dtype, data, offset,
                          strides=(v.get('byteStride', dtype.itemsize*width), dtype.itemsize))
    xyz = view(part['attributes']['POSITION'], np.dtype('<f4'), 3).copy()
    faces = view(part['indices'], np.dtype('<u2'), 1).reshape(-1, 3)
    radius = np.linalg.norm(xyz[:, :2], axis=1)
    angle = np.arctan2(xyz[:, 1], -xyz[:, 0])/math.tau
    xyz[:, :2] *= (1+1.9*(radius-.993)/radius)[:, None]
    return xyz, np.column_stack((angle, 1-radius)), faces


def mesh(parsed, xyz, uv, faces):
    model = parsed.ParsedREMesh()
    model.bufferHasPosition = model.bufferHasNorTan = model.bufferHasUV = True
    lod, group, part = parsed.LODLevel(), parsed.VisconGroup(), parsed.SubMesh()
    model.mainMeshLODList.append(lod)
    lod.visconGroupList.append(group)
    group.subMeshList.append(part)
    model.materialNameList.append('Concert')
    part.materialIndex = part.subMeshIndex = 0
    part.vertexPosList, part.uvList, part.faceList = xyz.tolist(), uv.tolist(), faces.tolist()
    part.normalList = [(0, 0, 1)]*len(xyz)
    part.tangentList = [(127, 0, 0, 127)]*len(xyz)
    part.uv2List = part.colorList = None
    for axis, lo, hi in zip('xyz', xyz.min(0), xyz.max(0)):
        setattr(model.boundingBox.min, axis, float(lo)-.005)
        setattr(model.boundingBox.max, axis, float(hi)+.005)
    model.boundingSphere.r = float(np.linalg.norm(xyz, axis=1).max())+.01
    return model


def build(resources, out, mdf_tools):
    sys.path.insert(0, str(mdf_tools))
    import reme_import
    from mdf_clone import Preset
    from png_to_tex import convert
    reme = reme_import.load()
    parsed = importlib.import_module('reme.modules.mesh.re_mesh_parse')
    writer = importlib.import_module('reme.modules.mesh.file_re_mesh')
    out.mkdir(parents=True, exist_ok=True)
    panel = (np.array([[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]]),
             np.array([[0,1],[1,1],[1,0],[0,0]]), np.array([[0,1,2],[0,2,3]]))
    inner = ring(resources/'Props/g031_SM_Emote_JadeTowel_Ring4.stageprop')
    for name, geometry in [('panel', panel), ('ring', inner)]:
        model = writer.ParsedREMeshToREMesh(mesh(parsed, *geometry), 241111606)
        writer.writeREMesh(model, str(out/(name+'.mesh.241111606')))

    preset = Preset(Path(__file__).resolve().parents[2]/'natives/STM/Art/WildsDanceStudio/Nocturne/sweep.mdf2.45')
    mat = preset.add('Concert')
    root = 'Art/WildsDanceStudio/JadeTowel/'
    mat.master = root+'Concert.mmtr'
    mat.props.update(ColorParam=[0,0,0,1], BB_Min=[-1,-1,-.01,0], BB_Max=[1,1,.1,0],
                     Emissive_Intensity=[2.6], VFX_Param1=[1,1,1,1], VFX_Param2=[1,0,.86,.8])
    slots = dict(BaseDielectricMap='T_Emote_JadeTowel_ColorCurve3',
                 AlphaTranslucentOcclusionSSSMap='T_Emote_JadeTowel_PixelNoise',
                 EmissiveMap='T_Emote_Jade_WaveformMod')
    conv = reme.Texconv()
    with tempfile.TemporaryDirectory() as temp:
        for slot in mat.textures:
            if slot[0] in slots:
                name = slots[slot[0]]
                slot[1] = root+name+'.tex'
                convert(reme, conv, resources/'MikuLive'/(name+'.png'), 'BC7_UNORM', out, temp)
    preset.write(out/'Concert.mdf2.45')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('resources', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('mdf_tools', type=Path)
    args = parser.parse_args()
    build(args.resources, args.out, args.mdf_tools)
