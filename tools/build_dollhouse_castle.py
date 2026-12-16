"""Build the Dollhouse and Pumpkin Castle sets with python -m tools.build_dollhouse_castle.
EasyTexture MHWS BC7, automatic mips on the two paving maps only. Pack colors and *_em as ALBD with 30% black.
Use unmodified paving_albd RGB with alpha .10, paving_nrro channels
rough, .5, 1, .5. Export the two paving maps at 1024 square, others at source size.
"""
from math import sin, cos, pi, sqrt
import importlib
import sys

import numpy as np

from tools import build_stages as stage
from tools.build_stages import (Mesh, ART, ROOT, SKILL, TAU, RNG, mist, sat,
                                mix, glow, grain, save, material)
from tools.build_rooftop_garden import foundation, polished_floor, shine, star, orb


DOLL=['403052','664479','9263aa','ad75ce','be8ae5','e9b9ff','ffdcff','fff9fb',
      '783a65','c56994','e684b5','ffa8ce','ffd6e6','ffe8de','f5cf8c','fff4ca',
      '323355','5f5290','7873b2','a5a2ec','cac7ff','e8def9','ffce7d','ffefff',
      '57375d','926a76','71948d','83cbaa','70cbf9','e0faff','fcefff','ffffff']
NIGHT=['0a080e','150f18','26151b','412222','623525','8b5136','cf9852','ffe8aa',
       '421313','62200b','8f320e','e45b16','ff8720','ffbc43','ffdb68','ffefb4',
       '070a14','121831','1a2944','30466b','57779c','799bc9','a6d1fe','daeeff',
       '251923','61412b','ab7444','e4b765','f7a03d','ffca76','ffe9b0','fffef1']


def maps(folder,doll):
    palette=np.array([list(bytes.fromhex(s)) for s in (DOLL if doll else NIGHT)],dtype='f')
    save(np.repeat(palette[:,None,:]*np.linspace(0,1.22,256)[None,:,None],16,axis=0),folder/'colors.png')
    n=2048
    x=(np.arange(n,dtype='f')+.5)*16/n-8
    z=x[:,None]
    vein=mist(n,n,17,11,705)
    fleck=mist(n,n,48,39,144,4)
    if doll:
        u,v=(x+z)*.91,(x-z)*.91
        a,b=abs((u+.5)%1-.5),abs((v+.5)%1-.5)
        edge=np.minimum(a,b)
        rgb=mix((106,74,141),(183,145,207),glow(x,5)*glow(z,5))
        rgb+=glow(abs(x)-4.5,1.3)[...,None]*glow(z+5.5,2.2)[...,None]*[52,42,64]
        for u in (.41,1.52,2.66,-1.24,3.69):
            rgb*=1-.52*glow(x-u,.54)[...,None]*glow(abs(z)-7.21,.63)[...,None]
        rgb*=1-.12*glow(edge,.025)[...,None]
        rgb*=1-.51*sat((.086-np.hypot(a,b))*200)[...,None]
        tint=(147,133,156)
        rough=11+2*fleck
    else:
        u,v=x/.83,z/.83
        edge=np.minimum(abs((u+.5)%1-.5),abs((v+.5)%1-.5))
        tile=(np.floor(u)+np.floor(v))%2
        rgb=mix((15,12,20),(128,111,99),tile)
        light=.23+.49*glow(x,4.9)*glow(z,4.7)
        rgb*=light[...,None]
        rgb+=glow(x+.45+.045*fleck,.97)[...,None]*glow(z+5,2.7)[...,None]*[11,23,46]
        for dx,dz in [(-4.45,-4.2),(4.45,-4.2),(-2.82,-5.3),(3.1,-5.65),(-5,1),(5,1),(-3.2,5.4),(3.2,5.4)]:
            rgb+=glow(x-dx+.038*fleck,.67)[...,None]*glow(z-dz,1.3)[...,None]*[93,45,11]
        for dx,dz in [(-4.26,-4.2),(4.26,-4.2),(-2.83,-5.41),(2.83,-5.41)]:
            rgb*=1-.85*glow(x-dx,.46)[...,None]*glow(z-dz,.29)[...,None]
        rgb*=1-.66*glow(edge,.009)[...,None]
        tint=(146,139,143)
        rough=14+3*fleck+2*vein-4*tile
    rgb*=1+((.029 if doll else .111)*vein+.026*fleck)[...,None]
    save(grain(rgb),folder/'floor_em.png')
    polished_floor(folder,rgb,tint,rough,glow(edge,.018))
    # Backlit panels. The vignette and the lower trim share the wall's UV space.
    y,t=np.ogrid[1:0:1024j,-1:1:1024j]
    patina=mist(1024,1024,22,12,31)
    if doll:
        lit=(.64+.36*glow(t,.82))*(.55+.45*glow(y-.47,.49))
        rgb=mix((69,39,111),(157,126,197),lit)
        rgb+=np.sin(t*67)[...,None]*[4,4,4]
        rgb*=1-.31*glow(y-.98,.156)[...,None]
        rgb+=glow(abs(t)-.92,.105)[...,None]*[23,14,22]
        rgb+=glow(t-.33,.132)[...,None]*glow(y-.43,.41)[...,None]*[29,30,42]
    else:
        pattern=np.cos(t*21*pi)+np.sin(y*pi*16)
        lit=glow(t,.74)*glow(y-.55,.36)*(.89+.11*patina)
        rgb=mix((19,13,21),(84,42,26),lit)
        rgb+=glow(abs(pattern)-.74,.12)[...,None]*[9,6,3]
        rgb+=glow(abs(t)-.79,.15)[...,None]*glow(y-.55,.31)[...,None]*[58,28,7]
    save(grain(rgb,6),folder/'wall_em.png')
    y,t=np.ogrid[1:0:1024j,-1:1:2048j]
    cloud=mist(1024,2048,17,20,64)
    if doll:
        rgb=mix((255,213,239),(100,181,247),sat(y+.17*cloud))
        rgb=mix(rgb,(255,245,255),sat((cloud-.21)*2.5))
        save(np.full((16,16,3),[230,160,255]),folder/'blue_em.png')
    else:
        rgb=mix((25,32,58),(4,4,16),sat(y*1.5+.3*cloud))
        # Use a moon left of the iron gate centre, with a cool halo through the mist.
        r=np.hypot((t+.061)*2.58,y-.192)
        rgb+=glow(r,.18)[...,None]*[73,96,141]
        rgb=mix(rgb,(223,229,255),sat((.063-r)*920))
        rgb*=1-.46*sat((cloud-.05)*1.54)[...,None]
        rgb+=sat(cloud-.23)[...,None]*[12,18,28]
    save(grain(rgb,3),folder/'sky_em.png')


def panel(m,x,y,z,w,h):
    m.face([(x-w/2,y,z),(x+w/2,y,z),(x+w/2,y+h,z),(x-w/2,y+h,z)],
           uv=[(.002,.998),(.998,.998),(.998,.002),(.002,.002)])


def ellipse(m,p,r,c,g=1,n=10,rows=6):
    x,y,z=p
    def pt(i,j):
        a,b=TAU*i/n,pi*(j/rows-.5)
        return x+r[0]*sin(a)*cos(b),y+r[1]*sin(b),z+r[2]*cos(a)*cos(b)
    for i in range(n):
        for j in range(rows):
            pts=[pt(i,j),pt(i+1,j),pt(i+1,j+1),pt(i,j+1)]
            if j==0:pts.pop(0)
            elif j==rows-1:pts.pop()
            m.face(pts,c,g*(.76+.19*sin(pi*((j+.5)/rows-.5))+.088*cos(TAU*i/n+.88)))


def drape(m,x,y,z,w,h,c,side):
    def pt(i,j):
        u,v=i/24,j/8
        pinch=1-.54*sin(pi*v*.76)**4
        return (x+w*u*side*pinch,y-h*v+.039*cos(u*7*pi)*v,
                z+.065*cos(u*8*pi)*pinch+.06*sin(v*TAU))
    for i in range(24):
        for j in range(8):
            m.face([pt(i,j),pt(i+1,j),pt(i+1,j+1),pt(i,j+1)],c,
                   .86+.18*cos(i*pi/3+.7)-.064*j/8)
    m.box(x+side*w*.26,y-h*.64,z+.044,.64*w,.057,.127,14)


def bow(m,x,y,z,r):
    for sign in (-1,1):
        ellipse(m,(x+sign*r*.57,y,z),(r*.56,r*.39,r*.21),10,1,8,4)
        m.beam((x,y,z),(x+sign*r*.48,y-r*.77,z),r*.14,r*.27,9)
    orb(m,(x,y,z+.08),r*.29,12)


def dollhouse(out,aura,wall):
    m,fabric,props,lights=Mesh(),Mesh(),Mesh(),Mesh()
    def bulbs(x,y,z,count,dx=0,dy=0):
        for i in range(count):
            p=x+i*dx,y+i*dy,z
            lights.cone(p,(p[0],p[1],z+.052),.078,.069,31,1.18,10)
            shine(aura,*lights.point((p[0],p[1],z+.072)),.39)
    def window(x,y,z,w=1,h=1.24):
        m.box(x,y,z,w+.17,h+.17,.088,2,.9)
        m.face([(x-w/2,y-h/2,z+.055),(x+w/2,y-h/2,z+.055),
                (x+w/2,y+h/2,z+.055),(x-w/2,y+h/2,z+.055)],28,[.75,.76,.96,.89])
        for u in (-.5,0,.5):m.box(x+w*u,y,z+.084,.046,h+.12,.048,7)
        for u in (-.5,-.16,.16,.5):m.box(x,y+h*u,z+.084,w+.09,.042,.05,7)
        m.box(x,y-h*.5-.06,z+.105,w+.24,.091,.23,21)
        for s in (-1,1):drape(fabric,x+s*w*.62,y+h*.5+.041,z+.159,w*.43,h*1.11,18,-s)
        m.box(x,y+h*.5+.095,z+.16,w+.39,.19,.29,4)
        for i in range(11):
            m.box(x+w*(i-5)*.118,y+h*.5+.014,z+.31,w*.09,.103,.028,5)
    for turn in (0,pi):
        for mesh in (m,fabric,props,lights,wall):mesh.place(turn=turn)
        # Join the wallpaper at the balcony and use continuous corner posts.
        panel(wall,0,0,-8.36,9.3,2.23)
        panel(wall,0,2.23,-8.36,9.3,2.42)
        for x in (-4.58,4.58):
            m.box(x,2.245,-7.42,.22,4.61,1.97,4)
            m.box(x,2.245,-6.4,.32,4.58,.13,3)
            for y in (0,2.23):
                bulbs(x,y+.14,-6.32,7,dy=.321)
        m.box(1.27,2.28,-7.46,6.58,.186,2.11,5)
        m.box(1.27,2.27,-6.36,6.62,.31,.17,3)
        bulbs(-1.84,2.29,-6.26,19,.345)
        m.box(0,4.61,-7.43,9.6,.204,2.65,4)
        for x in (-2.85,0,2.85):window(x,3.44,-8.29)
        window(1.52,1.13,-8.29,1.12,1.32)
        # Staggered lower and upper flights meet at a landing left of the tea room.
        m.box(-3.95,.56,-7.36,1.18,1.20,1.99,4)
        for j in range(2):
            z=-6.87-.96*j
            for k in range(10):
                x=-2.09-.141*k if not j else -3.42+.141*k
                h=(1+j*10+k)*.118
                m.box(x,h/2-.012,z,.14,h+.024,.92,3)
                m.box(x,h,z,.176,.038,.95,5)
                if k%3==0:
                    m.box(x,h+.264,z+.44,.035,.54,.035,7)
                    orb(m,(x,h+.54,z+.44),.043,14)
            m.beam((-2.09,.658+j*2.242,z+.44),(-3.42,1.72+j*.118,z+.44),.059,.056,21)
        for x in (-4.39,-3.51):m.box(x,1.45,-6.41,.044,.62,.044,7)
        m.box(-3.95,1.76,-6.41,1,.05,.05,21)
        # Curved lavender roof and scalloped eaves.
        for i in range(25):
            x=(i-12)*.393
            m.beam((x,4.67,-6.1),(x,5.61,-8.35),.389,.177,4,1.11)
            m.cone((x,4.66,-6.2),(x,4.66,-6.077),.196,.19,4,1,12)
            for k in range(4):
                lights.box(x,4.836+k*.196,-6.26-k*.47,.074,.038,.087,31)
        for x in (-2.27,2.27):
            m.box(x,5.24,-7.14,1,.82,.73,6)
            m.box(x,5.28,-6.762,.55,.47,.067,19)
            m.box(x,5.28,-6.72,.035,.5,.04,7)
            m.box(x,5.28,-6.708,.57,.04,.04,7)
            for s in (-1,1):
                m.beam((x,6,-6.81),(x+s*.61,5.57,-6.81),.71,.104,3)

        # The dance floor ends at 6.72 m. Meet its edge without covering it.
        m.face([(-7.67,0,-8.4),(-7.67,0,-6.72),(7.67,0,-6.72),(7.67,0,-8.4)],4,.93)
        for x in (.41,2.66):
            for s in (-1,1):
                for z in (-7.61,-7.07):
                    props.box(x+s*.31,.116,z,.061,.23,.065,15)
                ellipse(props,(x+s*.4,.39,-7.39),(.104,.181,.4),6)
            ellipse(props,(x,.242,-7.36),(.487,.137,.425),7)
            ellipse(props,(x,.464,-7.64),(.488,.41,.163),11)
            ellipse(props,(x-.089,.483,-7.48),(.26,.222,.096),19)
        props.cone((1.52,0,-7.28),(1.52,.56,-7.28),.066,.043,21)
        props.cone((1.52,.54,-7.28),(1.52,.591,-7.28),.435,.435,7,1,24)
        for i in range(3):
            props.box(1.55,.621+.046*i,-7.26,.29,.044,.204,9+i)
            props.box(1.55,.621+.046*i,-7.151,.267,.033,.006,7)
        for z in (-7.26,-7.91):
            props.box(1.65,2.62,z,1.99,.061,.051,6)
        props.box(1.65,2.63,-7.58,2.09,.33,.99,11)
        props.box(1.65,2.75,-7.58,2.12,.17,1.014,6)
        for i in range(3):
            ellipse(props,(1.01+i*.61,2.866,-7.65),(.306,.13,.273),12 if i!=1 else 19)
        props.box(-.47,1.37,-8.247,.78,1.021,.075,15)
        props.box(-.47,1.37,-8.185,.629,.88,.066,19)
        bow(props,-.47,1.46,-8.09,.198)
        for x in (-1.24,3.69):
            props.cone((x,0,-7.8),(x,.343,-7.8),.119,.179,7)
            for i in range(8):
                a=i*TAU/8
                p=(x+.25*cos(a),.612+.136*sin(i*7),-7.8+.245*sin(a))
                props.beam((x,.27,-7.8),p,.015,.018,26)
                ellipse(props,p,(.122,.087,.088),27 if i%2 else 26,1,7,4)
        for side in (-1,1):
            m.box(6.2*side,2.23,-6.58,3.1,4.50,.16,6)
            window(6.13*side,3.31,-6.42,1.34,1.15)
            m.box(6.13*side,2.16,-6.28,2.91,.26,.51,3)
            bulbs(6.13*side-1.19,2.16,-5.995,8,.34)
            drape(fabric,4.77*side,2.06,-6.05,1.11,1.99,4,side)
            drape(fabric,7.51*side,2.06,-6.05,1.11,1.99,4,-side)
            m.box(6.14*side,.92,-6.39,2.03,1.83,.154,17,.87)
            for j in range(4):
                m.box(6.14*side,.12+j*.45,-6.21,1.91,.046,.31,20)
                for k in range(5):
                    m.box(6.14*side-.62+.27*k,.29+j*.45,-6.24,.18,.23+.046*(k%3),.187,9+(k+j)%5)
    for a in (-pi/2,pi/2):
        for mesh in (m,fabric,props,lights,wall):mesh.place(turn=a)
        panel(wall,0,0,-7.66,13.2,4.61)
        m.face([(-6.72,0,-7.67),(-6.72,0,-6.72),(6.72,0,-6.72),(6.72,0,-7.67)],5)
        m.box(0,4.37,-7.48,13.2,.26,.45,4)
        bulbs(-6.19,4.37,-7.23,32,.4)
        for x in (-4.6,-2.3,0,2.3,4.6):
            window(x,2.23,-7.59,1.38,2.52)
            bow(props,x,3.71,-7.31,.251)
        # Plush bear beside the curtains.
        for x in (-4.89,4.89):
            ellipse(props,(x,.626,-6.53),(.55,.641,.467),25,1.2)
            ellipse(props,(x,1.363,-6.53),(.646,.573,.551),25,1.19,14,9)
            for s in (-1,1):
                orb(props,(x+.451*s,1.78,-6.54),.224,25,1.14,10)
                orb(props,(x+.451*s,1.78,-6.43),.136,11)
                orb(props,(x+.211*s,1.41,-6.012),.051,0)
                ellipse(props,(x+.52*s,.63,-6.34),(.183,.32,.224),25,1.14)
                orb(props,(x+.49*s,.48,-6.17),.143,12)
                ellipse(props,(x+.4*s,.259,-6.21),(.256,.246,.288),12)
            ellipse(props,(x,1.236,-5.997),(.231,.161,.075),13)
            orb(props,(x,1.31,-5.911),.068,0)
            bow(props,x,.861,-6.055,.22)
    m.write(out,'house')
    fabric.write(out,'curtains')
    props.write(out,'toys')
    lights.write(out,'bulbs')
    m=Mesh()
    bow(m,0,0,0,.34)
    m.write(out,'ribbon')
    m=Mesh()
    for i in range(9):
        m.place(turn=i*TAU/9)
        star(m,0,.24+.64*(i%3)/3,.44+.11*sin(i),.089,11 if i%2 else 20)
    m.write(out,'confetti')


def pumpkin(m,x,y,z,r,turn):
    m.place(x,y,z,turn)
    def point(a,b,offset=0):
        d=(1-.062*cos(10*a))*cos(b)+offset
        return r*d*sin(a),r*(.84-.092*sin(b)**8)*sin(b),r*d*cos(a)
    for i in range(40):
        a=i*TAU/40
        for j in range(10):
            b=(j-5)*pi/10
            p=[point(a,b),point(a+TAU/40,b),point(a+TAU/40,b+pi/10),point(a,b+pi/10)]
            if j==0:p.pop(0)
            elif j==9:p.pop()
            light=.79+.18*cos(a+.48)+.14*sin(b)
            m.face(p,10 if i%4 in (1,2) else 9,light)
    m.cone((0,r*.7,0),(.103*r,r*1.07,.061*r),.121*r,.076*r,25)
    def face(points,col):
        m.face([point(a,b,.044) for a,b in points],col,1.19)
    # Follow the fluted surface with little patches to keep the grin visible at side angles.
    for s in (-1,1):
        for i in range(6):
            a=i/6
            b=(i+1)/6
            tilt=.21 if r<.34 else .03
            face([(s*(.13+.54*a),.084+tilt*a),(s*(.13+.54*b),.084+tilt*b),
                  (s*(.13+.54*b),.089+tilt*b+.39*(1-abs(2*b-1))),
                  (s*(.13+.54*a),.089+tilt*a+.39*(1-abs(2*a-1)))],14)
    face([(-.12,-.082),(.12,-.082),(0,.073)],13)
    for i in range(20):
        a=-.92+i*.092
        b=a+.092
        tooth=.138 if i in (4,5,9,10,14,15) else 0
        def grin(u,lower):
            return u,(-.581+.562*u*u if lower else -.216-tooth+.221*u*u)
        face([grin(a,True),grin(b,True),grin(b,False),grin(a,False)],15)


def cobweb(m,x,y,z,d):
    def pt(i,t):
        a=i*pi/14
        return x+d*t*cos(a),y-abs(d)*t*sin(a),z
    for i in range(8):
        m.beam((x,y,z),pt(i,1),.009,.007,21,.63)
        if i:
            for k in range(1,7):
                t=k/6
                mid=pt(i-.5,t*.94)
                m.beam(pt(i-1,t),mid,.006,.006,20)
                m.beam(mid,pt(i,t),.006,.006,20)


def balustrade(m,p,q,n):
    def pt(f,y):
        return tuple(a+(b-a)*f+v for a,b,v in zip(p,q,(0,y,0)))
    for h,w,c in [(.05,.071,4),(.71,.047,26),(.785,.087,5)]:
        m.beam(pt(0,h),pt(1,h),w,w,c)
    for i in range(n+1):
        t=i/n
        m.beam(pt(t,0),pt(t,.82),.041,.041,25)
        if i%4==0:
            orb(m,pt(t,.867),.068,27)
        if i<n:
            for k in range(11):
                a=k*pi/5
                u=t+(.5+.38*sin(a))/n
                b=pt(u,.384+.242*cos(a))
                if k:m.beam(last,b,.018,.018,26)
                last=b


def castle(out,halo,wall):
    m,trim,iron,glass,web=Mesh(),Mesh(),Mesh(),Mesh(),Mesh()
    rng=RNG(151)
    for j in range(4):
        a=j*pi/2
        for mesh in (m,trim,iron,glass,web,wall):mesh.place(turn=a)
        m.box(0,-.09,-7.34,16.64,.17,2.21,1)
        m.box(0,7.27,-7.91,16.61,.27,.81,3)
        for x in (-6.94,-2.04,2.04,6.94):
            m.box(x,3.65,-8.04,.38,7.31,.49,3)
            for y in (.15,.56,3.15,3.46,6.84,7.06):
                m.box(x,y,-8.041,.49,.081,.612,5)
            for n in range(4):m.box(x-.135+n*.09,3.67,-7.786,.023,6.26,.04,25)
        for x in (-7.61,-3.03,3.03,7.61):
            panel(wall,x-.11*(1 if x>0 else -1),0,-8.33,1.84,7.38)
        if j:
            panel(wall,0,0,-8.31,4.17,7.35)
            for u in (-1.5,-.5,.5,1.5):
                m.box(u,1.36,-8.24,.94,2.66,.081,3)
                m.box(u,1.36,-8.18,.83,2.48,.08,2)
            for y in (2.77,3.01,6.61):m.box(0,y,-8.13,4.17,.095,.33,5)
        else:
            panel(wall,0,3.21,-8.31,4.16,4.17)
            # Open moonlit gate, with an offset gap between the leaves.
            for s in (-1,1):
                iron.place(1.99*s,0,-8.02,-s*(.72 if s<0 else .28))
                for i in range(9):
                    u=-s*.206*i
                    h=2.41+.23*cos(i*.42)
                    iron.box(u,h/2,0,.031,h,.043,1)
                    iron.cone((u,h,0),(u,h+.171,0),.075,.001,25)
                for y in (.22,.77,1.83,2.15):iron.box(-s*.836,y,0,1.716,.06,.052,1)
            iron.place()
            cobweb(web,-2,3,-7.62,1.38)
            cobweb(web,1.99,3,-7.64,-.95)
        for s in (-1,1):
            x=s*5.34
            panel(wall,x,0,-8.31,2.91,3.47)
            # Tracery set into a tall round-headed window.
            for k in range(25):
                b=k*pi/24
                p=(x+1.41*cos(b),5.22+1.41*sin(b),-8.18)
                if k:
                    trim.beam(last,p,.136,.136,4)
                    trim.face([last,p,(p[0],7.38,-8.18),(last[0],7.38,-8.18)],3)
                last=p
            for k in range(-2,3):
                h=5.22+sqrt(1.41**2-(.58*k)**2)
                trim.box(x+k*.58,(h+3.46)/2,-8.19,.046,h-3.46,.072,1)
            for h in (3.5,4.29,5.2):trim.box(x,h,-8.19,2.93,.09,.121,3)
            for k in range(8):
                z=-8.79-rng.random()*2
                trim.box(x+rng.uniform(-1.31,1.31),1.74,z,.12,.65,.23,17)
            cobweb(web,s*6.94,6.99,-7.61,-1.63*s)
    m.place()
    trim.place()
    m.box(0,7.37,0,16.7,.12,16.7,2)
    for i in range(-4,5):
        m.box(i*1.87,7.17,0,.173,.311,16.23,3)
        m.box(0,7.06,i*1.87,16.23,.164,.121,4)
    # Wraparound gallery with turned highlights and twin staircases.
    railing=Mesh()
    for j in range(4):
        for mesh in (m,railing):mesh.place(turn=j*pi/2)
        m.box(0,3.07,-7.43,15.99,.26,1.85,3)
        for y,c in [(2.91,4),(2.96,25),(3.19,5)]:
            m.box(0,y,-6.48,16.21,.044,.103,c)
        if j:
            balustrade(railing,(-6.52,3.2,-6.49),(6.52,3.2,-6.49),24)
        else:
            balustrade(railing,(-4.13,3.2,-6.49),(4.13,3.2,-6.49),22)
            web.place()
            cobweb(web,4.02,2.91,-6.16,-1.52)
    m.place()
    trim.place()
    web.place()
    m.box(0,-.135,-16.84,25,.24,17.74,17,.66)
    m.box(0,-.054,-9.07,3.14,.094,1.96,19,.51)
    for s in (-1,1):
        for i in range(17):
            x=s*(5.65-i*.053)
            z=-2.02-.271*i
            h=(i+1)*3.19/17
            m.box(x,h/2,z,1.63,h,.281,3)
            m.box(x,h,z,1.67,.054,.31,5)
            m.box(x,h+.03,z,.93,.017,.293,8)
        for dx in (-.76,.76):
            balustrade(trim,(s*(5.65+dx),.195,-2.02),(s*(4.8+dx),3.19,-6.46),16)
        # Standing candelabra flank the opening.
        for z in (-5.57,4.61):
            x=s*3.91
            m.cone((x,0,z),(x,1.69,z),.046,.031,26)
            m.cone((x,0,z),(x,.163,z),.285,.052,25)
            for k in (-1,0,1):
                u=x+k*.199
                h=2.07-abs(k)*.157
                trim.beam((x,1.28,z),(u,1.46,z),.033,.034,26)
                trim.beam((u,1.46,z),(u,h-.283,z),.03,.031,26)
                m.cone((u,h-.3,z),(u,h,z),.034,.034,7,.91)
                ellipse(glass,(u,h+.062,z),(.029,.079,.029),15,1.2,6,4)
                shine(halo,u,h+.076,z,.472)
    # A tilted coffin beside the west stair, with a raised brass edge.
    outline=[(-.32,0),(.32,0),(.57,1.58),(.32,2.14),(-.32,2.14),(-.57,1.58)]
    def lid(x,y,z):
        return -3.55+x-.21*y,.07+y+.21*x,-3.24+z-.12*y
    for k,(x,y) in enumerate(outline):
        a,b=outline[k-1]
        m.face([lid(0,1,0),lid(a,b,0),lid(x,y,0)],2)
        m.face([lid(a,b,0),lid(a,b,-.32),lid(x,y,-.32),lid(x,y,0)],4)
        m.beam(lid(a,b,.019),lid(x,y,.019),.048,.039,25)
        m.beam(lid(a*.87,.1+b*.91,.016),lid(x*.87,.1+y*.91,.016),.019,.023,26)
    m.beam(lid(0,.53,.041),lid(0,1.81,.041),.056,.086,26)
    m.beam(lid(-.256,1.45,.041),lid(.256,1.45,.041),.061,.081,26)
    # The chandelier hangs behind the main dancing area.
    chain=Mesh()
    for i in range(10):
        a=TAU*i/10
        chain.place(turn=a)
        chain.beam((0,-2.69,0),(1.21,-2.14,0),.053,.067,26)
        chain.beam((.082,-1.31,0),(1.21,-2.14,0),.025,.025,25)
        h=-2.47+.263*(i%2)
        chain.cone((1.21,h,0),(1.21,h+.14,0),.193,.086,27)
        ellipse(chain,(1.21,h-.16,0),(.201,.253,.201),29,1.06,12,8)
        for k in range(6):
            b=k*TAU/6
            chain.beam((1.21+.146*cos(b),h,.146*sin(b)),
                       (1.21+.146*cos(b),h-.328,.146*sin(b)),.021,.022,26)
        orb(chain,(1.21,h-.446,0),.066,7,1,7)
        for k in range(8):
            b=k*TAU/80
            p=(1.21*cos(b),-2.18-.124*sin(k*pi/8),1.21*sin(b))
            if k:chain.beam(last,p,.018,.021,26)
            last=p
            if k in (2,4,6):
                u,v,w=p
                chain.cone(p,(u,v-.14,w),.01,.041,27)
                chain.cone((u,v-.14,w),(u,v-.26,w),.041,.001,30)
    chain.place()
    chain.cone((0,-2.88,0),(0,1.41,0),.099,.038,26)
    ellipse(chain,(0,-2.94,0),(.309,.39,.309),7,1.2)
    for i in range(10):
        a=TAU*i/10
        shine(halo,1.21*cos(a),3.22+.263*(i%2),-5.06+1.21*sin(a),.88)
    chain.write(out,'chandelier')
    # Vary the grave markers and branch silhouettes beyond the gate.
    for k in range(28):
        x,z=rng.uniform(-7.1,7.1),-rng.uniform(10,18)
        h=rng.uniform(.35,1.19)
        m.box(x,h/2,z,.54,h,.22,18)
        m.cone((x,h,z-.11),(x,h,z+.11),.27,.27,18,.86,12)
        if k%3==0:
            m.box(x,h+.48,z,.069,.69,.087,16)
            m.box(x,h+.61,z,.434,.085,.089,16)
    for x in (-3.26,3.86):
        m.cone((x,0,-12),(x-.28,4.38,-12),.29,.02,16)
        for k in range(11):
            a=(x-.21,rng.uniform(1.3,3.4),-12)
            b=(x+rng.uniform(-1.9,1.73),a[1]+rng.uniform(.3,1.21),-12.3)
            m.cone(a,b,.059,.024,16)
            m.cone(b,(b[0]+.23,b[1]+.62,-12.6),.031,.001,16)
    m.write(out,'hall')
    railing.write(out,'railing')
    trim.write(out,'gallery')
    iron.write(out,'gate')
    web.write(out,'webs')
    glass.write(out,'flames')
    for side in (-1,1):
        group=Mesh()
        for x,z,r in [(4.39,-4.31,.43),(3.84,-4.08,.317),(2.83,-5.41,.336),
                      (5.58,1.32,.43),(3.31,5.66,.37),(4.29,5.31,.51)]:
            pumpkin(group,x*side,r*.758,z,r,side*.457+(pi if z>0 else 0))
            shine(halo,x*side,r*.66,z+(.49 if z<0 else -.51),.735)
        group.write(out,'gourds' if side<0 else 'lanterns')
    m=Mesh()
    pumpkin(m,0,0,0,.372,0)
    m.write(out,'pumpkin')
    m=Mesh()
    for i in range(11):
        m.place(turn=i*TAU/11)
        m.face([(-.046,.22,.52),(0,.17+.74*rng.random(),.81),(.07,.23,.55),(0,0,.38)],6 if i%2 else 23)
    m.write(out,'cinders')


def dust(out,doll):
    m=Mesh()
    rng=RNG(84)
    for _ in range(68):
        a=rng.uniform(-pi,pi)
        r=rng.uniform(4.05,5.87)
        m.place(r*sin(a),rng.uniform(-1.56,2.49),-r*cos(a),a)
        star(m,0,0,0,rng.uniform(.006,.021),int(rng.choice([13,14,31] if doll else [5,6,23])))
    m.write(out,'glitter' if doll else 'embers')


if __name__=='__main__':
    sys.path.insert(0,str(SKILL/'tools/mdf'))
    import reme_import
    reme_import.load()
    stage.file=importlib.import_module('reme.modules.mesh.file_re_mesh')
    stage.parsed=importlib.import_module('reme.modules.mesh.re_mesh_parse')
    for theme,build in [('Dollhouse',dollhouse),('Castle',castle)]:
        out=ART/theme
        out.mkdir(exist_ok=True)
        foundation(out)
        wall,halo=Mesh(),Mesh()
        build(out,halo,wall)
        wall.write(out,'wall')
        material(out,'Pigment','wall','wall_em')
        doll=theme=='Dollhouse'
        name='aura' if doll else 'halo'
        halo.write(out,name,'Warmth')
        material(out,'Warmth',name,'blue_em' if doll else 'fire_em')
        dust(out,doll)
        if '--maps' in sys.argv:
            folder=ROOT/'output'/theme
            folder.mkdir(exist_ok=True)
            maps(folder,doll)
