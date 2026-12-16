"""Build the Nocturne set. Pack floor.png and sky.png as the matching
*_em.tex using EasyTexture MHWS ALBD, 30% black overlay, BC7 sRGB, no mips.
Pack glass.png with metal.png as glass_albd (no overlay) and rough.png in
the Roughness slot of glass_nrro (other slots at MHWS defaults), no mips.
Pass the extracted it5510_0008_0.mdf2.45 as the second argument for the
transparent layout. Pack sweep.png and ripple.png as ALBD with no overlay,
and their *_alpha.png in ATOS.R, BC7 linear, no mips.
"""
import importlib
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'natives/STM/Art/WildsDanceStudio/Nocturne'
SKILL=Path.home()/'.codex/skills/re-engine-modding'
TAU=math.tau


def glow(x,width):
    return np.exp(-(x/width)**2)


def add(rgb,weight,color):
    for channel,c in enumerate(color):
        rgb[...,channel]+=weight*c


def save(rgb,path):
    Image.fromarray(np.clip(rgb+.5,0,255).astype('uint8')).save(path)


def sky(path):
    h,w=1024,4096
    rng=np.random.default_rng(704)
    x=((np.arange(w,dtype='f')+.5)/w-.5)*math.pi*21
    y=(1-(np.arange(h,dtype='f')[:,None]+.5)/h)*16.5
    a=x/21
    rgb=np.full((h,w,3),(3,4,14),dtype='f')
    add(rgb,glow(y-2,5),(8,10,29))
    # Long folds of light in the sky behind the physical tiers.
    folds=4.1+1.65*np.sin(4*a+.7)+.72*np.sin(10*a+2)
    lace=np.sin(8*a+np.sin(14*a))*.42+np.sin(22*a)*.15
    v=y-folds-lace
    ridges=.7+.14*np.cos(96*a+v*.5)+.1*np.sin(272*a+v)+.05*np.cos(556*a)
    blue=.5+.5*np.cos(6*a+.4)
    add(rgb,ridges*(glow(v,1.7)+.38*glow(v,4))*(1-blue),(77,8,118))
    add(rgb,ridges*(glow(v,1.3)+.45*glow(v,3.6))*blue,(1,62,108))
    add(rgb,glow(v-.28, .13)*(.52+.45*np.sin(10*a)),(18,36,42))
    add(rgb,glow(y-.1,1.5),(32,9,49))
    # Soft cones from the footlights. Leave a dark lane on the camera axis.
    t=(x+math.pi*21/8)%(math.pi*21/4)-math.pi*21/8
    for sign,c in [(-1,(8,86,154)),(1,(140,21,105))]:
        for slope in (.32,.68):
            dx=t-sign*(5.55-slope*y)
            power=glow(y,6.1)*(glow(dx,.105+y*.103)+.23*glow(dx,.51+y*.2))
            add(rgb,power,c)
        add(rgb,glow(t-sign*5.55,.44)*glow(y,.7),(169,186,255))
    # Soft dust lanes dissolve into the aurora. The foreground points orbit
    # on a separate, tilted mesh so the core stays fixed in the cloud.
    dx,dy=x+6.8,y-4.75
    major=.94*dx+.342*dy
    minor=(-.342*dx+.94*dy)*1.9
    r=np.hypot(major,minor)
    twist=np.arctan2(minor,major)+2.65*np.log1p(r)
    grains=rng.random((h,w),dtype='f')
    dust=.6+.2*np.sin(9*major+3*np.sin(6*minor))+.16*np.cos(15*minor-4*major)+.4*grains
    arms=glow(np.sin(twist+.13*dust),.24+.035*r)*glow(r,3.4)
    add(rgb,glow(r,3.9)*dust,(12,13,47))
    add(rgb,arms*dust,(42,64,104))
    add(rgb,glow(np.sin(twist-.19),.12)*glow(r,3.7),(35,15,49))
    add(rgb,glow(r,1.03),(34,49,74))
    add(rgb,glow(r,.28),(37,52,65))
    add(rgb,(grains>.965)*arms,(64,88,114))
    add(rgb,glow(major,1.4)*glow(minor,.023),(49,88,109))
    # Stars have a soft halo and occasional four-point diffraction spikes.
    for i in range(4300):
        u,v=rng.integers(24,w-24),rng.integers(24,h-24)
        size=rng.random()**5
        n=23 if i<70 else 5
        yy,xx=np.ogrid[-n:n+1,-n:n+1]
        p=glow(np.hypot(xx,yy),.56+1.16*size)
        if i<70:
            p+=.53*(glow(xx,.89)*glow(yy,10)+glow(yy,.89)*glow(xx,7))+.32*glow(np.hypot(xx,yy),7)
        c=(255,210,148) if i%4==0 else (161,209,255)
        add(rgb[v-n:v+n+1,u-n:u+n+1],p*(.38+.74*size),c)
    rgb[-1]=rgb[-2]
    rgb[:4]=(3,4,14)
    save(rgb,path)


def floor_radius():
    u=(np.arange(2048,dtype='f')+.5)/2048
    return u,np.where(u<.65, (u-.05)*15, 9+(u-.65)*12/.34)


def glass(path):
    # Keep the centre and the moving bass ring alike, then soften the distant footlights.
    u,r=floor_radius()
    fade=np.clip((r-4)/9,0,1)
    fade=fade*fade*(3-2*fade)
    tint=(1-fade[:,None])*[152,161,189]+fade[:,None]*[94,110,136]
    rough=20+16*fade+26*np.clip((r-13)/8,0,1)
    # Only the ring samples the deck UVs in Electric. All other lights
    # sample the swatches at the right edge and retain their matte finish.
    tint[-16:]=0
    rough[-16:]=180
    save(np.tile(tint,(8,1,1)),path/'glass.png')
    save(np.tile(rough,(8,1)),path/'rough.png')
    Image.new('L',(len(u),8),0).save(path/'metal.png')


def floor(path):
    h,w=2048,2048
    angle=TAU*(np.arange(h,dtype='f')[:,None]+.5)/h
    u,r=floor_radius()
    rgb=np.full((h,w,3),(13,19,41),dtype='f')
    # Preserve the original atlas padding below the deck's first UV at .05.
    add(rgb,1-glow(np.maximum(0,.041-u),.021),(-10,-14,-24))
    add(rgb,glow(np.maximum(r,0),1.8)*(1-glow(u,.021)),(9,12,24))
    a=angle
    # Brushed dark glass. The reflected lights become longer at grazing angles.
    fade=np.clip((r-1.1)/3,0,1)*np.clip((19-r)/5,0,1)
    grain=.84+.09*np.sin(r*115+np.sin(a*9))+.07*np.cos(r*265+a*4)
    for sign,c in [(-1,(1,68,123)),(1,(80,12,85))]:
        theta=a+sign*.26+.01*np.sin(r*36+a*8)
        flare=(.5+.5*np.cos(8*theta))**14
        add(rgb,(.16+flare)*grain*fade*(.25+.75*glow(r-10,6)),c)
        add(rgb,fade*glow(r-14,2.3)*(.5+.5*np.cos(32*theta))**10,c)
    seam=(.5+.5*np.cos(24*a))**220
    add(rgb,seam*fade,(8,14,24))
    # Blue-violet circular inlays, paired with a warm hairline and dial ticks.
    for at in (2.15,5.7,10.4,14.72):
        edge=np.abs(r-at)
        c=.5+.5*np.cos(4*a-.8)
        profile=glow(edge,.021)*1.8+.66*glow(edge,.078)+.38*glow(edge,.29)
        add(rgb,profile*c,(19,110,179))
        add(rgb,profile*(1-c),(101,38,165))
        add(rgb,glow(edge-.14,.012),(96,80,70))
        add(rgb,glow(r-at-.25,.05)*(.5+.5*np.cos(128*a))**10,(88,104,152))
        add(rgb,glow(r-at-.25,.115)*(.5+.5*np.cos(16*a))**145,(193,153,106))
    for at in (1.6,3.6,7.9,12.3):
        add(rgb,glow(r-at,.012), (12,29,44))
    # Swatches for the animated three-dimensional light strips.
    colors=[(52,192,255),(118,104,255),(237,70,183),(255,198,119),(178,229,255)]
    for j,c in enumerate(colors):
        rgb[j*64:(j+1)*64,-17:]=c
    save(rgb,path)


def build(parsed):
    mesh=parsed.ParsedREMesh()
    mesh.bufferHasPosition=mesh.bufferHasNorTan=mesh.bufferHasUV=True
    mesh.boundingBox.min.x=mesh.boundingBox.min.z=-21
    mesh.boundingBox.min.y=0
    mesh.boundingBox.max.x=mesh.boundingBox.max.z=21
    mesh.boundingBox.max.y=22
    mesh.boundingSphere.r=31
    lod,group=parsed.LODLevel(),parsed.VisconGroup()
    lod.visconGroupList.append(group)
    mesh.mainMeshLODList.append(lod)
    def part(name):
        m=parsed.SubMesh()
        m.materialIndex=m.subMeshIndex=len(mesh.materialNameList)
        mesh.materialNameList.append(name)
        group.subMeshList.append(m)
        m.vertexPosList,m.uvList,m.normalList,m.tangentList,m.faceList=[],[],[],[],[]
        m.uv2List=m.colorList=None
        return m
    deck=part('Nocturne')
    lights=[part(f'Pulse{i}') for i in range(8)]

    def vertex(m,a,r,y,u,v,level=False):
        x,z=math.sin(a),-math.cos(a)
        m.vertexPosList.append((x*r,y,z*r))
        m.normalList.append((0,1,0) if level else (-x,0,-z))
        m.tangentList.append((round(-127*z),0,round(127*x),127))
        m.uvList.append((u,1-v))

    def quad(m):
        i=len(m.vertexPosList)-4
        m.faceList.extend(((i,i+3,i+1),(i,i+2,i+3)))

    # Raise the luminous inlays above the moving contact disks. A large
    # monster's disk can otherwise erase a whole segment of the dial.
    radii=[0,1.75,1.91,2.5,2.7,5.3,5.48,6.05,6.25,9,21]
    def deck_vertex(j,r,outer):
        u=.05+r/15 if r<=9 else .65+(r-9)*.34/12
        # The innermost illuminated band is now a separate moving annulus.
        if 1.75<=r<=2.5:u=.05+(1.68 if outer<=2.5 else 2.7)/15
        height=.007 if r in (5.48,6.05) else 0
        vertex(deck,TAU*j/n,r,height,u,j/n,True)

    n=256
    for i in range(n):
        for ri,ro in zip(radii,radii[1:]):
            for j in (i,i+1):
                if ri:deck_vertex(j,ri,ro)
                deck_vertex(j,ro,ro)
            if ri:
                quad(deck)
            else:
                deck_vertex(i,0,ro)
                k=len(deck.vertexPosList)
                deck.faceList.append((k-1,k-2,k-3))

    # Stationary deck inlays and footlights share eight light banks.
    def strip(bank,c,points):
        m=lights[bank%8]
        for a,r,y in points:
            vertex(m,a,r,y,.996,(c+.5)/32)
        quad(m)

    for i in range(192):
        a,b=i*TAU/192,(i+1)*TAU/192
        for ring,r in enumerate((5.765,10.49,14.84),1):
            if i%12 in (0,11):continue
            width=.011+.005*ring
            strip(i//3+ring*2,(0,1,2,1)[i//12%4],[(t,s,.01) for t in (a,b) for s in (r-width,r+width)])
        if i%3==0:
            h=.32+1.58*(.5-.5*math.cos(8*a))**2+.22*math.sin(37*a)
            for r,side,c in ((16.2,0,4),(16.5,.018,1)):
                strip(i//3,c,[(a+side+t,r,y) for t in (-.0022,.0022) for y in (.05,h)])
            strip(i//3,3,[(a+t,16.2,y) for t in (-.002,.002) for y in (h+.09,h+.22)])
        strip(i//3,0 if i%12<6 else 1,[(t,15.85,y) for t in (a+.002,b-.002) for y in (.03,.084)])
    return mesh


def effects(parsed,kind):
    """Build a separately animated assembly in stage coordinates."""
    mesh=parsed.ParsedREMesh()
    mesh.bufferHasPosition=mesh.bufferHasNorTan=mesh.bufferHasUV=True
    lod,group,m=parsed.LODLevel(),parsed.VisconGroup(),parsed.SubMesh()
    mesh.mainMeshLODList.append(lod)
    lod.visconGroupList.append(group)
    group.subMeshList.append(m)
    mesh.materialNameList.append('Firmament' if kind=='vault' else 'Electric')
    m.materialIndex=m.subMeshIndex=0
    m.vertexPosList,m.uvList,m.normalList,m.tangentList,m.faceList=[],[],[],[],[]
    m.uv2List=m.colorList=None

    def ribbon(points,color):
        first=len(m.vertexPosList)
        for angle,r,y in points:
            x,z=math.sin(angle),-math.cos(angle)
            if kind=='galaxy':
                m.vertexPosList.append((r*x,r*z,y))
                m.normalList.append((0,0,1))
            else:
                m.vertexPosList.append((r*x,y,r*z))
                m.normalList.append((0,1,0) if kind in ('orbit','halo','flow') else (-x,0,-z))
            m.tangentList.append((round(-127*z),0,round(127*x),127))
            if kind=='vault':
                m.uvList.append((color[len(m.uvList)-first],.0005 if not y else .9995))
            elif color is None:
                m.uvList.append((.05+r/15,1-angle/TAU))
            else:
                m.uvList.append((.996,1-(color+.5)/32))
        m.faceList.extend(((first,first+3,first+1),(first,first+2,first+3)))

    def glint(a,r,y,s,c):
        # Four-point sparkle, with a long vertical ray.
        for w,h in ((s/r,.18*s),(.16*s/r,1.55*s)):
            ribbon([(a-w,r,y),(a,r,y+h),(a,r,y-h),(a+w,r,y)],c)

    if kind=='vault':
        n=256
        for i in range(n):
            s=(i+n//4)%(n//2)*2/n
            a,b=TAU*i/n,TAU*(i+1)/n
            ribbon([(t,21,y) for t in (a,b) for y in (0,16.5)],(s,s,s+2/n,s+2/n))
            k=len(m.vertexPosList)
            m.vertexPosList.extend(((0,22,0),m.vertexPosList[k-3],m.vertexPosList[k-1]))
            m.normalList.extend([(0,-1,0)]*3)
            m.tangentList.extend([(127,0,0,127)]*3)
            m.uvList.extend([(.5,.9995)]*3)
            m.faceList.append((k,k+1,k+2))
    elif kind=='stars':
        rng=np.random.default_rng(473)
        for i in range(490):
            a=rng.uniform(0,TAU)
            y=rng.uniform(1.3,13.3)
            s=.019+.054*rng.random()**3
            if i%6==0:s*=2.4
            glint(a,20,y,s,(0,4,3,4,1,4)[i%6])
    elif kind=='meteor':
        for i in range(3):
            a=TAU*i/3
            glint(a,19,0,.15,4)
            for j in range(16):
                ribbon([(a+.012*t,19,.072*t+k*(1-.057*t)) for t in (j,j+1) for k in (-.024,.024)],
                       4 if j<3 else 0 if j<9 else 1)
    elif kind=='galaxy':
        rng=np.random.default_rng(127)
        for i in range(430):
            r=rng.uniform(.15,2.85)
            a=(i%2)*math.pi-2.65*math.log1p(r)+rng.normal(0,.11+.044*r)
            z=rng.normal(0,.048)
            s=.012+.038*rng.random()**4
            ribbon([(a-s/r,r,z),(a,r+s,z),(a,r-s,z),(a+s/r,r,z)],(0,1,4,4)[i%4])
    elif kind in ('wave','rose'):
        blue=kind=='wave'
        radius=16.6 if blue else 17.6
        def crest(t):
            return (.94 if blue else -.94)*math.cos(8*t)+.43*math.sin(4*t)
        for i in range(320):
            a,b=i*TAU/320,(i+1)*TAU/320
            ribbon([(t,radius,crest(t)+s) for t in (a,b) for s in (-.032,.032)],0 if blue else 2)
            if i%20==0:glint(a,radius-.04,crest(a),.09,4)
    elif kind=='pendant':
        for i in range(24):
            a=(i+.25)*TAU/24
            if abs(math.sin(a+6.8/21-TAU/96))<.235:continue
            r=16.1+.65*math.sin(17*a)
            y=3.9+1.45*math.cos(4*a)+.45*math.sin(13*a)
            ribbon([(a+t,r,h) for t in (-.00034,.00034) for h in (y+.18,11)],1)
            ribbon([(a-.005,r,y),(a,r,y+.23),(a,r,y-.23),(a+.005,r,y)],3)
    elif kind=='halo':
        # Tapered heads and broken tails over the stationary circular tracks.
        for i in range(5):
            a=i*TAU/5
            for j in range(32):
                if j in (5,9):continue
                ribbon([(a+.023*t,5.7+k*(.16+.84*t/32),.019)
                        for t in (j,j+1) for k in (-.052,.052)],4 if j>=28 else (0,1,2,0,1)[i])
            ribbon([(a+.703,5.7,.02),(a+.758,5.85,.02),(a+.758,5.55,.02),(a+.82,5.7,.02)],4)
    elif kind=='flow':
        for i in range(12):
            a=TAU*i/12
            for j,(r0,r1) in enumerate(((8.42,8.7),(8.84,9.25),(9.35,9.91),(9.91,10))):
                ribbon([(a+s,r,.023) for r in (r0,r1) for s in (-.003,.003)],
                       4 if j==3 else (2,0,1)[i%3])
    elif kind=='orbit':
        for i in range(192):
            a,b=i*TAU/192,(i+1)*TAU/192
            ribbon([(t,r,.012) for t in (a,b) for r in (1.82,2.52)],None)
            if i%24<15:
                ribbon([(t,r,.016) for t in (a,b) for r in (1.744,1.78)],(0,2,1,4)[i//24%4])
    elif kind=='meter':
        # Each copy is offset by a single pitch. The two crowns share a
        # frequency band, with a short inner bar and a tall distant column.
        for i in range(12):
            a=i*TAU/12
            for r,h in ((2.66,.235),(14.63,2.35)):
                c=(0,1,2,1)[i%4]
                for bottom,top,color in ((0,.61,c),(.66,.83,c),(.9,1,4)):
                    ribbon([(t,r,h*y) for t in (a-.017,a+.017) for y in (bottom,top)],color)
    elif kind=='ripple':
        m.vertexPosList=[(-1,0,-1),(-1,0,1),(1,0,-1),(1,0,1)]
        m.normalList=[(0,1,0)]*4
        m.tangentList=[(127,0,0,127)]*4
        m.uvList=[(0,1),(0,0),(1,1),(1,0)]
        m.faceList=[(0,1,2),(2,1,3)]
    elif kind=='sweep':
        # One local fan. Tilt and spread around its foot, behind the meters.
        for j,h in enumerate((8.2,10.4,8.2)):
            for side in (-1,1):
                u=(j+.5+.498*side)/3
                for t in (0,1):
                    x=(j-1)*2.15*t+side*(.17+1.06*t)
                    m.vertexPosList.append((x,h*t,.008*j))
                    m.normalList.append((0,0,1))
                    m.tangentList.append((127,0,0,127))
                    m.uvList.append((u,.999 if t else .001))
            k=j*4
            m.faceList.extend(((k,k+2,k+3),(k,k+3,k+1)))
    xyz=np.asarray(m.vertexPosList)
    for axis,lo,hi in zip('xyz',xyz.min(0),xyz.max(0)):
        setattr(mesh.boundingBox.min,axis,float(lo)-.005)
        setattr(mesh.boundingBox.max,axis,float(hi)+.005)
    mesh.boundingSphere.r=float(np.linalg.norm(xyz,axis=1).max())+.01
    return mesh


def beams(path,template):
    # A narrow, luminous spine inside a diffused shaft. Fade to transparent
    # before reaching the end of the quad so the stars stay visible.
    x=(np.arange(256)+.5)/128-1
    t=1-(np.arange(512)[:,None]+.5)/512
    width=.12+.08*t
    fog=.35*glow(x,.48)+.53*glow(x,width)+.12*glow(x,.047)
    fade=(1-t**1.45)**2*np.minimum(1,t*32)
    alpha=255*fog*fade
    save(np.tile(alpha,(1,3)),path/'sweep_alpha.png')
    hot=glow(x,.18)*glow(t,.19)
    rgb=[c+(255-np.array(c))*hot[...,None] for c in ((52,182,255),(144,126,255),(255,66,174))]
    save(np.concatenate(rgb,axis=1),path/'sweep.png')
    transparent(template,'sweep',[-3.4,0,0,0],[3.4,10.4,.016,0])


def ripple(path,template):
    # A cool leading wave, broken violet echo and a fine spray of points.
    x=(np.arange(512,dtype='f')+.5)/256-1
    y=x[:,None]
    r=np.hypot(x,y)
    a=np.arctan2(y,x)
    crest=.70+.008*np.sin(6*a)+.004*np.sin(13*a)
    shimmer=.5+.5*np.cos(3*a+np.sin(7*a))
    wave=glow(r-crest,.014)+.3*glow(r-crest,.058)
    echo=glow(r-.52-.016*np.sin(5*a),.012)*(.1+.56*shimmer**2)
    echo+=glow(r-.78,.008)*(.4*(1-shimmer)**3)
    alpha=wave*(.46+.48*shimmer)+echo+.17*glow(r,.33)
    rgb=np.empty((*r.shape,3),dtype='f')
    blend=(.5+.5*np.sin(2*a+4*r))[...,None]
    rgb[:]=[49,205,255]+blend*[142,-126,0]
    rgb+=(glow(r-crest,.009)*shimmer)[...,None]*[134,110,30]
    rng=np.random.default_rng(477)
    for i in range(46):
        turn=rng.uniform(0,TAU)
        radius=rng.uniform(.58,.94)
        u,v=round(256+256*radius*math.cos(turn)),round(256+256*radius*math.sin(turn))
        sy,sx=np.ogrid[-10:11,-10:11]
        point=glow(np.hypot(sx,sy),rng.uniform(.9,2.25))
        if i%6==0:
            point+=.68*(glow(sx,1)*glow(sy,5)+glow(sx,6)*glow(sy,1))
        patch=np.s_[v-10:v+11,u-10:u+11]
        alpha[patch]+=point
        rgb[patch]+=point[...,None]*[166,155,73]
    save(rgb,path/'ripple.png')
    save(255*alpha,path/'ripple_alpha.png')
    transparent(template,'ripple',[-1,-.005,-1,0],[1,.005,1,0])


def transparent(template,name,low,high):
    from mdf_clone import Preset
    mdf=Preset(template,1)
    mat=mdf.add('Electric')
    assert mat.master.endswith('/Base_ATOS_Emit_VFX_ExpTransparent.mmtr')
    mat.flags[0]|=5
    mat.props.update(ColorParam=[0,0,0,.05],RoughnessParam=[1.4],SSSParam=[0],
                     UseCounterExposureEmit=[1],CounterExposureEmit_Blend=[1],Emissive_Intensity=[13],
                     BB_Min=low,BB_Max=high)
    paths={'BaseDielectricMap':'systems/rendering/NullBlack.tex',
           'NormalRoughnessOcclusionMap':'Art/WildsDanceStudio/WhiteStudio/nrro180.tex',
           'AlphaTranslucentOcclusionSSSMap':f'Art/WildsDanceStudio/Nocturne/{name}_atos.tex',
           'EmissiveMap':f'Art/WildsDanceStudio/Nocturne/{name}_em.tex'}
    for texture in mat.textures:
        if texture[0] in paths:texture[1]=paths[texture[0]]
    mdf.write(OUT/(name+'.mdf2.45'))


def write_material(names,file,out=OUT):
    from mdf_clone import Preset
    mdf=Preset(SKILL/'assets/materials/self-luminous.mdf2.45')
    for name in names:
        mat=mdf.add(name)
        mat.flags[0]|=5
        power=1.4 if name=='Firmament' else 1.0
        mat.props.update(UseDetail=[0],Use_VertexColor_Offset=[0],Emissive_Power=[power],CounterExposureEmit_Blend=[1])
        paths={'EmissiveMap':out.name+'/'+('sky' if name=='Firmament' else 'floor')+'_em',
               'NormalRoughnessOcclusionMap':'WhiteStudio/nrro180',
               'AlphaTranslucentOcclusionSSSMap':'WhiteStudio/atos'}
        if name in ('Nocturne','Electric'):
            mat.props.update(ColorParam=[1,1,1,1],MetalParam=[1],RoughnessParam=[.8],
                             Film_Blend=[0],OcclusionParam=[1],AO_to_Cavity=[0])
            paths.update(BaseDielectricMap='Nocturne/glass_albd',NormalRoughnessOcclusionMap='Nocturne/glass_nrro')
        for texture in mat.textures:
            if texture[0] in paths:
                texture[1]='Art/WildsDanceStudio/'+paths[texture[0]]+'.tex'
    mdf.write(out/file)


if __name__=='__main__':
    sys.path.insert(0,str(SKILL/'tools/mdf'))
    import reme_import
    reme_import.load()
    file=importlib.import_module('reme.modules.mesh.file_re_mesh')
    parsed=importlib.import_module('reme.modules.mesh.re_mesh_parse')
    OUT.mkdir(parents=True,exist_ok=True)
    mesh=build(parsed)
    file.writeREMesh(file.ParsedREMeshToREMesh(mesh,241111606),str(OUT/'deck.mesh.241111606'))
    write_material(mesh.materialNameList,'deck.mdf2.45')
    for kind in ('orbit','meter','sweep','vault','stars','meteor','galaxy','wave','rose','pendant','halo','flow','ripple'):
        part=effects(parsed,kind)
        file.writeREMesh(file.ParsedREMeshToREMesh(part,241111606),str(OUT/(kind+'.mesh.241111606')))
    write_material(['Electric'],'electric.mdf2.45')
    write_material(['Firmament'],'vault.mdf2.45')
    beams(Path(sys.argv[1]),Path(sys.argv[2]))
    ripple(Path(sys.argv[1]),Path(sys.argv[2]))
    glass(Path(sys.argv[1]))
    floor(Path(sys.argv[1])/'floor.png')
    sky(Path(sys.argv[1])/'sky.png')
