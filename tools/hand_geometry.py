"""Describe the PMX finger axes in the existing exported finger coordinates."""
from tools.arm_axis_alignment import cross
from tools.pelvis_calibration import inverse, reflect, scale
from tools.source_constrained_pose import unit
from tools.source_pose import length, minus, quat_rotate

FINGERS = ('Thumb','IndexF','MiddleF','RingF','PinkyF')


def finger_geometry(rest, mapping, corrections, arms):
    if not arms:
        return None
    result = {}
    for side in ('L','R'):
        prefix = side+'_'
        old_basis = inverse(corrections[prefix+'Hand'])
        normal = quat_rotate(arms[side]['palm'], (0,1,0))
        for name in FINGERS:
            keys = [prefix+name+str(i) for i in (1,2,3)]
            if any(key not in mapping for key in keys):
                continue
            source = [rest.by_name[mapping[key]] for key in keys]
            bones = [rest.bone_world(b['name'])[0] for b in source]
            segments = [minus(b,a) for a,b in zip(bones,bones[1:])]
            tail = source[-1].get('tail_offset')
            tail_id = source[-1].get('tail_bone',-1)
            if not tail and tail_id>=0:
                tail = minus(rest.world(tail_id)[0],bones[-1])
            tail = tail or segments[-1]
            if min(map(length,(*segments,tail)))<1e-7:
                continue
            for i,key in enumerate(keys):
                forward = quat_rotate(old_basis,unit(reflect((*segments,tail)[i])))
                if length(cross(forward,normal))<1e-6:
                    break
                desc = {'axis':[round(v,8) for v in forward],
                        'normal':[round(v,8) for v in normal]}
                if i==2:
                    desc['tipRatio'] = length(tail)/length(segments[-1])
                result[key] = desc
    return {'version':1,'joints':result}
