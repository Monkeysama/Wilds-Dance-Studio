"""Independent two-segment torso for testing VMD retargeting, in MMD units.

Symmetric A-pose with a roughly 9-unit leg, 2.9-unit shoulder span and
30-degree arms. These are experimental proportions, not an official standard.
"""
from math import cos, sin, radians, dist, pi


def comparison_skeleton():
    bones, ids = [], {}

    def add(name, parent, p, *, inherit=None, axis=None, ik=None, tail=None):
        ids[name] = len(bones)
        b = dict(id=ids[name], name=name, parent=ids[parent] if parent else -1,
                 position=p, flags=2)
        if inherit:
            b.update(flags=b['flags'] | 0x100, inherit=(ids[inherit[0]], inherit[1]))
        if axis:
            b.update(flags=b['flags'] | 0x400, fixed_axis=axis)
        if ik:
            b.update(flags=b['flags'] | 0x20, ik=ik)
        if tail:
            b['tail_offset'] = tail
        bones.append(b)

    add('全ての親', None, (0,0,0))
    add('センター', '全ての親', (0,10,0))
    add('グルーブ', 'センター', (0,10.2,0))
    add('腰', 'グルーブ', (0,10.45,0))
    add('下半身', '腰', (0,10.8,0))
    add('上半身', '腰', (0,10.8,0))
    add('上半身2', '上半身', (0,12.25,0))
    add('首', '上半身2', (0,14.5,0))
    add('頭', '首', (0,15.35,-.1))
    add('両目', '頭', (0,17,-.7))

    for side, sign in (('左',1), ('右',-1)):
        def joint(name, parent, p, **options):
            add(side+name, parent, (p[0]*sign,p[1],p[2]), **options)

        joint('目', '頭', (.32,16,-.7), inherit=('両目',1))
        thigh, knee, ankle, toe = (.85,10,0), (.85,5.5,-.24), (.85,1,0), (.85,.12,-1.6)
        joint('腰キャンセル', '下半身', thigh, inherit=('腰',-1))
        joint('足', side+'腰キャンセル', thigh)
        joint('ひざ', side+'足', knee)
        joint('足首', side+'ひざ', ankle)
        joint('つま先', side+'足首', toe)
        joint('足IK親', '全ての親', (.85,0,0))
        joint('足ＩＫ', side+'足IK親', ankle, ik=dict(effector=ids[side+'足首'],
              iterations=40, angle_limit=2, links=[
                  dict(bone=ids[side+'ひざ'], min=(-pi,0,0), max=(-pi/360,0,0)),
                  dict(bone=ids[side+'足'])]))
        joint('つま先ＩＫ', side+'足ＩＫ', toe, ik=dict(effector=ids[side+'つま先'],
              iterations=3, angle_limit=2, links=[dict(bone=ids[side+'足首'])]))
        for name, parent, point in [('足','腰キャンセル',thigh), ('ひざ','足D',knee), ('足首','ひざD',ankle)]:
            joint(name+'D', side+parent, point, inherit=(side+name,1))
        joint('足先EX', side+'足首D', (.85,.27,-.85))

        # Distances measured along the arm, with a separate forward offset for each digit.
        def arm(d, z=0):
            return (1.45 + d*cos(radians(30)), 14.15 - d*sin(radians(30)), z)

        joint('肩P', '上半身2', (.25,14.35,0))
        joint('肩', side+'肩P', (.25,14.35,0))
        joint('肩C', side+'肩', arm(0), inherit=(side+'肩P',-1))
        joint('腕', side+'肩C', arm(0))
        for name, parent, child, a, b in [('腕捩','腕','ひじ',0,2.8), ('手捩','ひじ','手首',2.8,5.4)]:
            start,end = arm(a),arm(b)
            axis = tuple((y-x)/dist(start,end) for x,y in zip(start,end))
            joint(name, side+parent, arm((a+b)/2), axis=(sign*axis[0],axis[1],axis[2]))
            joint(child, side+name, end)
        for finger, z, lengths in [('親指',-.22,(.39,.31,.28)), ('人指',-.30,(.42,.27,.21)),
                                   ('中指',-.10,(.46,.30,.23)), ('薬指',.11,(.42,.28,.21)),
                                   ('小指',.30,(.34,.22,.18))]:
            thumb = finger=='親指'
            angle = radians(-45 if thumb else z*15)
            d = 5.4 + (.25 if thumb else .96-abs(z)*.32)
            parent = side+'手首'
            for digit, length in zip('０１２' if thumb else '１２３', lengths):
                next_d, next_z = d+length*cos(angle), z+length*sin(angle)
                p, end = arm(d,z),arm(next_d,next_z)
                joint(finger+digit, parent, p, tail=(sign*(end[0]-p[0]),end[1]-p[1],end[2]-p[2]))
                parent = side+finger+digit
                d,z = next_d,next_z

    return dict(model_name='Symmetric A-pose control', bones=bones)
