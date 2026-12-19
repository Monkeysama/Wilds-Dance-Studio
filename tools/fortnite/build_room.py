"""Bake the two DanceStudio environments from the user's Unity project.

Run with Resources, output, mdf_tools and a scratch HLSL path. Build the companion
room.mmtr.240906211 with build_spliced_mmtr.py on the non-MultiBlend
Base_ATOS_Emit_FX_Detail_DetailColLayer, --targets room_target.py --target room
--fragment <scratch HLSL>. Both rooms share the same resources.
"""
import argparse
import importlib
import math
from pathlib import Path
import sys

import numpy as np
from build_effect import mesh


def fragment(resources):
    floor = (resources/'Platform.shader').read_text(encoding='utf8')
    sky = (resources/'Horizon.shader').read_text(encoding='utf8')
    blue = (resources/'PreviewRoom.cginc').read_text(encoding='utf8')
    preview = blue[blue.index('float3 previewRoom'):].replace('_ScreenParams', 'screenSize')
    functions = floor[floor.index('float contact'):floor.index('float4 frag')]
    grid = floor[floor.index('float r=length(p)'):floor.index('col*=1-.64')]
    grid = grid.replace('col+=cyan', 'col+=controls.y*cyan')
    contact = floor[floor.index('float2 delta=p-_Hips'):floor.index('return float4(lerp(bg')]
    shadow = floor[floor.index('col*=1-.64'):floor.index('float3 fog')]
    horizon = sky[sky.index('float h=max'):sky.index('return float4(c,1)')]
    # The cover and the floor use one draw call, with a separate UV range
    # for the wall. SV_Position is measured in internal render pixels.
    return f"""//@INPUT_STRUCT
cbuffer UserMaterial : register(b0) {{ float4 data[60]; }}
cbuffer SceneInfo : register(b1) {{ float4 scene[24]; }}
cbuffer Tonemap : register(b2) {{ float4 tone; }}
cbuffer RangeCompressInfo : register(b3) {{ float4 compression; }}
#define screenSize scene[23]
#define controls data[23]
#define _DancePreview float4(controls.z,.5,.5,1)
{preview}
{functions}
void main(Input i, out float3 base : SV_Target0, out float3 emit : SV_Target1,
          out float roughness : SV_Target2) {{
    float2 uv=float2(i.a.w,i.b.x);
    float2 p=uv*32*controls.x;
    float3 _Hips=data[0].xyz, _FootL=data[8].xyz, _ToeL=data[10].xyz;
    float3 _FootR=data[12].xyz, _ToeR=data[14].xyz;
    float2 screen=i.p.xy*scene[23].zw;
    float3 bg=previewRoom(float4(screen.x,1-screen.y,0,1));
    {contact}
    {grid}
    {shadow}
    float3 d=normalize(float3(1,uv.y-controls.w,0));
    {horizon}
    float wall=step(1.5,uv.x);
    float3 dark=lerp(lerp(col,float3(.062,.116,.166),smoothstep(4.,12.,r)),c,wall);
    float3 bright=lerp(bg,float3(.007,.045,.239),weight*(1-wall));
    float3 rgb=lerp(dark,bright,step(.5,controls.z));
    float exposure=max(.00000001,tone.x*compression.x*compression.y);
    base=0;
    emit=pow(saturate(rgb),2.2)*data[33].w/exposure;
    roughness=1;
}}
"""


def shell():
    # 32 m radius, facing inward. Preserve local metre coordinates on the
    # floor and encode height / radius on the walls for the sky gradient.
    xyz, uv, triangles = [], [], []
    n = 96
    for i in range(n):
        a = i*math.tau/n
        x, z = math.sin(a), math.cos(a)
        xyz.extend([[32*x, 0, 32*z], [32*x, 0, 32*z], [32*x, 32, 32*z]])
        uv.extend([[x, z], [2, 0], [2, 1]])
        j, k = 3*i, 3*((i+1)%n)
        triangles.extend([[3*n, j, k], [j+1, k+1, j+2], [k+1, k+2, j+2], [3*n+1, k+2, j+2]])
    xyz.extend([[0, 0, 0], [0, 32, 0]])
    uv.extend([[0, 0], [2, 1]])
    return np.asarray(xyz), np.asarray(uv), np.asarray(triangles)


def build(out, tools):
    sys.path.insert(0, str(tools))
    import reme_import
    from mdf_clone import Preset
    reme_import.load()
    parsed = importlib.import_module('reme.modules.mesh.re_mesh_parse')
    writer = importlib.import_module('reme.modules.mesh.file_re_mesh')
    out.mkdir(parents=True, exist_ok=True)
    xyz, uv, faces = shell()
    # RE-Mesh-Editor flips V on write. These UVs carry signed stage
    # coordinates, so the origin must reach the shader as (0, 0).
    uv[:, 1] = 1 - uv[:, 1]
    model = mesh(parsed, xyz, uv, faces)
    model.materialNameList[0] = 'Ground'
    part = model.mainMeshLODList[0].visconGroupList[0].subMeshList[0]
    part.normalList = [(0, 1, 0)] * len(xyz)
    writer.writeREMesh(writer.ParsedREMeshToREMesh(model, 241111606), str(out/'stage.mesh.241111606'))
    preset = Preset(tools/'../../assets/materials/self-luminous.mdf2.45')
    mat = preset.add('Ground')
    mat.master = 'Art/WildsDanceStudio/Scenes/DanceStudio/room.mmtr'
    mat.flags[0] |= 5
    mat.props.update(Emissive_Power=[0], Emissive_Intensity=[.6], UseDetail=[0],
                     Use_VertexColor_Offset=[0], Film_Blend=[0], Emissive_Color=[0,0,0,1],
                     Ripple_Emit_Pos=[1,1,0,0], Ripple_Color=[0,1,0,0])
    for slot in mat.textures:
        if slot[0] == 'EmissiveMap':
            slot[1] = 'Art/WildsDanceStudio/Scenes/Shared/black_em.tex'
        elif slot[0] == 'NormalRoughnessOcclusionMap':
            slot[1] = 'Art/WildsDanceStudio/WhiteStudio/nrro180.tex'
        elif slot[0] == 'AlphaTranslucentOcclusionSSSMap':
            slot[1] = 'Art/WildsDanceStudio/WhiteStudio/atos.tex'
    preset.write(out/'stage.mdf2.45')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('resources', 'out', 'tools', 'hlsl'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    args.hlsl.write_text(fragment(args.resources), encoding='utf8')
    build(args.out, args.tools)
