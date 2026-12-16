"""Measure distal finger surfaces in the local space of an installed hunter mesh."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys


def measure(mesh):
    import numpy as np
    matrices = {b.boneName:np.array(b.worldMatrix.matrix) for b in mesh.skeleton.boneList}
    weights = mesh.skeleton.weightedBones
    bodies = [sub for group in mesh.mainMeshLODList[0].visconGroupList for sub in group.subMeshList
              if mesh.materialNameList[sub.materialIndex]=='Body' and len(sub.weightList)]
    tips = {}
    for side in 'LR':
        for finger in ('IndexF', 'Thumb', 'MiddleF', 'RingF', 'PinkyF'):
            name = side+'_'+finger+'3'
            index = weights.index(name)
            points = []
            for body in bodies:
                selected = (np.array(body.weightIndicesList)==index) & (np.array(body.weightList)>.5)
                points.extend(np.asarray(body.vertexPosList)[selected.any(axis=1)])
            if not points:
                raise ValueError('No distal skin vertices for '+name)
            joint = matrices[name]
            inverse = np.linalg.inv(joint[:3,:3])
            local = (np.asarray(points)-joint[3,:3]) @ inverse
            direction = (joint[3,:3]-matrices[name[:-1]+'2'][3,:3]) @ inverse
            distance = local @ (direction/np.linalg.norm(direction))
            # Average the last millimetre of skin, excluding separate accessory materials.
            cap = local[distance>=distance.max()-.001]
            tips[name] = [round(float(x),6) for x in cap.mean(axis=0)]
    return tips


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('editor', type=Path, help='RE Mesh Editor add-on directory containing modules/')
    parser.add_argument('mesh', type=Path, help='Hunter body .mesh file')
    parser.add_argument('skeleton', help='BoneSystem FbxPath without extension')
    args = parser.parse_args()
    sys.path.insert(0,str(args.editor))
    from modules.mesh.file_re_mesh import readREMesh
    from modules.mesh.re_mesh_parse import ParsedREMesh
    model = ParsedREMesh()
    with contextlib.redirect_stdout(io.StringIO()):
        model.ParseREMesh(readREMesh(str(args.mesh)), {'importAllLOD':False, 'importShadowMesh':False,
                          'importOcclusionMesh':False, 'importBlendShapes':False})
    print(json.dumps({args.skeleton:measure(model)}, indent=2, allow_nan=False))
