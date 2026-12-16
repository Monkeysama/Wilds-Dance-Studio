"""Extract local facial joint deltas from isolated Wilds facial parameter samples."""
import json
import math
import sys
from pathlib import Path


def delta(a,b):
    # Relative rotation in the source joint's neutral frame, in radians.
    w,x,y,z=a[3:]
    s,i,j,k=b[3:]
    real=w*s+x*i+y*j+z*k
    v=(w*i-x*s-y*k+z*j,w*j-y*s-z*i+x*k,w*k-z*s-x*j+y*i)
    n=math.hypot(*v)
    factor=2*math.atan2(n,abs(real))/n if n else 0
    if real<0:
        factor=-factor
    return [round(t,7) for t in [*(b[d]-a[d] for d in range(3)),*(t*factor for t in v)]]


def measure(rows):
    assert rows[0]['id']==rows[-1]['id']==0
    profile={}
    for row in rows[1:-1]:
        channel=str(row['id'])
        assert abs(row['values'][channel]['raw']-.01)<1e-6
        bones={}
        for name,neutral in rows[0]['coords'].items():
            if '_LOD' not in name:
                continue
            change=delta(neutral,row['coords'][name])
            if math.hypot(*change[:3])<.00002 and math.hypot(*change[3:])<.00087:
                continue
            rest=delta(neutral,rows[-1]['coords'][name])
            assert math.hypot(*rest[:3])<.00002 and math.hypot(*rest[3:])<.00087, name
            bones[name]=change
        assert bones
        profile[channel]=bones
    # OtomoFace's open eyelids differ from the mesh bind pose.
    if 'base' in rows[0]:
        rest={}
        for name in sorted({key for joints in profile.values() for key in joints}):
            change=delta(rows[0]['base'][name],rows[0]['coords'][name])
            if math.hypot(*change[:3])>=.00002 or math.hypot(*change[3:])>=.00087:
                rest[name]=change
        profile['rest']=rest
    return profile


if __name__=='__main__':
    data=measure(json.loads(Path(sys.argv[1]).read_bytes()))
    Path(sys.argv[2]).write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='utf8')
