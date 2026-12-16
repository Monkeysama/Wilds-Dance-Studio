"""Build two original concert sets with python -m tools.build_rooftop_garden.
Skies use tools/stage_skies/*.png, packed at 2048x1024, black opacity .335 for Seoul and .43 for Garden.
Pack offices_em with .22 black at 1024 square.
Add --maps to generate sources in output/Rooftop and output/Garden for EasyTexture MHWS, BC7.
Use automatic mips on the two paving maps and offices_em, none on the remaining textures.
Use ALBD with black opacity .30 for *_em and colors. For paving_albd use
unmodified RGB with alpha .10, paving_nrro is rough, .5, 1, .5.
Export floor_em at 2048 square, paving maps at 1024 square and the remaining maps at source size.
"""
from math import cos, sin, pi, atan2, sqrt
import sys
import shutil
import importlib

import numpy as np

from tools import build_stages as stage
from tools.build_stages import (Mesh, ART, ROOT, SKILL, TAU, RNG, mist, sat,
                                mix, glow, grain, save, material, shift)


def foundation(out):
    night=out.name=='Rooftop'
    floor=Mesh()
    d=8 if night else 6.72
    plane=[(-d,-d),(-d,d),(d,d),(d,-d)]
    floor.face([(x,0,z) for x,z in plane],uv=[(.5+x/16,.5+z/16) for x,z in plane])
    floor.write(out,'stage','Ground')
    # Preserve the native 3:1 field of view in front. The reverse angle
    # samples the adjoining part of the landscape, away from the sun.
    sky=Mesh()
    for i in range(192):
        def pt(j,v):
            a=(j/192-.5)*TAU
            return 26*sin(a),26*v,-26*cos(a)
        def uv(j,v):
            x=(j-96)/96
            if night:
                # Match the city photo's field of view in front, turn it back
                # at the side streets so neither edge has a wrapping seam.
                u=.5+.499*(x/.40625 if abs(x)<=.40625 else
                           (1-abs(x))/.59375*(1 if x>0 else -1))
                return u,v
            # Allocate more texels to the hero view. Keep the rear seam behind the tree.
            u=.5+.499*x+.107*sin(pi*x)+(0 if night else .006*(1-x*x))
            return u,v
        bottom,top=(-.052,.57) if night else (-.094,.656)
        for y,z,v,w in [(-.74,bottom,.997,.998),(bottom,top,.998,.002)]:
            sky.face([pt(i,y),pt(i+1,y),pt(i+1,z),pt(i,z)],
                     uv=[uv(i,v),uv(i+1,v),uv(i+1,w),uv(i,w)])
        sky.face([(0,-20,0),pt(i+1,-.74),pt(i,-.74)],uv=[(.5,.998)]*3)
        sky.face([(0,28,0),pt(i,top),pt(i+1,top)],uv=[(.5,.002),uv(i,.002),uv(i+1,.002)])
    sky.write(out,'sky','Vista')
    material(out,'Ground','stage','floor_em')
    material(out,'Vista','sky','sky_em')
    material(out,'Pigment','art','colors')


def polished_floor(out,rgb,tint,rough,joints):
    # The six floors share a 16 m UV square. Keep the centre specular, but
    # scatter reflections across the grout and below the perimeter lights.
    n=rgb.shape[0]
    x=(np.arange(n,dtype='f')+.5)*16/n-8
    fade=sat((np.hypot(x,x[:,None])-3.25)/4)
    fade=fade*fade*(3-2*fade)
    # The baked lighting belongs to floor_em. A dark patch in that map
    # should not also turn off the reflection of the dancer above it.
    base=np.asarray(tint,dtype='f')+.13*rgb
    base*=(1-.26*fade-.42*joints)[...,None]
    save(base,out/'paving_albd.png')
    save(np.maximum(6,rough)+46*fade+91*joints,out/'rough.png')


def paving(out,night):
    n=2048
    x=(np.arange(n,dtype='f')+.5)*16/n-8
    z=x[:,None]
    stone=mist(n,n,15,12,251)
    vein=mist(n,n,49,31,92,4)
    if night:
        # Satin dark planks with faint blue reflections under the tower.
        row=np.floor((x+8)*4).astype(int)
        joints=(z+RNG(54).uniform(0,3.8,64).astype('f')[row])%3.8
        edge=np.minimum(abs(((x+8)*4+.5)%1-.5),np.minimum(joints,3.8-joints)*4)
        fibre=mist(n,n,7,146,271,4)
        shade=.94+.071*fibre+.03*vein+.053*stone-.29*glow(edge,.026)
        shade+=RNG(94).uniform(-.11,.11,64).astype('f')[row]
        rgb=mix((18,14,24),(36,30,40),glow(x,5)*glow(z,6))
        for i in range(-3,4):
            dx=x-i*2.35+.04*vein+.017*fibre
            rgb+=((glow(dx,.28)+.38*glow(dx,.077))*glow(abs(z)-7.3,1.63))[...,None]*[73,60,42]
        rgb+=glow(x+3.1+.075*vein,.46)[...,None]*glow(z+4,3)[...,None]*[10,51,76]
    else:
        # Marble octagons with dark stone cabochons. Perspective shadows
        # follow the low sun through the garden's tall window bays.
        u,v=x/.62,z/.62
        a,b=abs((u+.5)%1-.5),abs((v+.5)%1-.5)
        edge=np.minimum(np.minimum(a,b),abs(a+b-.243))
        shade=.95+.1*stone+.08*vein-.48*glow(edge,.016)+.12*glow(edge-.032,.012)
        shade*=1-.72*sat((.24-a-b)*120)
        az=x+.47*z
        penumbra=.022+.007*(z+7)
        window=abs(((az+.38)/1.55+.5)%1-.5)
        twigs=mist(n,n,10,19,814,5)
        branches=sat((mist(n,n,4,6,111)+.29*twigs+.19*vein-.11)*2.1)
        light=(1-.82*glow(window,penumbra))*(1-.82*branches)*glow(az-.12,5.2)
        light*=1-.75*glow(az+2.21,.28)
        rgb=mix((54,46,41),(171,141,105),light)
        rgb+=glow(az-1.45,.93)[...,None]*glow(z+3.3,4)[...,None]*[26,23,18]
    rgb*=shade[...,None]
    save(grain(rgb),out/'floor_em.png')
    if night:
        polished_floor(out,rgb,(133,143,165),20+4*fibre+3*vein,glow(edge,.026))
    else:
        polished_floor(out,rgb,(146,137,126),15+4*stone+3*vein,glow(edge,.018))


def orb(m,p,r,c,g=1,n=6):
    for k in range(3):
        a,b=pi*(k/3-.5),pi*((k+1)/3-.5)
        m.cone(shift(p,(0,r,0),sin(a)),shift(p,(0,r,0),sin(b)),
               r*cos(a),r*cos(b),c,g,n)


def shine(m,x,y,z,r):
    m.place(x*.986,y,z*.986,atan2(x,-z))
    m.face([(-r,-r,0),(r,-r,0),(r,r,0),(-r,r,0)],uv=[(0,1),(1,1),(1,0),(0,0)])


def star(m,x,y,z,r,c):
    for k in range(4):
        a=k*pi/2
        m.face([(x,y,z),(x+r*cos(a),y+1.6*r*sin(a),z),
                (x+.27*r*cos(a+.785),y+.38*r*sin(a+.785),z),
                (x-r*sin(a),y+1.6*r*cos(a),z)],c,1.2)


def foliage(m,rng,x,y,z,w,h,count,autumn=False):
    for _ in range(count):
        a=rng.uniform(0,TAU)
        t=rng.uniform(-1,1)
        d=w*sqrt(1-t*t)*rng.uniform(.62,1)
        p=(x+d*cos(a),y+h*t,z+d*sin(a))
        b=rng.uniform(.053,.14)*min(w*1.7,1.38)
        col=int(rng.choice([18,19,19,20,20,21] if autumn else [16,17,18,19]))
        s=b*sin(a)
        c=b*cos(a)
        tilt=rng.uniform(-.92,.69)
        gain=.68+.21*t+.11*cos(a)
        m.face([shift(p,(-s*.37,0,c*.37)),shift(p,(c,b*tilt,s)),shift(p,(s*.37,0,-c*.37)),
                shift(p,(-c,-b*tilt,-s))],col,[gain*.66,gain*1.13,gain,gain*.58])


def city_blocks(out,trim,lights):
    """Glazed fronts and returns share a continuous floor pitch around each corner."""
    glass=Mesh()
    rng=RNG(709)
    for j in range(37):
        a=TAU*(j+rng.uniform(-.22,.22))/37
        if -.79<a-TAU<-.159 or j in (1,6,11,17,24,30):continue
        distance=rng.uniform(14.8,22.4)
        turn=round(a/(pi/2))*pi/2+rng.uniform(-.32,.32)
        for m in (glass,lights,trim):
            m.place(distance*sin(a),0,-distance*cos(a),turn)
        # Keep a valley through the dance centre, with a taller cluster on the right.
        h=rng.uniform(-.24,1.22)+(.69 if j in (2,3,4,15,16,26) else 0)
        w=rng.uniform(.33,.83)
        d=rng.uniform(.34,.61)
        pitch=rng.uniform(.102,.163)
        def storeys(width,depth,y,top):
            corners=[(-width,depth),(width,depth),(width,-depth),(-width,-depth)]
            v=rng.random()
            for i,(x,z) in enumerate(corners):
                u,b=corners[i-1]
                start=rng.random()
                end=start+(.91 if j%2 else -.91)*abs(x-u+z-b)/(20*pitch)
                glass.face([(u,y,b),(x,y,z),(x,top,z),(u,top,b)],
                           uv=[(start,v+(top-y)/(20*pitch)),(end,v+(top-y)/(20*pitch)),(end,v),(start,v)])
                trim.box(x,(y+top)/2,z,.029,top-y,.029,24,.66)
            trim.box(0,top,0,2*width+.035,.037,2*depth+.035,25,.54)
        storeys(w,d,-3.6,h)
        if j%3:
            w*=.81
            d*=.76
            top=h+pitch*(2+j%4)
            storeys(w,d,h+.018,top)
            h=top
        for k in range(1+j%3):
            x=w*(.48-k*.48)
            trim.box(x,h+.049,0,w*.36,.082,d*.77,24,.73)
            trim.box(x,h+.093,0,w*.398,.019,d*.84,26,.46)
        if j%4==0:
            trim.box(-w*.68,h+.18,-.09,.016,.35,.016,25)
            lights.box(-w*.68,h+.361,-.09,.024,.027,.024,10)
        if j%5==2:
            trim.box(0,h-.047,d+.012,2*w,.014,.013,27,.74)
    glass.write(out,'offices')
    material(out,'Pigment','offices','offices_em')


def rooftop(out,halo):
    rng=RNG(904)
    m,bulbs,bushes=Mesh(),Mesh(),Mesh()
    # Leave the skyline clear between the two side strands.
    for j in range(4):
        a=j*pi/2
        m.place(turn=a)
        bushes.place(turn=a)
        bulbs.place(turn=a)
        for y,h,w,col in [(.19,.38,.27,25),(.39,.043,.29,16),(.422,.022,.3,26)]:
            m.box(0,y,-7.83,15.82,h,w,col,.68)
        for i in range(-3,4):
            x=i*2.35
            m.box(x,.205,-7.68,.19,.085,.043,3)
            bulbs.box(x,.201,-7.65,.124,.043,.024,7)
            shine(halo,*m.point((x,.2,-7.6)),.51)
        for x in (-7.83,-4.96,4.96):
            m.cone((x,0,-7.83),(x,2.68,-7.83),.044,.025,2)
            m.cone((x,0,-7.83),(x,.49,-7.83),.09,.061,2)
        spans=[(-7.83,-4.96),(4.96,7.83)]
        if j: spans.append((-4.96,4.96))
        for l,r in spans:
            count=round((r-l)/.51)
            for i in range(count+1):
                t=i/count
                x=l+(r-l)*t
                y=2.64-(r-l)*.089*4*t*(1-t)
                p=(x,y,-7.83)
                if i:
                    m.beam(last,p,.009,.009,16)
                    m.cone(p,(x,y-.081,-7.83),.011,.024,3,1,5)
                    orb(bulbs,(x,y-.113,-7.83),.043,7,1.2)
                    shine(halo,*m.point((x,y-.113,-7.83)),.42)
                last=p
        for x in (-6.34,-3.74,-1.28,1.28,3.74,6.34):
            m.cone((x,0,-7.47),(x,.31,-7.47),.153,.201,25,.7,10)
            m.cone((x,.31,-7.47),(x,1.71,-7.47),.213,.012,17,.72)
            for k in range(5):
                foliage(bushes,rng,x,.48+k*.24,-7.47,.26-.041*k,.26,91)
        if j==0:continue
        for x in (-4.82,4.82):
            # Bistro table, paired teak seats and a hurricane lamp.
            m.cone((x,0,-5.81),(x,.69,-5.81),.065,.036,24)
            m.cone((x,.68,-5.81),(x,.723,-5.81),.39,.39,3,1,16)
            m.cone((x,.73,-5.81),(x,.93,-5.81),.076,.063,6,1,9)
            shine(halo,*m.point((x,.84,-5.81)),.53)
            for side in (-1,1):
                c=x+.59*side
                for z in (-5.91,-5.55):
                    for u in (-.16,.16):
                        m.beam((c+u,0,z),(c+u,.85 if u*side>0 else .4,z),.029,.029,24)
                for i in range(5):
                    m.box(c,.408,-5.91+.09*i,.41,.032,.08,3)
                    m.box(c+.165*side,.58+.062*i,-5.73,.034,.048,.42,4,.69)
    m.write(out,'terrace')
    bushes.write(out,'hedges')
    bulbs.write(out,'festoon')
    # Summit complex on a dark ridge. Tapered blue column with a lattice mast.
    m,lights,aura=Mesh(),Mesh(),Mesh()
    x,z=-9.4,-19.5
    m.place(x,0,z,-.445)
    lights.place(x,0,z,-.445)
    # Vary the slope and tree cover along the observation deck approach.
    def hillside(theta,k):
        r=.96+k*(.44+.074*sin(3*theta)+.052*sin(7*theta))
        return (r*cos(theta),1.83-.105*k-.009*k*k+.157*sin(3*theta+.41*k)+.064*sin(11*theta+k*.68)
                +.039*cos(39*theta-1.1*k),r*sin(theta)*.49)
    for j in range(132):
        a,b=j*TAU/132,(j+1)*TAU/132
        for k in range(16):
            pts=[hillside(a,k),hillside(b,k),hillside(b,k+1),hillside(a,k+1)]
            shade=[.64+.088*sin(4.3*u+v)+.054*cos(5.61*w+u) for u,v,w in pts]
            m.face(pts,16,shade)
    for _ in range(760):
        u,v,w=hillside(rng.uniform(0,pi),rng.uniform(.4,11.4))
        r=rng.uniform(.063,.177)
        gain=rng.uniform(.51,.76)
        m.cone((u,v-.072,w),(u,v+.49*r,w),r,r*.72,16,gain,5)
        m.cone((u,v+.49*r,w),(u,v+.82*r,w),r*.72,0,16,gain*1.12,5)
    for j in range(44):
        a=.38+j*.057
        u,v,w=hillside(a,5.4+1.33*sin(a*3))
        lights.box(u,v+.208,w+.139,.032,.028,.025,6 if j%3 else 28,rng.uniform(.52,.89))
    for j in range(12):
        u,v=rng.uniform(-1.01,1.01),rng.uniform(-.33,.58)
        h=1.85+rng.uniform(0,.29)
        m.box(u,h-.245,v,.31,.49,.24,24,.81)
        m.box(u,h,v,.343,.036,.274,25)
        for i in range(4):
            for k in range(5):
                if rng.random()<.61:
                    lights.box(u-.12+k*.056,h-.049-.061*i,v+.123,.033,.026,.01,7 if j%2 else 28,rng.uniform(.51,.97))
    for y,end,r,s,c in [(1.87,3.88,.157,.091,29),(3.88,3.97,.1,.296,27),(3.97,4,.296,.296,30),
                         (4,4.18,.28,.27,25),(4.18,4.21,.296,.296,28),(4.21,4.34,.25,.083,26),
                         (4.34,4.68,.088,.056,27),(4.68,6.1,.021,.01,26)]:
        m.cone((0,y,0),(0,end,0),r,s,c,1,20)
    for i in range(20):
        a=i*TAU/20
        lights.box(.28*cos(a),4.09,.28*sin(a),.029,.12,.029,28,.87)
        lights.box(.13*cos(a),2.95,.13*sin(a),.018,1.71,.019,29,.87)
    for y in (2.34,2.85,3.42,3.91):
        shine(aura,*m.point((0,y,.32)),1.38)
    for y in (4.68,5.42,6.14):
        orb(lights,(0,y,0),.038,10,1.15)
    for u in (-.81,-.31,.28,.84):
        shine(halo,*m.point((u,1.98,.92)),.45)
    for _ in range(280):
        a=rng.uniform(0,TAU)
        h=rng.uniform(2.98,12.8)
        size=rng.uniform(.008,.033)
        p=(21*sin(a),h,-21*cos(a))
        lights.place(*p,a)
        star(lights,0,0,0,size,27)
        shine(aura,*p,size*9)
    aura.write(out,'aura','Warmth')
    material(out,'Warmth','aura','blue_em')
    city_blocks(out,m,lights)
    m.write(out,'skyline')
    lights.write(out,'windows')
    m=Mesh()
    for x,y,c in [(0,0,7),(-.13,.01,10),(.12,.01,30)]:
        star(m,x,y,0,.05,c)
    m.write(out,'flight')
    m=Mesh()
    for k in range(10):
        m.place(turn=TAU*k/10)
        star(m,0,.3+.6*(k%3)/3,.52+.26*sin(k*4),.083,30 if k%2 else 7)
    m.write(out,'spark')
    m=Mesh()
    for _ in range(74):
        a=rng.uniform(0,TAU)
        r=rng.uniform(4.8,12)
        m.place(r*sin(a),rng.uniform(-1,5),-r*cos(a),a)
        star(m,0,0,0,rng.uniform(.009,.036),int(rng.choice([26,27,29])))
    m.write(out,'glimmers')


def garden(out,halo):
    rng=RNG(303)
    m,dew,vines=Mesh(),Mesh(),Mesh()
    # Eight bays, fanlights, slender glazing bars and radial roof ribs.
    for j in range(8):
        a=j*pi/4
        z=-6.45
        w=-z*(sqrt(2)-1)
        m.place(turn=a)
        dew.place(turn=a)
        vines.place(turn=a)
        for y,h,d,c in [(.083,.17,.24,2),(.186,.026,.23,3),(.81,.031,.047,16),
                        (2.87,.047,.06,17),(4.21,.14,.17,17),(4.31,.035,.196,3)]:
            m.box(0,y,z,2*w+.04,h,d,c)
        m.cone((-w,0,z),(-w,4.36,z),.085,.067,17,1,10)
        for y in (.22,.52,2.81,3,4.13,4.33):
            m.cone((-w,y,z),(-w,y+.05,z),.098,.104,3,.77,10)
        for b in [-1,1]:
            x=b*w*.5
            m.box(x,1.5,z,.031,2.83,.04,17)
            for k in range(19):
                p=(x+w*.49*cos(k*pi/18),2.9+w*.49*sin(k*pi/18),z)
                if k:m.beam(prev,p,.052,.047,17)
                prev=p
        m.box(0,2.12,z,.057,4.23,.064,17)
        for x in (-w,0):
            m.beam((x,4.31,z),(.14*x,6.81,.14*z),.091,.089,17)
        for k in range(12):
            foliage(vines,rng,-w+.19+k*.44,4.15,z+.06,.38,.28,72,True)
        # A loose curtain of miniature lamps on fine vertical wires.
        for k in range(32 if j%2==0 else 5):
            x=(k-15.5)*.146 if j%2==0 else -w+.21*k
            length=rng.uniform(1.51,3.63)
            depth=z+rng.uniform(.18,1.04)
            m.beam((x,4.31,depth),(x,4.31-length,depth),.004,.004,3,.73)
            for i in range(int(length*6.5)):
                y=4.21-i*.154
                r=rng.uniform(.007,.022)
                dew.face([(x-r,y,depth),(x,y+r*1.26,depth),(x+r,y,depth),(x,y-r*1.26,depth)],7)
                if i%4==0: shine(halo,*m.point((x,y,depth)),.164)
                if rng.random()<.044:star(dew,x,y,depth+.003,.043,22)
        # Slatted benches on alternating bays.
        if j%2:
            for x in (-1.02,1.02):
                for d in (.39,.83):
                    m.beam((x,0,z+d),(x,.93 if d<.5 else .48,z+d),.045,.045,16)
                m.box(x,.42,z+.61,.064,.06,.57,16)
            for k in range(5):
                m.box(0,.47,z+.39+k*.1,2.49,.04,.088,2,.68)
                m.box(0,.61+k*.081,z+.39,2.49,.046,.035,2,.73)
    m.place()
    m.cone((0,6.78,0),(0,7.03,0),1.08,.69,17,1,16)
    m.write(out,'arcade')
    dew.write(out,'dew')
    vines.write(out,'vines')
    m=Mesh()
    trees=[(-4.95,-10.13),(9.9,-9.6),(-11.2,-2.2),(11.3,1.1),(-6.1,11.4),(.2,11.1)]
    for j,(x,z) in enumerate(trees):
        leaves=Mesh()
        m.cone((x,-.5,z),(x+.22,3,z),.34,.21,2,.59,13)
        for k in range(26):
            a=k*TAU/26
            m.cone((x+.326*sin(a),-.48,z+.326*cos(a)),
                   (x+.22+.2*sin(a+.21),3,z+.2*cos(a+.21)),.039,.024,3,rng.uniform(.34,.61),5)
        for k in range(10):
            a=k*2.4
            d=rng.uniform(1.27,3.1)
            tip=(x+cos(a)*d,rng.uniform(3.27,5.97),z+sin(a)*d)
            mid=(x+.22+cos(a)*d*.59,tip[1]-.84,z+sin(a)*d*.59)
            m.cone((x+.16,1.3+k*.17,z),mid,.153,.081,3,.65)
            m.cone(mid,tip,.093,.017,3,.71)
            for i in range(5):
                b=a+i*2.39
                tuft=shift(tip,(.86*cos(b),rng.uniform(-.51,.61),.86*sin(b)))
                m.cone(mid,tuft,.044,.009,2,.58,5)
                foliage(leaves,rng,*tuft,.89,.71,195 if j<2 else 289,True)
        if j in (0,1):
            # Extend the crown behind the central strands, keeping the sunset clear.
            start=(x,2.6,z)
            for k in range(9):
                end=(x+(.61 if not j else -.59)*(k+1),3.9+.67*sin(2.7*k),z-.18*k)
                m.cone(start,end,.098,.034,2,.49)
                foliage(leaves,rng,*end,1.29,1.03,692,True)
                start=end
        leaves.write(out,'canopy'+str(j))
    m.write(out,'trees')
    m=Mesh()
    for j in range(128):
        m.place(turn=TAU*j/128)
        for _ in range(69):
            x,y,z=rng.uniform(-.25,.25),rng.uniform(.04,.32),-rng.uniform(6.9,10)
            m.face([(x-.017,-.18,z),(x+.017,-.18,z),(x+.055,y,z)],int(rng.choice([17,19,20,21])),.47)
    m.write(out,'meadow')
    m=Mesh()
    for i in range(48):
        star(m,rng.uniform(-5,5),rng.uniform(-2,2),rng.uniform(-5,-1),rng.uniform(.009,.03),7)
    m.write(out,'motes')
    m=Mesh()
    for i in range(18):
        p=(rng.uniform(-5,5),rng.uniform(-1.5,1.5),rng.uniform(-5.7,3))
        stage.sakura_petal(m,p,rng.uniform(.047,.084),rng.uniform(0,TAU),rng.uniform(-1,1),22,.85)
    m.write(out,'drift')
    m=Mesh()
    for k in range(7):
        m.place(turn=TAU*k/7)
        y=.11+.53*(k%3)
        m.face([(-.078,y,.42),(0,y+.04,.73),(.088,y,.52),(0,y-.04,.29)],22 if k%2 else 20)
    m.write(out,'leaf')


if __name__=='__main__':
    sys.path.insert(0,str(SKILL/'tools/mdf'))
    import reme_import
    reme_import.load()
    stage.file=importlib.import_module('reme.modules.mesh.file_re_mesh')
    stage.parsed=importlib.import_module('reme.modules.mesh.re_mesh_parse')
    for theme,build in [('Rooftop',rooftop),('Garden',garden)]:
        out=ART/theme
        out.mkdir(exist_ok=True)
        foundation(out)
        halo=Mesh()
        build(out,halo)
        halo.write(out,'halo','Warmth')
        material(out,'Warmth','halo','fire_em')
        if '--maps' in sys.argv:
            folder=ROOT/'output'/theme
            folder.mkdir(exist_ok=True)
            if theme=='Garden':
                stage.SWATCHES[16:23]=['1a1714','24201a','172412','25361a','35491e','52682e','ffda93']
            else:
                stage.SWATCHES[16:21]=['081123','0b2016','10311c','22512b','296033']
                stage.SWATCHES[29]='0989ff'
                save(np.full((16,16,3),[21,107,255]),folder/'blue_em.png')
            stage.lookup(folder)
            paving(folder,theme=='Rooftop')
            skies=ROOT/'tools/stage_skies'
            if theme=='Rooftop':
                shutil.copyfile(skies/'Offices.png',folder/'offices_em.png')
            shutil.copyfile(skies/('Seoul.png' if theme=='Rooftop' else 'Garden.png'),folder/'sky_em.png')
