"""Measure left and right heel and forefoot offsets from one Wilds costume mesh."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys


def measure(mesh,material):
    import numpy as np
    subs=[np.asarray(sub.vertexPosList) for group in mesh.mainMeshLODList[0].visconGroupList
          for sub in group.subMeshList if mesh.materialNameList[sub.materialIndex]==material]
    if not subs:
        raise ValueError('Missing shoe material '+material)
    points=np.vstack(subs)
    result={}
    for side,sign in [('L',1),('R',-1)]:
        foot=next(b for b in mesh.skeleton.boneList if b.boneName==side+'_Foot')
        matrix=np.asarray(foot.worldMatrix.matrix)
        vertices=points[(points[:,0]*sign>0)&(points[:,1]<.12)]
        result[side]=[]
        for region in (vertices[vertices[:,2]<0],vertices[vertices[:,2]>=0]):
            if not len(region):
                raise ValueError('Expected a standing mesh spanning both sides of Z=0')
            bottom=region[region[:,1]<=region[:,1].min()+.003]
            local=(np.median(bottom,axis=0)-matrix[3,:3]) @ np.linalg.inv(matrix[:3,:3])
            result[side].append(dict(zip('xyz',[round(float(v),6) for v in local])))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('editor',type=Path,help='RE Mesh Editor folder containing modules/')
    parser.add_argument('mesh',type=Path)
    parser.add_argument('skeleton',help='BoneSystem FbxPath without the extension')
    parser.add_argument('material',help='Active shoe material name')
    args=parser.parse_args()
    sys.path.insert(0,str(args.editor))
    from modules.mesh.file_re_mesh import readREMesh
    from modules.mesh.re_mesh_parse import ParsedREMesh
    mesh=ParsedREMesh()
    with contextlib.redirect_stdout(io.StringIO()):
        mesh.ParseREMesh(readREMesh(str(args.mesh)),{'importAllLOD':False,'importShadowMesh':False,
            'importOcclusionMesh':False,'importBlendShapes':False})
    data={'part':args.mesh.name.split('.mesh.')[0],'material':args.material,**measure(mesh,args.material)}
    print(json.dumps({args.skeleton:data},indent=2,allow_nan=False))
