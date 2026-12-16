"""Read the authored facial and camera records from a VMD 0002 file."""
from math import cos, isfinite, sin
from pathlib import Path
import struct

from tools.pelvis_calibration import reflect, reflect_quat, scale
from tools.source_pose import plus, quat_mul, quat_rotate


def read_media(path):
    data=Path(path).read_bytes()
    if len(data)<54 or not data.startswith(b'Vocaloid Motion Data 0002'):
        raise ValueError('Expected VMD 0002')
    n=struct.unpack_from('<I',data,50)[0]
    offset=54+n*111
    sections=[]
    for size in (23,61):
        if offset==len(data):
            sections.append([])
            continue
        if offset+4>len(data):
            raise ValueError('Truncated VMD media count')
        count=struct.unpack_from('<I',data,offset)[0]
        offset+=4
        end=offset+count*size
        if end>len(data):
            raise ValueError('Truncated VMD media section')
        sections.append([data[i:i+size] for i in range(offset,end,size)])
        offset=end
    return sections


def morph_tracks(records):
    tracks={}
    for record in records:
        name,key,value=struct.unpack('<15sIf',record)
        name=name.split(b'\0',1)[0].decode('cp932',errors='replace')
        if not name or not isfinite(value):
            raise ValueError('Invalid VMD morph key')
        tracks.setdefault(name,{})[key]=value
    return {name:[[key/30,value] for key,value in sorted(keys.items())]
            for name,keys in sorted(tracks.items()) if any(value!=0 for value in keys.values())}


def camera_frames(records,metres_per_unit,origin=(0,0,0)):
    keys={}
    for record in records:
        frame,distance,x,y,z,rx,ry,rz,curve,fov,ortho=struct.unpack('<I7f24sIB',record)
        if ortho:
            raise ValueError('VMD orthographic camera frames are unsupported')
        if not 0<fov<180 or not all(map(isfinite,(distance,x,y,z,rx,ry,rz))):
            raise ValueError('Invalid VMD camera frame')
        keys[frame]=((x,y,z,rx,ry,rz,distance,fov),curve)

    def bake(frame,values,cut=False):
        x,y,z,rx,ry,rz,distance,fov=values
        # Apply the orbit to the eye offset before translating it to its authored target.
        a,b,c=(-rx/2,-ry/2,-rz/2)
        orbit=quat_mul(quat_mul((cos(b),0,sin(b),0),(cos(a),sin(a),0,0)),(cos(c),0,0,sin(c)))
        eye=plus((x,y,z),quat_rotate(orbit,(0,0,distance)))
        w,qx,qy,qz=quat_mul(reflect_quat(orbit),(0,0,1,0) if distance<=0 else (1,0,0,0))
        x,y,z=scale(reflect(eye),metres_per_unit)
        # Store the same X-preflipped horizontal origin as the animation companion.
        # The runtime camera reader applies the original pack's X reflection once.
        return dict(time=frame/30,pos=(-x-origin[0],y,z-origin[2]),rot=(qx,-qy,-qz,w),fov=fov,cut=cut)

    def weight(curve,channel,f):
        x1,x2,y1,y2=(v/127 for v in curve[4*channel:4*channel+4])
        lo,hi=0.0,1.0
        def cubic(a,b,t):
            return 3*(1-t)**2*t*a+3*(1-t)*t*t*b+t**3
        for _ in range(18):
            mid=(lo+hi)/2
            if cubic(x1,x2,mid)<f:
                lo=mid
            else:
                hi=mid
        return cubic(y1,y2,(lo+hi)/2)

    ordered=sorted(keys)
    if not ordered:
        return []
    out=[bake(ordered[0],keys[ordered[0]][0])]
    for start,stop in zip(ordered,ordered[1:]):
        a=keys[start][0]
        b,curve=keys[stop]
        if stop-start>1:
            for half in range(start*2+1,stop*2):
                factors=[weight(curve,c,(half/2-start)/(stop-start)) for c in range(6)]
                values=tuple(x+(y-x)*factors[c] for x,y,c in zip(a,b,(0,1,2,3,3,3,4,5)))
                out.append(bake(half/2,values))
        out.append(bake(stop,b,stop-start==1))
    return out
