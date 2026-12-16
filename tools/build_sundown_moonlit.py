"""Run python -m tools.build_sundown_moonlit --maps for both sets and the EasyTexture sources.
Use MHWS BC7 sRGB, 30% black on colors (256x512) and bloom_em (16 square).
For Sundown / Moonlit respectively use 44% / 39% black on floor_em (2048 square),
46% / 48% on sky_em (2048x1024). Paving maps are 1024 square without overlay, ALBD alpha .10, linear
NRRO channels rough/.5/1/.5. Use automatic mips on the floor maps only.
"""
import importlib
from math import atan, cos, sin, pi, sqrt
import shutil
import sys

import numpy as np
from tools import build_stages as stage
from tools.build_stages import (ART, ROOT, SKILL, TAU, Mesh, RNG, glow, grain,
                                material, mist, mix, sat, save, shift)
from tools.build_rooftop_garden import polished_floor, star, shine

ROOM=7.68
EDGE=6.24


def foundation(out):
    night=out.name=='Moonlit'
    floor=Mesh()
    d=EDGE if night else ROOM
    floor.place(turn=0 if night else pi/4)
    corners=[(-d,0,-d),(-d,0,d),(d,0,d),(d,0,-d)]
    floor.face(corners,uv=[(.5+x/16,.5+z/16) for x,_,z in corners])
    floor.write(out,'stage','Ground')
    # Concentrate texels in the front view. Match the angular scale in both
    # axes at the moon and put the sun behind the studio corner.
    sky=Mesh()
    lo,hi=(.014,.548) if night else (-.217,.551)
    def point(i,y):
        t=(i/192-.5)*TAU
        return 26*sin(t),26*y,-26*cos(t)
    def longitude(t):
        return .47*t+atan(4.8*(t-.224))
    def u(i):
        t=(i/192-.5)*TAU
        if night:
            return .001+.998*(longitude(t)-longitude(-pi))/(longitude(pi)-longitude(-pi))
        return .5+.499*sin(t/2)+cos(t/2)**2*(.094*sin(t)-.153)
    for j in range(192):
        for y,h,b,v in [(-.96,lo,.997,.998),(lo,hi,.998,.002)]:
            sky.face([point(j,y),point(j+1,y),point(j+1,h),point(j,h)],
                     uv=[(u(j),b),(u(j+1),b),(u(j+1),v),(u(j),v)])
        sky.face([(0,-25,0),point(j+1,-.96),point(j,-.96)],uv=[(.5,.998)]*3)
        sky.face([(0,32,0),point(j,hi),point(j+1,hi)],uv=[(.5,.002),(u(j),.002),(u(j+1),.002)])
    sky.write(out,'sky','Vista')
    material(out,'Ground','stage','floor_em')
    material(out,'Vista','sky','sky_em')
    material(out,'Pigment','art','colors')


def paving(folder,night):
    n=2048
    u=(np.arange(n,dtype='f')+.5)*16/n-8
    v=u[:,None]
    stone=mist(n,n,13,11,306)
    grit=mist(n,n,76,98,834,4)
    if night:
        # Individual wet, worn flagstones. The moon streak breaks at every bevel.
        a,b=u/.52,v/.52
        tile=RNG(982).uniform(-1,1,(32,32)).astype('f')[np.floor(b).astype(int)+16,np.floor(a).astype(int)+16]
        x=a+.008*grit
        z=b+.008*grit
        edge=np.minimum(abs((x+.5)%1-.5),abs((z+.5)%1-.5))
        shadow=1-.8*glow(edge,.023)
        relief=.92+.14*stone+.14*grit+.11*tile
        streak=u+.302*v-1.48+.21*tile+.19*grit+.11*stone
        pools=glow(streak,.98)*glow(v+2.55,5.3)
        water=sat((grit*.68+stone*.35+tile*.37-.09)*2.2)
        rgb=mix((23,25,49),(66,77,128),glow(streak,4)*glow(v+1.42,6))
        rgb+=pools[...,None]*[32,39,68]
        rgb+=(pools*water*(.45+glow(streak,.47)))[...,None]*[85,106,153]
        rgb*=relief[...,None]
        rgb+=((.35+pools)*glow(edge-.035,.014))[...,None]*[39,56,88]
        rgb*=shadow[...,None]
        tint=(131,142,164)
        rough=17+grit*3+tile*2-water*9
        joints=glow(edge,.034)
    else:
        # The square slab is turned 45 degrees with the window bays.
        x,z=(u-v)/sqrt(2),(u+v)/sqrt(2)
        vein=mist(n,n,7,14,27)+.16*grit+.16*stone
        line=glow(vein-.14,.032)*sat(.68+stone*.97)
        edge=np.minimum(abs(abs(u)-ROOM/3),abs(abs(v)-ROOM/3))
        rim=np.maximum(abs(u),abs(v))
        rgb=mix((77,73,89),(158,125,133),glow(x,5.7)*glow(z+3.7,5.3))
        rgb+=glow(x+.14*stone,1.81)[...,None]*glow(z+2.74,3.88)[...,None]*[47,42,31]
        rgb+=glow(rim-6.7,1.03)[...,None]*[23,14,11]
        for side in (-1,1):
            reflected=glow(x-side*(1.8-.65*z)+.036*grit,.055+.022*abs(z+6.8))
            rgb*=1-.51*(reflected*glow(z+5.3,2.81))[...,None]
        rgb*=1+.042*stone[...,None]+.035*grit[...,None]
        rgb=mix(rgb,(183,115,70),line*.55)
        rgb=mix(rgb,(36,24,37),sat((.044-edge)*157))
        rgb+=glow(edge-.033,.006)[...,None]*[98,62,33]
        rgb*=1-.49*glow(rim-ROOM,.12)[...,None]
        tint=(153,147,144)
        rough=9+grit*1.7+line*6
        joints=glow(edge,.037)
    save(grain(rgb,3),folder/'floor_em.png')
    polished_floor(folder,rgb,tint,rough,joints)


def sundown(out):
    frame,light=Mesh(),Mesh()
    # Mitred continuous rails. Each strip has its own underside and diffuser.
    def ring(m,r,y,width,h,c,g=1):
        def p(d,v):return [(-d,v,-d),(d,v,-d),(d,v,d),(-d,v,d)]
        outer,inner=p(r,y),p(r-width,y)
        top,back=p(r,y+h),p(r-width,y+h)
        for i in range(4):
            def strip(a,b,gain):
                m.face([a[i-1],a[i],b[i],b[i-1]],c,gain)
            strip(outer,inner,g*.87)
            strip(top,outer,g)
            strip(inner,back,g)
            strip(back,top,g*.78)
    frame.place(turn=pi/4)
    light.place(turn=pi/4)
    for y,w,h,col in [(-.16,.135,.24,1),(.079,.105,.017,3),(3.016,.067,.071,1)]:
        ring(frame,ROOM,y,w,h,col)
    # Keep all overhead hardware with the lights to clear high camera cuts.
    for i,r in enumerate([6.66,5.35,4.04,2.73,1.42]):
        y=3.28+i*.044
        ring(light,r,y,.84,.144,0,.6)
        ring(light,r-.036,y-.018,.143,.021,2,.62)
        ring(light,r-.055,y-.034,.137,.02,7,1.16)
        ring(light,r+.004,y+.043,.01,.057,7)
    for j in range(4):
        a=j*pi/2
        frame.place(turn=a+pi/4)
        for k in (-1,1):
            x=k*ROOM/3
            frame.box(x,1.545,-ROOM+.052,.078,2.945,.062,1)
            frame.box(x+k*.144,1.548,-ROOM+.046,.014,2.947,.016,2)
            frame.box(x+.021,1.548,-ROOM+.084,.009,2.947,.008,4)
        frame.place(turn=a)
        for x in (-.063,.063):
            frame.box(x,1.548,-10.722,.023,2.947,.046,1)
        # A separate pendant over each corner, visible in the wide low shot.
        pos=frame.point((0,0,-9.22))
        light.place(*pos,a+pi/4)
        light.box(0,2.875,0,1.77,.102,1.77,1,.6)
        ring(light,.897,2.831,.021,.103,7,1.17)
        ring(light,.868,2.813,.087,.016,7,1.12)
        for s in (-1,1):
            light.box(.26*s,3.102,.26*s,.012,.358,.012,2,.62)
    frame.write(out,'panes')
    light.write(out,'strips')


def rose(m,rng,p,r,gain,tilt):
    # Tilt the flower face out of the bed. Shade from the throat to the rim.
    turn=rng.uniform(0,TAU)
    slant=rng.uniform(-.83,.83)
    def point(t,w,h):
        u=w*r*cos(t)
        v=r*(w*sin(t)*sin(tilt)+h*cos(tilt))
        z=r*(h*sin(tilt)-w*sin(t)*cos(tilt))
        return shift(p,(u*cos(slant)-z*sin(slant),v,z*cos(slant)+u*sin(slant)))
    for k in range(5):
        a=turn+k*TAU/5
        col=int(rng.choice([26,27,27,28]))
        g=gain*rng.uniform(.78,1.18)
        m.face([p,point(a-.81,.64,.16),point(a-.4,.96,.49),point(a,1,.38)],col,
               [g*.31,g*.65,g,g*.91])
        m.face([p,point(a,1,.38),point(a+.45,.89,.51),point(a+.81,.64,.16)],col,
               [g*.34,g*.91,g*1.09,g*.65])
        m.face([p,point(a-.7,.45,.45),point(a+.14,.44,.61),point(a+.69,.37,.39)],
               28,[g*.51,g*.98,g,g*.66])


def moonlit(out):
    rng=RNG(505)
    m=Mesh()
    # A dark limestone walk continues through the arbor.
    m.box(0,-.27,0,42,.42,42,16)
    for j in range(4):
        m.place(turn=j*pi/2)
        for k in range(24):
            z=-EDGE-.264-.53*k
            fade=1-.031*k
            for i in (-1,0,1):
                m.box(.68*i,-.061,z,.674,.1,.521,24,rng.uniform(.73,1.07)*fade)
        for s in (-1,1):
            m.box(1.066*s,-.025,-11.82,.073,.081,11.16,25,.65)
    # Dark shrubs soften the vanishing point beyond the last stones.
    shrubs=RNG(517)
    for j in range(4):
        m.place(turn=j*pi/2)
        for i in range(17):
            x=shrubs.uniform(-2.5,2.5)
            z=-18.71+abs(x)*2+shrubs.uniform(-.81,.55)
            h=shrubs.uniform(.33,1.08)+.28*abs(x)
            m.cone((x,-.09,z),(x,h,z),.75,.23,17,.59)
            for _ in range(139):
                a=shrubs.uniform(0,TAU)
                v=shrubs.uniform(.1,1.07)
                d=.85-.51*v
                p=(x+d*cos(a),v*h,z+d*sin(a))
                m.face([shift(p,(-.13,0,0)),shift(p,(.06,.13,.07)),
                        shift(p,(.16,0,-.04)),shift(p,(0,-.12,.09))],
                       int(shrubs.integers(16,20)),shrubs.uniform(.31,.76))
    m.write(out,'walk')
    # Rounded overgrown banks with compound flower heads at the silhouette.
    near,leaves,far=Mesh(),Mesh(),Mesh()
    def height(x,z):
        return .91+.111*sin(2.5*x+1.3*z)+.055*cos(6*x-3*z)+.053*sin(5*z)+.019*(-z-6.3)
    for side in (-1,1):
        def ridge(u,v):
            z=-6.43-v*11.5
            x=side*(1.13+u*(-z-1.13))
            return x,height(x,z)-.24,z
        for i in range(29):
            for j in range(18):
                a,b=i/29,(i+1)/29
                c,d=j/18,(j+1)/18
                pts=[ridge(a,c),ridge(b,c),ridge(b,d),ridge(a,d)]
                leaves.face(pts,17,[.71,.64,.88,.73])
                for k in ([0] if i==0 else [])+([1] if j==0 else []):
                    p,q=pts[k-1],pts[k]
                    leaves.face([p,q,(q[0],-.13,q[2]),(p[0],-.13,p[2])],17,[.87,.86,.19,.24])
        for _ in range(4300):
            x=rng.uniform(1.1,6.48)*side
            z=-6.32-2.54*rng.random()**2.37
            y=height(x,z)-rng.uniform(.02,.43)-.59*rng.random()**2
            if x*side<1.29:
                z=-rng.uniform(6.5,15)
                x=side*1.09
            p=(x,y,z)
            a=rng.uniform(0,TAU)
            length=rng.uniform(.051,.145)
            u,w=length*cos(a),length*sin(a)
            g=rng.uniform(.73,1.12)*min(1,y+.58)
            leaves.face([shift(p,(-u,-.067,-w)),shift(p,(-.37*w,.032,.37*u)),
                         shift(p,(u,.089,w)),shift(p,(.37*w,.008,-.37*u))],
                        int(rng.integers(18,22)),[g*.25,g*.85,g,g*.57])
        for j in range(533):
            x=rng.uniform(1.15,6.51)*side
            z=-rng.uniform(6.42,8.65)
            y=height(x,z)+rng.uniform(-.17,.14)
            if j<318:
                z=-rng.uniform(6.23,6.4)
                y=height(x,z)*rng.uniform(.053,1.14)
            g=rng.uniform(.45,1.05)*(.51+.39*min(1,y))*(1+.23*cos(.94*x))
            rose(near,rng,(x,y,z),rng.uniform(.045,.105),g,rng.uniform(.48,1.7))
        for _ in range(2000):
            z=-rng.uniform(7.15,17.5)
            x=side*rng.uniform(1.1,-z)
            y=height(x,z)+rng.uniform(-.21,.25)
            r=rng.uniform(.043,.117)
            g=rng.uniform(.26,.74)*(1.16+.044*z)
            a=rng.uniform(0,TAU)
            for k in range(4):
                t=a+k*pi/2
                u,w=r*cos(t),r*sin(t)
                far.face([(x,y,z),(x+.38*u-.53*w,y+.38*w+.53*u,z+.03),
                          (x+u,y+w,z+.042),(x+.38*u+.53*w,y+.38*w-.53*u,z+.03)],
                         27,[g*.41,g*.83,g,g*.65])
    leaves.write(out,'hedge')
    near.write(out,'roses')
    far.write(out,'field')
    # Two hoops with a trellis between them and overlapping clusters of roses.
    iron,flowers=Mesh(),Mesh()
    def arch(t,z=-7.64,r=1.28):
        a=min(pi,max(0,t))
        return r*cos(a),1.09+r*sin(a)-abs(t-a),z
    for z in (-7.47,-7.81):
        for r in (1.19,1.36):
            prev=arch(-1.11,z,r)
            for j in range(66):
                p=arch(pi*j/64 if j<65 else pi+1.11,z,r)
                iron.cone(prev,p,.028,.028,24,.83,6)
                prev=p
    for t in np.linspace(-1,pi+1,36):
        iron.beam(arch(t,-7.47),arch(t,-7.81),.035,.03,25)
    for i in range(2790):
        t=rng.uniform(-1.04,pi+1.04)
        p=arch(t,rng.uniform(-7.88,-7.39),rng.uniform(1.12,1.47))
        x,y,z=p
        r=rng.uniform(.043,.107)
        g=rng.uniform(.48,.95)
        iron.face([(x-r,y,z),(x,y+r,z+.09),(x+r,y,z-.041),(x,y-r,z)],
                  int(rng.integers(16,21)),[g*.54,g,g*.65,g*.27])
    for _ in range(360):
        t=rng.uniform(-1.03,pi+1.03)
        p=arch(t,rng.uniform(-7.57,-7.31),rng.uniform(1.1,1.47))
        rose(flowers,rng,p,rng.uniform(.05,.113),rng.uniform(.29,.69),rng.uniform(.87,1.96))
    iron.write(out,'arbor')
    flowers.write(out,'wreath')
    m=Mesh()
    for i in range(34):
        a=rng.uniform(0,TAU)
        d=rng.uniform(4.8,11.2)
        stage.sakura_petal(m,(d*cos(a),rng.uniform(-1.7,1.7),d*sin(a)),rng.uniform(.037,.091),
                           a,rng.uniform(-1.4,1.4),28,.89)
    m.write(out,'flurry')


def particles(out,night):
    rng=RNG(118 if night else 111)
    m,haze=Mesh(),Mesh()
    for i in range(107):
        a=rng.uniform(0,TAU)
        r=rng.uniform(5.3,13.7 if night else 8.4)
        p=(r*sin(a),rng.uniform(-2,4.35),-r*cos(a))
        size=rng.uniform(.007,.033)
        m.place(*p,a)
        c=int(rng.choice([27,28,30,31] if night else [6,7,13,22]))
        if i%5==0:
            star(m,0,0,0,size,c)
        else:
            m.face([(-size,0,0),(0,size,0),(size,0,0),(0,-size,0)],c)
        if i%3==0:shine(haze,*p,size*rng.uniform(4.7,10.5))
    m.write(out,'dust')
    haze.write(out,'aura','Warmth')
    material(out,'Warmth','aura','bloom_em')
    m=Mesh()
    for k in range(10):
        m.place(turn=k*TAU/10)
        y=.19+.21*(k%3)
        if night:
            stage.sakura_petal(m,(0,y,.53+.24*sin(k*4)),.31,k*1.73,.47,28,1.07)
        else:
            star(m,0,y,.58+.2*cos(k*5),.079,22 if k%3 else 7)
    m.write(out,'frost' if night else 'gold')


if __name__=='__main__':
    sys.path.insert(0,str(SKILL/'tools/mdf'))
    import reme_import
    reme_import.load()
    stage.file=importlib.import_module('reme.modules.mesh.file_re_mesh')
    stage.parsed=importlib.import_module('reme.modules.mesh.re_mesh_parse')
    for theme,build in [('Sundown',sundown),('Moonlit',moonlit)]:
        night=theme=='Moonlit'
        out=ART/theme
        out.mkdir(exist_ok=True)
        foundation(out)
        build(out)
        particles(out,night)
        if '--maps' in sys.argv:
            folder=ROOT/'output'/theme
            folder.mkdir(exist_ok=True)
            if night:
                stage.SWATCHES[16:22]=['060b17','0a1426','102039','142f4a','1f3e58','375575']
                stage.SWATCHES[24:29]=['1b243c','31456b','6586b4','93b2dd','d5eaff']
            stage.lookup(folder)
            paving(folder,night)
            save(np.full((16,16,3),[95,155,255] if night else [255,154,69]),folder/'bloom_em.png')
            shutil.copyfile(ROOT/'tools/stage_skies'/(theme+'.png'),folder/'sky_em.png')
