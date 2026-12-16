"""Original scenery for Wilds. Run python -m tools.build_stages <texture folder>.
Pack floor_em, sky_em, lake_em, washi_em, bark_em and colors as MHWS ALBD, 30% black, no mips. Each set and
Shared use colors. Pack stone, cedar and alloy as ALBD with metal.png, no overlay.
Use linear NRRO with polish, cedar_rough, hull_rough and alloy_rough in the roughness slot.
For Veranda set export sizes to floor_em 1024x1024, sky_em 2048x512, lake_em 512x1024,
bark_em 256x512, washi_em 512x256 and both cedar maps 512x512.
Pack hull_em, black and fire as emissive maps. ATOS alpha sources are soft and
opacity for the contact and trace materials respectively (BC7 linear).
All geometry uses metres, positive Y up, and the default lens looks down -Z.
"""
import importlib
import math
from math import cos,sin,pi,hypot
from pathlib import Path
import struct
import sys

import numpy as np
from tools.build_nocturne import SKILL,ROOT,glow,save

ART=ROOT/'natives/STM/Art/WildsDanceStudio/Scenes'
SETS=('Veranda','Festival','Dock')
FLOATS=[(-3.65,-6.4),(-3.05,-6.93),(-1.73,-9.43),(-2.04,-10.26),(.56,-12.31),
        (2.28,-7.13),(3.1,-7.66),(4.02,-5.87),(6.52,-2.65),(7.09,-2.25),(8.23,.82),
        (-6.68,-2.03),(-8.4,-.67),(-6.86,3.87),(1.13,6.67),(1.88,7.09),(-2.67,6.82)]
RNG=np.random.default_rng
TAU=math.tau


def floor_plane():
    # CLSP v3, one unbound +Y plane. Include local outfit masks (A) as
    # well as the game's ground bit (B), so custom skirts can contact it.
    unbound=0x81F16F39
    return struct.pack('<4sIQ8I3f68x',b'CLSP',1,16,4,unbound,unbound,0,0xffffffff,2048,0,0,0,1,0)


def noise(h,w,rows,cols,seed):
    """Periodic value noise. The last longitude wraps into the first."""
    grid=RNG(seed).uniform(-1,1,(rows+1,cols)).astype('f')
    x=np.arange(w,dtype='f')*(cols/w)
    ix=x.astype(int)
    t=x-ix
    hgrid=grid[:,ix]+(grid[:,(ix+1)%cols]-grid[:,ix])*(t*t*(3-2*t))
    y=np.arange(h,dtype='f')*(rows/h)
    iy=y.astype(int)
    v=(y-iy)[:,None]
    return (hgrid[iy]+(hgrid[iy+1]-hgrid[iy])*(v*v*(3-2*v))).astype('f')


def mist(h,w,rows,cols,seed,layers=6):
    return sum(noise(h,w,rows<<i,cols<<i,seed+i)*.54**i for i in range(layers))


def sat(x):
    return np.clip(x,0,1)


def mix(a,b,w):
    a=np.asarray(a,dtype='f')
    return a+(np.asarray(b,dtype='f')-a)*w[...,None]


def grain(rgb,amount=4):
    h,w,_=rgb.shape
    return rgb+amount*(RNG(24).random((h,w,1),dtype='f')-.5)


def backdrop(theme,out):
    # Longitude = 0 at the centre of the original wide shot.
    w,h=4096,1024
    a=((np.arange(w,dtype='f')+.5)/w-.5)*TAU
    y=((1-(np.arange(h,dtype='f')[:,None]+.5)/h)*.85-.025)
    fog=mist(h,w,12,6,311)
    if theme=='Dock':
        x=np.sin(a)
        # The limb exceeds the width of the shot. Clouds, oceans, cities and
        # the terminator follow its curvature rather than the deck.
        v=y-.163-.333*x+.335*(1-np.cos(a))
        earth=sat(.5-v*920)
        mass=mist(h,w,7,28,70)
        cloud=mist(h,w,18,26,23,7)
        night=sat(.26+1.85*x+.17*fog)
        heat=glow(x+.12,.37)
        sea=mix((4,18,51),(25,115,189),sat(.86-.65*night+v))
        land=mix((16,38,65),(50,121,129),sat(.74-.76*night+fog*.29))
        globe=mix(sea,land,sat((mass+.03*cloud)*26))
        lights=sat(1-abs(mass-.08)*9)*sat(fog*2+.15)*night
        globe+=lights[...,None]*RNG(25).random((h,w,1),dtype='f')**7*[255,179,69]
        wisps=sat((cloud-.06+.38*mass)*2.7)*(.67+.19*fog)
        globe=mix(globe,mix((22,57,101),(186,228,245),1-night),wisps)
        globe*=sat(.82-1.25*(-v))[...,None]
        sky=mix((1,2,10),(14,21,55),glow(v,.27)*(.78+.27*cloud))
        rng=RNG(129)
        for n in range(6700):
            u,b=rng.integers(8,w-8),rng.integers(8,h-8)
            t,s=np.ogrid[-6:7,-6:7]
            dust=glow(np.hypot(s,t),.35+rng.random()**5*.63)
            if n%31==0:dust+=.4*glow(t,.45)*glow(s,5)+.4*glow(s,.45)*glow(t,5)
            sky[b-6:b+7,u-6:u+7]+=dust[...,None]*[166,193,255]
        rgb=mix(sky,globe,earth)
        rgb+=(glow(v,.055)*(.63+heat*.54))[...,None]*[15,91,167]
        rgb+=glow(v,.0065)[...,None]*[75,160,232]
        rgb+=glow(v,.0013)[...,None]*[96,168,179]
        flare=glow(x-.52,.023)*glow(v,.02)
        rgb+=(flare*2+glow(x-.52,.148)*glow(v,.082)+glow(y-.288,.002)*glow(x-.52,.42))[...,None]*[249,157,60]
        rgb=mix(rgb,(1,2,9),sat((y-.69)/.12))
    else:
        # Blue hour over the lake. Moonlight opens a gap in the ridge line.
        az=a-.246
        d=np.hypot(az,y-.194)
        rgb=mix((3,6,30),(37,65,120),glow(y-.045,.32)+.043*fog)
        rgb+=glow(y-.046,.13)[...,None]*[47,43,54]
        rgb+=(glow(az,.74)*glow(y-.083,.134))[...,None]*[41,19,27]
        cloud=mist(h,w,42,7,192,6)
        veil=sat((cloud+.34*fog-.13)*1.65)*glow(y-.2,.2)
        rgb=mix(rgb,(94,83,147),veil*.38)
        rng=RNG(525)
        for k in range(2650):
            u,b=rng.integers(7,w-7),rng.integers(7,h-170)
            t,s=np.ogrid[-5:6,-5:6]
            star=glow(np.hypot(s,t),.46+rng.random()**6*.78)
            if k%39==0:star+=.32*(glow(t,.51)*glow(s,3)+glow(s,.47)*glow(t,4))
            rgb[b-5:b+6,u-5:u+6]+=star[...,None]*[126,159,183]
        rgb+=glow(d,.19)[...,None]*[33,51,64]+glow(d,.089)[...,None]*[42,49,58]
        moon=mist(h,w,97,396,456,3)
        rgb=mix(rgb,(.86+.061*moon+.047*fog)[...,None]*[255,237,213],sat((.065-d)*1000))
        rgb=mix(rgb,(113,120,164),sat((cloud-.29)*1.41)*glow(y-.158,.064)*.66)
        for k in range(5):
            rng=RNG(90+k)
            ridge=sum(np.sin(i*a+rng.uniform(0,TAU))/(i+6)**1.3 for i in range(1,123))
            line=.143-.026*k+ridge*.135-.057*glow(az,.37)
            brush=mist(h,w,5,140,48+k,4)
            haze=glow(y-.008,.055)*(.57+.16*fog+.09*cloud)
            ink=mix((61-k*13,63-9*k,116-15*k),(120,133,171),haze)
            rgb=mix(rgb,ink,sat((line-y)*670+brush*2.07))
        rgb=mix(rgb,(14,31,65),sat((.014-y)*36))
        rgb=mix(rgb,(3,6,30),sat((y-.6)*5))

    save(grain(rgb),out/'sky_em.png')


def timber(out):
    h=w=2048
    x=(np.arange(w,dtype='f')+.5)/w*14-7
    z=(np.arange(h,dtype='f')[:,None]+.5)/h*14-7
    cells=(z+7)*3
    row=np.floor(cells).astype(int)
    rng=RNG(121)
    wood=mist(h,w,155,4,61)
    vein=(z+.024*wood+.004*np.sin(6*x+z*7))*160
    grain0=.76+.096*wood+.04*np.sin(vein)+.024*np.sin(vein*2.86)
    grain0+=rng.uniform(-.11,.11,44).astype('f')[row]
    seam=np.abs((cells+.5)%1-.5)
    joint=(x+rng.uniform(-3,3,44).astype('f')[row]+2.1)%4.2
    nail=glow(abs(seam-.11),.026)*glow(abs(joint-.047),.014)
    grain0*=1-.47*glow(seam,.017)-.14*glow(seam,.054)-.9*nail-.37*glow(joint,.009)
    grain0+=.102*glow(seam-.034,.014)
    # Satin cedar. Keep grazing reflections broken along the grain.
    fibre=mist(h,w,480,13,412,3)
    grain0+=.047*fibre
    # Cool lacquered boards, a sliver of silver and scattered gilt blossoms.
    wind=mist(h,w,48,22,511,4)
    shade=mist(h,w,11,11,331,6)
    u=x+.24*z-.68+.021*fibre
    light=glow(u,2.4)*glow(z+1.7,4.8)
    shadow=sat((shade+.26*wind+.15)*1.6)*glow(x+3,3.6)*glow(z+2,3.7)
    rgb=mix((19,12,34),(69,73,113),light*(1-.8*shadow))
    rgb+=glow(u,.53)[...,None]*glow(z+2.8,2.33)[...,None]*[18,25,35]
    rgb+=(glow(x+3.15,2.2)*glow(z+2,2.7)*(1-shadow))[...,None]*[57,15,34]
    for a,b in [(-4.42,-3.48),(4.62,-3.25),(-4.94,1.25),(4.94,1.93)]:
        dx=x-a+.04*wood+.016*fibre
        pool=glow(dx,.51)*glow(z-b,1.66)+.44*glow(dx,.117)*glow(z-b,1.25)
        rgb+=pool[...,None]*[132,53,18]
    rgb*=grain0[...,None]
    edge=np.minimum(np.minimum(5.34-abs(x),4.48-abs(z)),(8.49-abs(x)-abs(z))*.707)
    for v,s in [(.11,.018),(.16,.008),(.35,.011)]:
        rgb=mix(rgb,(181,108,60),glow(edge-v,s))
    # Gold-leaf water lines sweep past two corners, leaving the centre clear.
    for side in (-1,1):
        r=np.hypot(x+side*4.15,(z+side*4.94)*1.24)
        for a in [2.48,2.53,2.66,3.09,3.22,3.28,3.35,3.7]:
            rgb=mix(rgb,(166,91,65),glow(r-a,.011)*sat(edge-.3)*.64)
        for i in range(38):
            t=rng.uniform(.32,1.85)
            d=rng.uniform(1.74,4.01)
            cx,cz=side*(d*cos(t)-4.15),side*(d*sin(t)/1.24-4.94)
            ix,iz=int((cx+7)*w/14),int((cz+7)*h/14)
            if not (32<ix<w-32 and 32<iz<h-32):continue
            patch=rgb[iz-32:iz+32,ix-32:ix+32]
            v,u=np.ogrid[-32:32,-32:32]
            a=np.arctan2(v,u)+t
            f=np.hypot(u,v)/rng.uniform(6,23)
            mask=sat((.75+.21*np.cos(5*a)-.065*np.cos(10*a)-f)*8)*sat((f-.14)*8)
            patch[:]=mix(patch,(187,116,78),mask*.67)
    save(grain(rgb,3),out/'floor_em.png')
    save(grain0[...,None]*[62,46,67],out/'cedar.png')
    rough=89+grain0*18+fibre*8+70*glow(seam,.036)-14*glow(z+3,2.2)
    save(np.clip(rough,58,192),out/'cedar_rough.png')


def lake(out):
    h=w=2048
    x=(np.arange(w,dtype='f')+.5)/w*54-27
    z=(np.arange(h,dtype='f')[:,None]+.5)/h*54-27
    wave=mist(h,w,338,35,211,4)
    ripple=mist(h,w,135,27,520,5)
    sway=wave*.34+ripple*.21
    rgb=mix((6,14,39),(29,60,92),sat(.44+.34*ripple+.26*wave-.014*z))
    dx=x+.25*z+1.15+sway
    lane=glow(dx,2.87)*glow(z+14,9)
    rgb+=lane[...,None]*[29,44,58]
    sparkle=glow(dx,1.34)*glow(z+13,8)*sat((wave+.31*ripple-.18)*2.55)
    rgb+=sparkle[...,None]*[119,137,145]
    rgb+=glow(x+5+sway,2.9)[...,None]*glow(z+6,2.1)[...,None]*[39,9,30]
    for a,b in FLOATS:
        strip=glow(x-a+.17*sway,.14)*glow(z-b-.46,.75)
        rgb+=(strip*(.67+.43*wave)+.25*glow(x-a,.52)*glow(z-b,.54))[...,None]*[213,97,26]
    for j in range(8):
        strip=glow(x-5.39-j*1.5+sway,.35)*glow(z+15.12-.68*j,1.67)
        rgb+=(strip*sat(.34+wave))[...,None]*[146,57,28]
    save(grain(rgb,3),out/'lake_em.png')


def festival_sky(out):
    # A blue-hour panorama, looking across the roofs to a warm lantern haze.
    h,w=1024,4096
    lon=((np.arange(w,dtype='f')+.5)/w-.5)*TAU
    y=(1-(np.arange(h,dtype='f')[:,None]+.5)/h)*.85-.025
    rng=RNG(874)
    veil=mist(h,w,23,4,61,6)
    air=glow(y-.07,.142)*(.81+.13*veil)
    rgb=mix((4,7,30),(40,62,120),glow(y-.20,.275)+veil*.053)
    rgb=mix(rgb,(187,65,72),air)
    rgb+=glow(y-.022,.035)[...,None]*[77,47,10]
    # Small translucent cirrus, curling around the rising moon.
    dx=(lon-.29)
    r=np.hypot(dx,y-.205)
    rgb+=glow(r,.15)[...,None]*[54,43,23]
    rgb+=glow(r,.063)[...,None]*[61,43,26]
    rgb=mix(rgb,(255,241,195),sat((.042-r)*980))
    rgb-=sat((.042-r)*48)[...,None]*sat(veil+.45)[...,None]*[25,35,26]
    clouds=sat((veil-.06+.28*np.sin(y*46+np.sin(lon*7)))*1.7)*glow(y-.2,.19)
    rgb=mix(rgb,(84,67,124),clouds*.58)
    for i in range(4):
        hills=.044+.015*i+.036*np.sin(6*lon+i*4)+.024*np.cos(17*lon+i)
        crest=(hills+.006*veil-y)
        rgb=mix(rgb,[50,26,64],sat(crest*320)*(.38-.06*i))
    for j in range(2400):
        x=rng.integers(5,w-5)
        v=rng.integers(20,794)
        if r[v,x]<.055:continue
        b,a=np.ogrid[-3:4,-3:4]
        rgb[v-3:v+4,x-3:x+4]+=glow(np.hypot(b,a),rng.uniform(.37,.86))[...,None]*[104,134,170]
    # Distant, unresolved lights. The closer lanterns are animated meshes.
    for j in range(1850):
        x=rng.integers(14,w-14)
        v=int(980-800*rng.random()**2.9)
        if r[v,x]<.055:continue
        b,a=np.ogrid[-10:11,-10:11]
        size=rng.uniform(.39,1.55)
        d=np.hypot(a,b*.74)/size
        rgb[v-10:v+11,x-10:x+11]+=(glow(d,1)+.33*glow(d,3.6))[...,None]*[235,112,28]
    rgb=mix(rgb,(5,7,30),sat((y-.68)/.12))
    save(grain(rgb,2),out/'sky_em.png')


def lacquer(out):
    # Gilt ruyi scrollwork on dark glazed stone. The middle stays quiet.
    n=2048
    x=(np.arange(n,dtype='f')+.5)/n*16-8
    z=(np.arange(n,dtype='f')[:,None]+.5)/n*16-8
    u,v=x+.03*z,z-.03*x
    dust=mist(n,n,9,10,919)
    a,b=abs(u),abs(v)
    s=np.minimum(abs((u+.695)%1.39-.695),abs((v+.469)%.938-.469))
    light=glow(a-3.6,.92)*(.63+.19*np.sin(v*3))+.65*glow(b-4.2,.74)
    rgb=mix((12,15,30),(65,42,66),sat(.28+.18*dust+.06*np.cos(43*np.floor(u/1.39)+15*np.floor(v/.938))))
    rgb+=glow(u,.87)[...,None]*glow(v+1.4,4.6)[...,None]*[8,17,25]
    rgb+=light[...,None]*[73,19,6]
    rgb*=1-.58*glow(s,.013)[...,None]
    rgb+=glow(s-.016,.007)[...,None]*[12,12,14]
    # Square field with mitred corners, double fret border, folded gold lines.
    q=np.maximum.reduce([a,b*.96,(a+.96*b)*.623])
    band=abs(q-3.10)
    rgb=mix(rgb,[70,9,24],sat((.24-band)*50))
    gold=.85*glow(band-.183,.014)+.63*glow(band-.231,.008)
    f=abs(((a+b)*2.6+.5)%1-.5)
    gold+=.73*glow(np.maximum(band,abs(f-.23)*.57)-.105,.012)*sat((.168-band)*86)
    for ix in range(4):
        p,h=(a,b) if ix<2 else (b,a)
        g=p-(2.53 if ix%2 else 2.18)
        t=h-(1.44 if ix%2 else 1.88)
        rad=np.hypot(g,t)
        angle=np.arctan2(g,t)
        spiral=np.minimum(abs(rad-.213-angle*.052),abs(rad-.54-angle*.052))
        gold+=glow(spiral,.01)*sat((.65-rad)*5)*.62
    gold+=.5*glow(q-2.80,.008)
    rgb=mix(rgb,[219,137,52],sat(gold)*sat(.79+.19*dust))
    rgb*=1-.22*(glow(x,1.2)*glow(z,.78))[...,None]
    save(grain(rgb,4),out/'floor_em.png')
    save(42+66*glow(s,.018)+20*sat(gold)+dust*7,out/'polish.png')
    save(np.full((64,64,3),[109,88,113]),out/'stone.png')


def hull_maps(out):
    # 4x4 plated trim sheet: suit the panel aspect to each visible face.
    n=512
    h=n*4
    atlas=np.zeros((h,h,3),dtype='f')
    rough=np.zeros((h,h),dtype='f')
    y,x=np.mgrid[:n,:n].astype('f')/(n-1)
    u,v=abs(x-.5),abs(y-.5)
    grain0=mist(n,n,14,21,509)+.26*mist(n,n,170,3,699,3)
    for i in range(16):
        row,col=divmod(i,4)
        length=[1,2.15,4.5,7.8][col]
        base=np.array([(27,43,62),(56,79,104),(112,136,151),(168,69,22)][row])
        edge=np.minimum((.495-u)*length,.49-v)
        seam=np.minimum(edge,(.89-u-v)*.81)
        occlusion=.52+.48*sat(edge*9)+.064*grain0
        rgb=occlusion[...,None]*base*(.94-.28*y[...,None]+.078*np.cos(y*6)[...,None])
        rgb*=1-.57*glow(seam-.036,.011)[...,None]
        rgb+=glow(seam-.057,.008)[...,None]*[52,72,86]
        rgb+=glow(edge-.016,.009)[...,None]*[43,52,62]
        bolt=np.hypot((u-.39)*length,v-.38)
        rgb*=1-.93*glow(bolt,.042)[...,None]
        rgb+=glow(bolt-.025,.006)[...,None]*[96,117,130]
        rgb+=glow(bolt,.014)[...,None]*[79,85,96]
        # Louver grilles with shaded recesses and short status bars.
        if row==0 or col==1:
            g=np.maximum((u-.31)*length,v-.26)
            stripe=(x*length*10+.63*y)%1
            rgb=mix(rgb,[5,10,18],sat(-g*77))
            rgb+=((glow(stripe-.32,.15)*sat(-g*43))+.6*glow(g-.013,.01))[...,None]*[36,52,67]
        else:
            g=np.maximum(abs(x-.34)*length-.12*length,v-.34)
            rgb*=1-.58*glow(g,.01)[...,None]
            tuck=np.maximum(abs(x-.718)*length-.119*length,abs(y-.71)-.04)
            rgb=mix(rgb,[11,18,27],sat(-tuck*146))
            rgb+=sat(-tuck*80)[...,None]*glow(np.sin(x*86),.39)[...,None]*[125,158,165]
        if row==3:
            rgb=mix(rgb,[22,28,39],sat(25*np.sin((length*x-.44*y)*14))*sat((.315-v)*52))
        if row==1 and col>=2:
            # Two offset warning stripes and a top light channel.
            rgb=mix(rgb,[211,120,41],sat((.047-abs(x-.84))*103)*sat((.397-v)*44))
            rgb+=glow(y-.176,.027)[...,None]*sat((.24-u)*25)[...,None]*[50,122,174]
        k,l=row*n,col*n
        atlas[k:k+n,l:l+n]=rgb
        rough[k:k+n,l:l+n]=[146,79,55,98][row]+38*glow(seam,.048)+13*grain0
    save(grain(atlas,9),out/'hull_em.png')
    save(rough,out/'hull_rough.png')


def steel(out):
    n=2048
    x=(np.arange(n,dtype='f')+.5)/n*16-8
    z=(np.arange(n,dtype='f')[:,None]+.5)/n*16-8
    u,v=x*.935+z*.355,z*.935-x*.355
    # Interlocking chamfered service plates, two offset rail beds and warning paint.
    a,b=(u+1)%2-1,(v+.69)%1.38-.69
    edge=np.minimum.reduce([1-abs(a),.69-abs(b),1.55-abs(a)-abs(b)])
    rust=mist(n,n,11,9,56)
    tint=.62+.13*np.cos(32*np.floor(u/2+.5)+5*np.floor(v/1.38+.5))+.11*rust
    rgb=mix((11,17,29),(62,78,92),tint)
    rgb*=sat(.36+edge*38)[...,None]
    rgb+=glow(edge-.026,.009)[...,None]*[53,69,78]
    rgb*=1-.29*glow(edge-.06,.008)[...,None]
    bolts=glow(np.hypot(abs(a)-.87,abs(b)-.55),.031)
    rgb*=1-.77*bolts[...,None]
    rib=sat((.087-abs(abs(a)-.61))*76)*sat((.29-abs(b))*50)*glow(np.sin(v*47),.5)
    rgb*=1-.79*rib[...,None]
    for rail in (-1.71,2.32):
        e=abs(u-rail)
        rgb=mix(rgb,(4,8,17),sat((.215-e)*120))
        rgb=mix(rgb,(60,71,89),glow(e-.157,.036))
        rgb=mix(rgb,(220,121,45),sat((.062-abs(e-.268))*148)*sat(24*np.sin(13*(v-u)))*sat(4*np.cos(v*.86)))
        rgb+=glow(e-.056,.012)[...,None]*[83,141,145]
    rgb+=glow(u+2.4,2.8)[...,None]*[5,14,27]
    # Cold occlusion toward the frame feet, warm end of the launch rails.
    rgb*=1-.49*sat((abs(u)-1.32)*.4)[...,None]
    rgb+=glow(u+1.73,.42)[...,None]*[5,23,31]
    rgb+=glow(u-2.3,.34)[...,None]*[35,12,3]
    rgb*=1-.35*(glow(v+.43*u-2.3,.24)+glow(v+.43*u+3.2,.29))[...,None]
    save(grain(rgb,10),out/'floor_em.png')


# Each horizontal strip contains a ramp from shade to sunlit colour.
SWATCHES=[
 '0b0813','231327','472027','6c3025','ac5132','f68d38','ffd975','fff2d6',
 '40142e','8d2549','d63e67','f87493','ffadc8','ffe4e4','b7a2cc','75619e',
 '09192a','123e4c','196368','368577','73b395','adc3a3','ffd786','f46729',
 '12213a','243551','426186','6794ad','a8d5cf','21bfd9','aafaff','ffffff']


def lookup(out):
    palette=np.array([list(bytes.fromhex(c)) for c in SWATCHES],dtype='f')
    u=np.linspace(0,1.22,256,dtype='f')
    rgb=palette[:,None,:]*u[None,:,None]
    save(np.repeat(rgb,16,axis=0),out/'colors.png')


def textures(base):
    base.mkdir(exist_ok=True)
    lookup(base)
    for theme,ground in zip(SETS,[timber,lacquer,steel]):
        out=base/theme
        out.mkdir(exist_ok=True)
        if theme=='Festival':festival_sky(out)
        else:backdrop(theme,out)
        if theme=='Dock':hull_maps(out)
        if theme=='Veranda':
            washi(out)
            bark(out)
            lake(out)
        ground(out)
        print(theme,flush=True)


def soft_maps(out):
    y,x=np.ogrid[-1:1:256j,-1:1:256j]
    r=np.hypot(x,y)
    save(255*sat((.53*glow(r,.49)+.51*glow(r,.27))*sat((1-r)*4)),out/'soft.png')
    save(np.full((16,16),156),out/'opacity.png')
    save(np.zeros((16,16,3)),out/'black.png')
    save(np.full((16,16,3),[255,132,58]),out/'fire.png')


def deck_maps(out):
    z,x=np.ogrid[-8:8:1024j,-8:8:1024j]
    u,v=x*.935+z*.355,z*.935-x*.355
    a,b=(u+1)%2-1,(v+.69)%1.38-.69
    edge=np.minimum.reduce([1-abs(a),.69-abs(b),1.55-abs(a)-abs(b)])
    rough=77+14*np.sin(7*np.floor(u/2+.5)+19*np.floor(v/1.38+.5))
    rough+=79*glow(edge,.048)-42*glow(abs(a)-.73,.076)
    rough-=41*glow(abs(u-.31)-2.04,.21)
    rough+=mist(1024,1024,64,3,398,4)*11
    save(np.clip(rough,20,186),out/'alloy_rough.png')
    save(np.full((64,64,3),[102,128,154]),out/'alloy.png')


def metal_mask(out):
    save(np.zeros((32,32)),out/'metal.png')


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def shift(a,b,f=1):
    return tuple(x+y*f for x,y in zip(a,b))


def unit(a):
    n=math.hypot(*a)
    return tuple(v/n for v in a)


def cross(a,b):
    x,y,z=a
    l,m,n=b
    return y*n-z*m,z*l-x*n,x*m-y*l


class Mesh:
    def __init__(self):
        self.p,self.uv,self.faces,self.normals,self.tangent=[],[],[],[],[]
        self.turn=0
        self.origin=(0,0,0)

    def place(self,x=0,y=0,z=0,turn=0):
        self.origin=(x,y,z)
        self.turn=turn

    def point(self,p):
        x,y,z=p
        if self.turn:
            a=self.turn
            x,z=x*cos(a)-z*sin(a),z*cos(a)+x*sin(a)
        return shift(self.origin,(x,y,z))

    def face(self,pts,c=0,b=1,uv=None):
        p=[self.point(v) for v in pts]
        i=len(self.p)
        d=sub(p[1],p[0])
        n=cross(d,sub(p[2],p[0]))
        if math.hypot(*n)<1e-10:return
        normal=unit(n)
        self.p.extend(p)
        self.normals.extend([normal]*len(p))
        self.tangent.extend([tuple(round(v*127) for v in unit(d))+(127,)]*len(p))
        if uv:
            self.uv.extend([(s,1-t) for s,t in uv])
        else:
            for v in b if isinstance(b,(list,tuple)) else [b]*len(p):
                self.uv.append((max(.01,min(.99,v/1.22)),1-(c+.5)/32))
        self.faces.append((i,i+1,i+2))
        if len(p)==4:self.faces.append((i,i+2,i+3))

    def beam(self,a,b,w,h,c,gain=1):
        # Oriented rectangular timber or metal stock.
        f=unit(sub(b,a))
        n=unit(cross(f,(0,1,0) if abs(f[1])<.98 else (0,0,1)))
        u=cross(f,n)
        def end(p):
            return [shift(shift(p,n,s*w/2),u,t*h/2) for s,t in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        l,r=end(a),end(b)
        self.face(l[::-1],c,.6*gain)
        self.face(r,c,.86*gain)
        for k in range(4):
            normal=cross(sub(l[k],l[k-1]),f)
            tint=gain*(.7+.27*unit(normal)[1]+.1*unit(normal)[0])
            self.face([l[k-1],l[k],r[k],r[k-1]],c,tint)

    def box(self,x,y,z,w,h,d,c,b=1):
        self.beam((x-w/2,y,z),(x+w/2,y,z),d,h,c,b)

    def cone(self,p,q,r,s,c,gain=1,n=7):
        f=unit(sub(q,p))
        u=unit(cross(f,(0,1,0) if abs(f[1])<.96 else (0,0,1)))
        v=cross(f,u)
        def point(k):
            t=k*TAU/n
            a=shift(tuple(x*cos(t) for x in u),v,sin(t))
            return shift(p,a,r),shift(q,a,s),gain*(.74+.22*sin(t+.8))
        prev=point(0)
        for j in range(1,n+1):
            cur=point(j)
            a,b,g=prev
            d,e,h=cur
            self.face([a,d,e,b],c,[g,h,h,g])
            if s>.005:self.face([b,e,q],c,.83*gain)
            prev=cur

    def write(self,out,name,mat='Pigment'):
        # A single material per instance allows independent light levels.
        m=parsed.SubMesh()
        m.materialIndex=m.subMeshIndex=0
        assert 0<len(self.p)<65535,(name,len(self.p))
        m.vertexPosList,m.uvList,m.faceList=self.p,self.uv,self.faces
        m.normalList,m.tangentList=self.normals,self.tangent
        m.uv2List=m.colorList=None
        mesh=parsed.ParsedREMesh()
        mesh.bufferHasPosition=mesh.bufferHasNorTan=mesh.bufferHasUV=True
        mesh.materialNameList.append(mat)
        lod,group=parsed.LODLevel(),parsed.VisconGroup()
        group.subMeshList.append(m)
        lod.visconGroupList.append(group)
        mesh.mainMeshLODList.append(lod)
        xyz=np.array(self.p)
        for axis,lo,hi in zip('xyz',xyz.min(0),xyz.max(0)):
            setattr(mesh.boundingBox.min,axis,float(lo)-.02)
            setattr(mesh.boundingBox.max,axis,float(hi)+.02)
        mesh.boundingSphere.r=float(np.linalg.norm(xyz,axis=1).max())+.02
        path=out/(name+'.mesh.241111606')
        file.writeREMesh(file.ParsedREMeshToREMesh(mesh,241111606),str(path))


# Floor emission, base colour gain and roughness scale. Bright patterned
# floors need less baked light to leave room for reflected scenery.
POLISHED={
    'Rooftop':(.87,1.68,.70), 'Garden':(.63,1.45,.74),
    'Dollhouse':(.38,1.35,.79), 'Castle':(.91,1.15,.83),
    'Sundown':(.46,1.37,.80), 'Moonlit':(.67,1.39,.71),
}


def material(out,slot,name,texture):
    from mdf_clone import Preset
    translucent=name in ('shade','halo','aura','trace')
    preset=ART.parent/'Nocturne/ripple.mdf2.45' if translucent else SKILL/'assets/materials/self-luminous.mdf2.45'
    mdf=Preset(preset)
    m=mdf.add(slot)
    m.flags[0]|=5
    m.props.update(Emissive_Power=[1],CounterExposureEmit_Blend=[1])
    root='Art/WildsDanceStudio/'
    paths={'EmissiveMap':out.name+'/'+texture,'NormalRoughnessOcclusionMap':'WhiteStudio/nrro180',
           'AlphaTranslucentOcclusionSSSMap':'WhiteStudio/atos'}
    if translucent:
        m.props.update(BB_Min=[-16,-3,-3,0],BB_Max=[16,3,3,0],Emissive_Intensity=[4])
        if name=='trace':
            # Use alpha blending for sparks and spray so fading emission never prints a black shape.
            paths['AlphaTranslucentOcclusionSSSMap']='Shared/trace_atos'
            m.props.update(ColorParam=[0,0,0,.009],Emissive_Intensity=[5.4])
        if name in ('shade','halo','aura'):
            paths['AlphaTranslucentOcclusionSSSMap']='Shared/soft_atos'
            if name!='aura':
                paths['EmissiveMap']='Shared/'+('black_em' if name=='shade' else 'fire_em')
            m.props.update(ColorParam=[0,0,0,.66 if name=='shade' else .028],Emissive_Intensity=[.01 if name=='shade' else 1.72])
    else:
        m.props.update(UseDetail=[0],Use_VertexColor_Offset=[0])
    if out.name=='Veranda' and name=='stage':
        m.props.update(ColorParam=[1,1,1,1],MetalParam=[1],RoughnessParam=[.92],Film_Blend=[0],
                       OcclusionParam=[1],AO_to_Cavity=[0])
        paths.update(BaseDielectricMap='Veranda/cedar_albd',NormalRoughnessOcclusionMap='Veranda/cedar_nrro')
    if name=='stage' and (out.name=='Festival' or out.name in POLISHED):
        emit,gain,rough=POLISHED.get(out.name,(1,1,.85))
        m.props.update(ColorParam=[gain,gain,gain,1],MetalParam=[1],RoughnessParam=[rough],Film_Blend=[0],
                       Emissive_Intensity=[emit],OcclusionParam=[1],AO_to_Cavity=[0])
        base='Festival/stone' if out.name=='Festival' else out.name+'/paving'
        paths.update(BaseDielectricMap=base+'_albd',NormalRoughnessOcclusionMap=base+'_nrro')
    if out.name=='Dock' and name=='stage':
        m.props.update(ColorParam=[1,1,1,1],MetalParam=[1],RoughnessParam=[.84],Film_Blend=[0],
                       OcclusionParam=[1],AO_to_Cavity=[0])
        paths.update(BaseDielectricMap='Dock/alloy_albd',NormalRoughnessOcclusionMap='Dock/alloy_nrro')
    if name=='hull':
        m.props.update(ColorParam=[.31,.38,.46,1],MetalParam=[.64],RoughnessParam=[1.12],
                       Film_Blend=[0],OcclusionParam=[1],AO_to_Cavity=[0])
        paths.update(BaseDielectricMap='Dock/alloy_albd',NormalRoughnessOcclusionMap='Dock/hull_nrro')
    for tex in m.textures:
        if tex[0] in paths:tex[1]=root+('' if paths[tex[0]].startswith('WhiteStudio/') else 'Scenes/')+paths[tex[0]]+'.tex'
    mdf.write(out/(name+'.mdf2.45'))


DECK=[(-4.01,-4.48),(-5.34,-3.15),(-5.34,3.15),(-4.01,4.48),
      (4.01,4.48),(5.34,3.15),(5.34,-3.15),(4.01,-4.48)]


def foundation(out):
    theme=out.name
    floor=Mesh()
    if theme=='Veranda':
        for i,b in enumerate(DECK):
            pts=[(0,0),DECK[i-1],b]
            floor.face([(x,0,z) for x,z in pts],uv=[(.5+x/14,.5+z/14) for x,z in pts])
    elif theme=='Dock':
        floor.place(turn=.363)
        floor.face([(u,0,v) for u,v in [(-5.66,-12),(-5.66,9),(5.66,9),(5.66,-12)]],
            uv=[(.5+(x*cos(.363)-z*sin(.363))/16,.5+(x*sin(.363)+z*cos(.363))/16)
                for x,z in [(-5.66,-12),(-5.66,9),(5.66,9),(5.66,-12)]])
    else:
        floor.face([(u,0,v) for u,v in [(-6.72,-6.72),(-6.72,6.72),(6.72,6.72),(6.72,-6.72)]],
                   uv=[(.08,.08),(.08,.92),(.92,.92),(.92,.08)])
    floor.write(out,'stage','Ground')
    sky=Mesh()
    radius=26
    for i in range(192):
        def pt(j,y):
            t=(j/192-.5)*TAU
            return radius*sin(t),y*radius,-radius*cos(t)
        sky.face([pt(i,-.025),pt(i+1,-.025),pt(i+1,.825),pt(i,.825)],
                 uv=[(i/192,1),((i+1)/192,1),((i+1)/192,0),(i/192,0)])
        if theme!='Veranda':
            sky.face([pt(i,-.69),pt(i+1,-.69),pt(i+1,-.025),pt(i,-.025)],
                     uv=[(i/192,.9999),((i+1)/192,.9999),((i+1)/192,.998),(i/192,.998)])
            sky.face([(0,-19,0),pt(i+1,-.69),pt(i,-.69)],uv=[(.5,.001)]*3)
        sky.face([(0,24,0),pt(i,.825),pt(i+1,.825)],uv=[(.5,.001)]*3)
    sky.write(out,'sky','Vista')
    material(out,'Ground','stage','floor_em')
    material(out,'Vista','sky','sky_em')
    material(out,'Pigment','art','colors')



def washi(out):
    # Backlit mulberry paper. The shadow is behind the fibre layer.
    h,w=1024,2048
    x=(np.arange(w,dtype='f')+.5)/w*4
    y=(np.arange(h,dtype='f')[:,None]+.5)/h
    fibre=mist(h,w,240,96,728,3)+.7*mist(h,w,72,648,710,2)
    lamp=.28+.66*glow(x-.68,.66)+.55*glow(x-2.74,.58)+.21*glow(x-3.35,.48)
    light=lamp*(.42+.64*glow(y-.52,.38))
    light*=.69+.31*sat(np.minimum(y,1-y)*16)
    rng=RNG(508)
    shadow=np.zeros((h,w),dtype='f')
    for cx,cy,side in [(0,.8,1),(2,1,-1),(4,.54,-1)]:
        for k in range(4):
            a=side*rng.uniform(.18,.97)
            b=rng.uniform(-.68,.12)
            d=(y-cy)*a-(x-cx)*b+.024*np.sin(6*x+2*k)
            shadow+=glow(d,.015)*sat(1.3-abs(x-cx)/abs(a))
            for j in range(15):
                f=rng.uniform(.22,1)
                u=cx+a*f+rng.uniform(-.09,.09)
                v=cy+b*f+rng.uniform(-.04,.04)
                shadow+=glow(x-u,.065)*glow(y-v,.035)
    light*=1-.42*sat(shadow)
    rgb=mix((42,19,39),(246,132,52),sat(light*1.42))
    rgb+=sat((light-.47)*2)[...,None]*[19,59,54]
    save(grain(rgb*(1+.042*fibre[...,None]),9),out/'washi_em.png')


def shoji(m,screen,x,z,angle,n,seed):
    rng=RNG(seed)
    m.place(x,0,z,angle)
    screen.place(x,0,z,angle)
    w=1.42*n
    m.box(0,1.82,-.17,w,.9*4,.1,0)
    for j in range(n):
        u=1.42*(j-(n-1)*.5)
        left=(j%4)/4
        screen.face([(u-.71,.26,0),(u+.71,.26,0),(u+.71,2.964,0),(u-.71,2.964,0)],
                    uv=[(left,1),(left+.25,1),(left+.25,0),(left,0)])
        for i in range(1,6):
            m.box(u-.71+i*1.42/6,1.62,.032,.023,2.74,.054,2)
        for i in range(9):
            m.box(u,.26+i*.338,.037,1.46,.023,.041,2)
        m.box(u-.71,1.83,.056,.085,3.66,.17,2)
        m.box(u-.635,1.17,.064,.059,.21,.05,1)
        # Staggered inset transoms and dark exposed rafters.
        for d in [-1,1]:
            m.box(u+.31*d,3.28,.036,.54,.38,.028,3,rng.uniform(.3,.63))
        for i in range(5):
            m.box(u+(i-2)*.29,3.59,.56,.098,.145,2.21,3)
            m.box(u+(i-2)*.29,3.59,1.688,.087,.127,.021,4)
    m.box(0,.14,.021,w,.28,.21,2)
    m.box(0,3.025,.08,w,.148,.36,3)
    m.box(0,3.78,.67,w+.56,.21,2.32,0)
    m.box(0,3.685,1.75,w+.58,.075,.24,5,.68)
    m.box(0,3.46,1.185,w+.46,.2,.19,2)
    for j in range(0,n+1,2):
        u=(j-n*.5)*1.42
        m.box(u,1.73,1.19,.19,3.46,.19,3)
        m.box(u,.24,1.19,.22,.47,.22,0)
        m.box(u,.49,1.19,.22,.042,.22,6,.6)
        for k in range(3):
            m.box(u,3.21+k*.094,1.19,.29+.17*k,.082,.32,4 if k==1 else 3)
    m.place()


def moon_bridge(m):
    # The span recedes diagonally from the right bank, leaving open water behind the dancer.
    m.place(10.65,0,-13.12,.425)
    def deck(x):
        return .08+.95*(1-(x/5.8)**2)
    for j in range(56):
        a,b=(j-28)*5.8/28,(j-27)*5.8/28
        m.beam((a,deck(a),0),(b,deck(b),0),1.55,.103,3,.79+.12*cos(j))
        for sign in [-1,1]:
            z=sign*.79
            for y,w,c in [(-.19,.25,4),(-.32,.037,5),(.31,.052,23),(.65,.094,23),(.72,.025,6)]:
                m.beam((a,deck(a)+y,z),(b,deck(b)+y,z),w,w,c,.73)
            if j%2==0:
                main=j%8==0
                r=.133 if main else .039
                m.box(a,deck(a)+.3,z,r,1.02 if main else .71,r,4 if main else 23,.82)
                if main:
                    p=deck(a)+.81
                    m.box(a,p,z,.155,.061,.155,5)
                    m.cone((a,p+.03,z),(a,p+.18,z),.091,.016,6,1,8)
                    m.box(a,deck(a)-.21,z,.24,.22,.18,2)
                    if sign==1:
                        m.box(a,deck(a)+.97,z,.156,.24,.156,6,1.08)
                        m.box(a,deck(a)+1.11,z,.199,.033,.199,2)
    for x in (-5.45,-4.11,4.11,5.45):
        for z in [-.64,.64]:
            m.box(x,deck(x)*.5-.34,z,.21,deck(x)+.43,.23,2)
    m.place()


def pagoda(m,x,z,base,scale,levels):
    # Slender tiers with upturned corners, ridge tiles and a ringed finial.
    m.place(x,base,z,.28)
    for tier in range(levels):
        w=scale*(2.34-.23*tier)
        y=(tier+1)*scale*1.29
        m.box(0,y-.69*scale,0,w*1.17,1.38*scale,w*1.17,25,.59)
        m.box(0,y-.77*scale,0,w*1.41,.09*scale,w*1.41,3,.8)
        m.box(0,y-.72*scale,0,w*1.42,.026*scale,w*1.42,5,.71)
        for side in range(4):
            a=side*pi/2
            def pt(u,v,h=0):
                r=w*(1-.72*v)
                return (r*(u*cos(a)-sin(a)),y+scale*(.82*v**2+.39*u**6*(1-v)+h),
                        r*(u*sin(a)+cos(a)))
            for j in range(-8,8):
                for k in range(3):
                    m.face([pt(j/8,k/3),pt((j+1)/8,k/3),pt((j+1)/8,(k+1)/3),
                            pt(j/8,(k+1)/3)],25,[.73,.84,.61,.55])
                m.beam(pt(j/8,0),pt((j+1)/8,0),.055*scale,.054*scale,15,.94)
                m.beam(pt(j/8,0,-.075),pt((j+1)/8,0,-.075),.034*scale,.04*scale,5,.88)
            for j in range(-3,4):
                u=j*.143*w
                m.box(u*cos(a)-w*.59*sin(a),y-.48*scale,u*sin(a)+w*.59*cos(a),
                      w*.086 if side%2==0 else .032,.31*scale,w*.086 if side%2 else .032,5,.74+.19*cos(2*j+tier))
    m.cone((0,y,0),(0,y+2.81*scale,0),.19*scale,.014,4,.85,10)
    for i in range(7):
        v=y+(1.03+.162*i)*scale
        m.cone((0,v,0),(0,v+.065*scale,0),(.29-i*.024)*scale,.077*scale,6,.79,12)
    m.place()


def bark(out):
    # Horizontal lenticels across the fine longitudinal fissures of cherry bark.
    h,w=2048,1024
    x=(np.arange(w,dtype='f')+.5)/w
    y=(np.arange(h,dtype='f')[:,None]+.5)/h
    grooves=mist(h,w,13,72,114,5)
    scars=mist(h,w,310,23,222,4)
    coarse=mist(h,w,8,13,174)
    tone=.44+.17*coarse+.19*grooves+.08*scars
    tone-=.36*glow(grooves+.49,.09)
    tone+=.47*sat((scars-.54)*2)-.29*sat((-scars-.51)*2)
    rgb=mix((14,8,24),(106,54,60),sat(tone))
    rim=glow(x-.21,.09)+.4*glow(x-.92,.074)
    rgb*= (.79+.24*np.sin(x*TAU))[None,:,None]
    rgb+=rim[None,:,None]*(1+.56*coarse[...,None])*[32,15,10]
    rgb+=glow(x-.62,.18)[None,:,None]*[4,4,14]
    save(grain(rgb,6),out/'bark_em.png')


def cherry(out):
    # Keep each flower on a real spray. Adjacent petals share the centre
    # and the rim vertices describe both lobes, even against the sky.
    rng=RNG(108)
    trunk,twigs=Mesh(),Mesh()
    crowns=[Mesh() for _ in range(4)]
    for m in [trunk,twigs,*crowns]:m.place(-5.84,0,-5.66,-.28)
    def limb(path,n=12):
        # Transport the cross section along the curved axis without twisting at forks.
        up=(0,0,1)
        last=None
        nodes=[]
        for j in range(len(path)-1):
            p,a,b,q=path[max(0,j-1)],path[j],path[j+1],path[min(j+2,len(path)-1)]
            for f in (0,.25,.5,.75):
                nodes.append(tuple(x+(y-l)*f*.5+(2*l-5*x+4*y-r)*f*f*.5+
                                   (3*(x-y)+r-l)*f**3*.5 for l,x,y,r in zip(p,a,b,q)))
        nodes.append(path[-1])
        offset=(path[0][0]*.15+path[0][1]*.31)%1
        distance=0
        for i,v in enumerate(nodes):
            axis=unit(sub(nodes[min(i+1,len(nodes)-1)][:3],nodes[max(i-1,0)][:3]))
            side=unit(cross(axis,up))
            up=cross(side,axis)
            ring=[]
            for k in range(n):
                a=TAU*k/n+.023*i
                d=shift(tuple(x*cos(a) for x in side),up,sin(a))
                relief=.073*sin(5*a+.14*i)+.052*cos(9*a-.3*i)
                pt=shift(v[:3],d,v[3]*(1+relief))
                ring.append(pt)
            if last:
                lo=offset+distance/3.1
                distance+=math.dist(v[:3],nodes[i-1][:3])
                hi=offset+distance/3.1
                for k in range(n):
                    a,b=(k-1)/n,k/n
                    trunk.face([last[k-1],last[k],ring[k],ring[k-1]],
                               uv=[(a,lo),(b,lo),(b,hi),(a,hi)])
            last=ring

    limb([(0,-.1,0,.65),(.29,.43,-.05,.46),(.54,.88,.13,.39),(.47,1.2,.22,.33),
          (.78,1.54,.27,.31),(1.32,1.79,.17,.28),(1.68,2.25,.11,.22),
          (1.93,2.91,-.1,.16),(2.64,3.34,-.12,.13),(3.18,3.88,-.24,.077),(3.3,4.7,-.4,.021)],24)
    for i in range(7):
        a=i*TAU/7
        limb([(.26,.52,0,.22),(.52*cos(a),.18,.58*sin(a),.17),
              (1.46*cos(a),-.04,1.18*sin(a),.049)],9)
    arms=[
        [(.51,1.03,.16,.27),(-.12,1.74,-.34,.19),(-1.38,2.21,-.53,.14),(-2.9,2.8,-.2,.03)],
        [(.65,1.41,.24,.21),(.39,2.2,.56,.145),(-.36,2.8,.82,.094),(-1.26,3.5,1.02,.024)],
        [(1.24,1.76,.2,.19),(1.85,1.68,.43,.128),(2.39,1.96,.61,.081),(3.32,2.21,.53,.024)],
        [(1.67,2.22,.1,.18),(2.66,2.53,.28,.14),(3.72,2.59,.54,.11),(4.58,3.02,.52,.076),
         (5.29,3.14,.62,.046),(6.39,3.72,.69,.014)],
        [(1.9,2.9,-.1,.15),(1.34,3.12,.38,.11),(.96,3.85,.73,.083),(.04,4.45,.81,.024)],
        [(2.56,3.3,-.11,.14),(3.69,3.48,-.49,.119),(4.94,4.03,-.31,.08),(6.64,4.26,.06,.026)],
        [(3.21,3.92,-.24,.069),(3.45,4.15,.45,.051),(4.79,4.62,.84,.018)],
        [(1.54,2.1,.1,.15),(1.27,2.64,-.73,.09),(.06,3.34,-1.36,.049),(-.7,3.92,-1.53,.014)]]
    def flower(p,r,light):
        m=min(crowns,key=lambda m:len(m.p))
        a=rng.uniform(0,TAU)
        facing=unit((rng.uniform(-1,1),rng.uniform(-1.1,.65),rng.uniform(.28,1.24)))
        u=unit(cross((0,1,0),facing))
        v=cross(facing,u)
        c=int(rng.choice([11,12,12,13,13]))
        def vertex(x,y,h,col,gain):
            q=shift(shift(shift(p,u,x*r),v,y*r),facing,h*r)
            m.p.append(m.point(q))
            m.normals.append(facing)
            m.tangent.append(tuple(round(t*127) for t in u)+(127,))
            m.uv.append((max(.02,min(.99,gain*light/1.22)),1-(col+.5)/32))
            return len(m.p)-1
        center=vertex(0,0,0,11,.75)
        for k in range(5):
            t=a+k*TAU/5
            size=rng.uniform(.85,1.09)
            last=None
            for angle,s,h in [(-.56,.48,.08),(-.48,.79,.2),(-.24,1,.29),(0,.86,.2),
                              (.24,1,.29),(.48,.79,.2),(.56,.48,.08)]:
                j=vertex(size*s*cos(t+angle),size*s*sin(t+angle),h,c,.85+.17*sin(t)+.12*s)
                if last is not None:m.faces.append((center,last,j))
                last=j
        core=[vertex(.15*cos(a+k*TAU/5),.15*sin(a+k*TAU/5),.095,6,1.06) for k in range(5)]
        for k in range(2,5):m.faces.append((core[0],core[k-1],core[k]))

    for path in arms:
        limb(path)
        for j in range(1,len(path)):
            for k in range(5):
                origin=shift(path[j-1][:3],sub(path[j][:3],path[j-1][:3]),(k+.7)/5)
                dx,dy,dz=rng.uniform(-.71,.75),rng.uniform(.32,.95),rng.uniform(-.95,.97)
                bend=shift(origin,(dx*.43,dy*.76,dz*.48))
                tip=shift(origin,(dx,dy,dz))
                limb([(*origin,.037),(*bend,.019),(*tip,.004)],6)
                for b in range(3):
                    end=shift(tip,rng.uniform([-.39,-.16,-.35],[.38,.33,.37]))
                    twigs.cone(tip,end,.012,.002,2,.96,4)
                    for _ in range(12):
                        s=rng.uniform(.08,1.2)
                        p=shift(shift(tip,sub(end,tip),s),rng.normal(0,[.081,.071,.063]))
                        light=.63+.16*s+.13*dz+.43*(p[1]-tip[1])
                        flower(p,rng.uniform(.041,.092),light)
                if k%2==0 and dz>-.3:
                    anchor=tip
                    length=rng.uniform(.42,1.36)
                    for n in range(1,8):
                        f=n/7
                        end=shift(tip,(.28*dx*f+.064*sin(f*6+j),-length*f,.16*f*dz+.038*sin(f*5)))
                        twigs.cone(anchor,end,.011-.009*f,.009-.008*f,2,.9,4)
                        for side in [-1,1]:
                            q=shift(end,(side*rng.uniform(.025,.078),-.06,rng.uniform(-.04,.06)))
                            twigs.cone(end,q,.004,.001,3,.9,3)
                            flower(q,rng.uniform(.033,.074),.76+.15*f)
                        anchor=end
    trunk.write(out,'trunk')
    material(out,'Pigment','trunk','bark_em')
    twigs.write(out,'sprays')
    for mesh,name in zip(crowns,['bloom','blossoms','crown','boughs']):
        mesh.write(out,name)


def paper_lamp(out):
    m=Mesh()
    m.cone((0,0,0),(0,-.51,0),.017,.017,1)
    for j in range(25):
        t=j*TAU/25
        def point(j,k):
            a=j*TAU/25
            y=k/14
            r=.138+.135*sin(y*pi)**.53
            return r*sin(a),-.5-.738*y,r*cos(a)
        for k in range(14):
            v=sin((k+.5)/14*pi)
            m.face([point(j,k),point(j,k+1),point(j+1,k+1),point(j+1,k)],
                   5 if k<3 or k>=11 else 6,(.53+.41*v)*(.91+.09*cos(t+.8)))
            if k%2==1:
                a,b=point(j,k),point(j+1,k)
                m.face([(x*1.006,y+dy,z*1.006) for (x,y,z),dy in [(a,0),(a,-.009),(b,-.009),(b,0)]],4,.76)
    for y in (-.52,-1.28):
        m.cone((0,y,0),(0,y+.074,0),.169,.169,1,1,12)
    # Gathered silk cord and flared tassel below the brass ferrule.
    for y,r,c in [(-1.29,.135,4),(-1.315,.069,5),(-1.342,.044,3),(-1.388,.035,6)]:
        m.cone((0,y,0),(0,y+.022,0),r,r*.93,c,.89,16)
    for i in range(23):
        a=TAU*i/23
        m.cone((.024*cos(a),-1.36,.024*sin(a)),
               (.052*cos(a),-1.64+.018*sin(7*a),.052*sin(a)),.006,.004,9+i%3,.91,4)
    for j in range(9):
        a=j*TAU/9
        for k in range(5):
            def mark(t,r):
                b=a+r*cos(t)/.276
                y=-.862+r*sin(t)
                d=.142+.135*sin((-y-.5)/.738*pi)**.53
                return d*sin(b),y,d*cos(b)
            t=TAU*k/5+.16
            m.face([mark(t,0),mark(t-.54,.048),mark(t,.073),mark(t+.54,.048)],4,.81)
    m.write(out,'lamp')


def sakura_petal(m,p,length,turn,tilt,c,gain=1,height=1):
    # A cupped blade, narrow at the stem, with two lobes flanking a cleft.
    rows=[(-.43,.026),(-.28,.16),(-.05,.307),(.18,.365),(.38,.31),(.51,.19)]
    prev=None
    for j,(u,w) in enumerate(rows):
        row=[]
        for i in range(-4,5):
            v=i/4
            x=u
            if j==5:x+=.061*sin(pi*abs(v))-.056*(1-abs(v))**5
            if j==4:x+=.1*(1-abs(v))
            z=w*v
            y=.14*v*v*w/.365+.28*u*u+.08*u*v+.022*abs(v)
            dy=y*cos(tilt)+z*sin(tilt)
            dz=z*cos(tilt)-y*sin(tilt)
            pos=shift(p,(x*cos(turn)-dz*sin(turn),dy*height,x*sin(turn)+dz*cos(turn)),length)
            light=gain*(.44+.102*j+.12*v*v+.045*v-.08*(i==0))
            row.append((pos,light))
            if prev and i>-4:
                quad=(prev[i+3],prev[i+4],row[-1],row[-2])
                m.face([a for a,b in quad],c,[b for a,b in quad])
        prev=row


def veranda_rails(m):
    # Low kouran with bronze giboshi caps. Leave the lake view and walkway open.
    def post(x,z):
        m.box(x,.34,z,.132,.68,.132,23,.74)
        m.box(x,.072,z,.176,.144,.176,1)
        for y,w,c in [(.148,.177,5),(.635,.162,5),(.664,.185,1)]:
            m.box(x,y,z,w,.026,w,c,.89)
        # Neck, swell and pointed tip of the finial.
        profile=[(.677,.089),(.699,.089),(.72,.052),(.75,.047),
                 (.779,.076),(.815,.079),(.854,.049),(.909,.002)]
        for i,((y,r),(h,s)) in enumerate(zip(profile,profile[1:])):
            m.cone((x,y,z),(x,h,z),r,s,6 if i in (0,3) else 25,.92,10)

    for sign in (-1,1):
        points=[(sign*1.45,-4.4),(sign*3.97,-4.4),(sign*5.26,-3.11),
                (sign*5.26,-1.04),(sign*5.26,1.04),(sign*5.26,3.11),
                (sign*3.97,4.4),(sign*2.74,4.4)]
        for x,z in points:post(x,z)
        # Five-petal gold fittings on the four lake-facing posts.
        for x,z in points[:2]:
            m.box(x,.4,z+.068,.103,.124,.009,2)
            for j in range(5):
                angle=TAU*j/5
                def tip(r,da):
                    return (x+r*sin(angle+da),.4+r*cos(angle+da),z+.074)
                for side in [-1,1]:
                    m.face([tip(.004,0),tip(.032,.56*side),tip(.048,.21*side),tip(.04,0)],
                           6,[.73,.92,1.05,.88])
        for (x,z),(u,v) in zip(points,points[1:]):
            for y,w,h,c,gain in [(.126,.077,.086,3,1),(.372,.051,.043,23,.68),
                                 (.546,.088,.091,23,.76),(.601,.108,.023,1,1)]:
                m.beam((x,y,z),(u,y,v),w,h,c,gain)
            bays=round(hypot(u-x,v-z)/.38)
            for k in range(1,bays):
                a,b=x+(u-x)*k/bays,z+(v-z)*k/bays
                m.box(a,.332,b,.043,.34,.043,4)
                if k%2==1:m.box(a,.372,b,.068,.056,.068,5,.92)
    # A low lacquered sill defines the water's edge between the two end posts.
    m.box(0,.042,-4.4,2.83,.084,.104,3)
    m.box(0,.092,-4.4,2.82,.017,.112,5,.83)


def lake_waves(out):
    # The edges sink below the flat water. Bend the existing reflection map
    # across the two faces of each crest, keeping the floating lights clear.
    rng=RNG(581)
    waves,glints=Mesh(),Mesh()
    for i in range(115):
        x,z=rng.uniform([-11,-19],[11,8])
        if i<42:x,z=rng.uniform([-4.8,-15],[5.4,-5.1])
        if abs(x)<5 and abs(z)<4:continue
        length,width,height=rng.uniform([.56,.13,.027],[1.94,.32,.055])
        slope=rng.uniform(-.16,.16)
        phase=rng.uniform(0,TAU)
        def crest(u):
            b=z+slope*u+.069*sin(u*3+phase)+.022*cos(7*u+phase)
            return x+length*u,b,height*(1-u*u)*(.87+.13*sin(8*u+phase))
        previous=None
        for j in range(15):
            a,b,h=crest(j/7-1)
            row=[]
            for v,lift,bend in [(-1,0,0),(-.4,.61,-.13),(0,1,.04),(.28,.66,.17),(1,0,0)]:
                d=b+width*v
                row.append(((a,lift*h-.008,d),(.5+a/54,.5+(d+bend*h/height)/54)))
            if previous:
                for k in range(4):
                    pts,uv=zip(previous[k],previous[k+1],row[k+1],row[k])
                    waves.face(pts,uv=uv)
            previous=row
        # Short, tapered flecks only catch light along part of each ridge.
        start=rng.uniform(-.72,.08)
        span=rng.uniform(.26,.74)
        for j in range(6):
            u=start+span*j/5
            a,b,h=crest(u)
            edge=[(a,h-.004,b),(a,h-.005,b+.004+.054*sin(pi*j/5))]
            if j:glints.face(left+edge[::-1],28 if i%3 else 30,[.94,.36,.36,.94])
            left=edge
    waves.write(out,'wave')
    glints.write(out,'glint')

    # A crown with a scalloped lip and a scatter of rounded, blue-shadowed drops.
    spray=Mesh()
    for i in range(65):
        a=i*TAU/64
        h=.085+.19*(.5+.5*cos(11*a+sin(3*a)))**3+.04*sin(5*a)
        lip=[(r*cos(a),y,r*sin(a)) for r,y in [(.071,0),(.116,h*.78),(.129,h)]]
        if i:
            for k in range(2):
                spray.face([last[k],lip[k],lip[k+1],last[k+1]],27 if not k else 28,
                           [.32,.32,.89,.89] if not k else [.63,.63,1.03,1.03])
        last=lip
    for i in range(33):
        a=i*2.4
        r,h,w=rng.uniform([.09,.17,.006],[.44,1,.021])
        spray.place(r*cos(a),h,r*sin(a),a)
        for j in range(8):
            def edge(k,y):
                return w*(cos(k*TAU/8)+y*.18),w*6*y,w*sin(k*TAU/8)
            b,c,d,e=edge(j,-.51),edge(j+1,-.51),edge(j+1,.59),edge(j,.59)
            spray.face([(0,-w*1.13*6,0),b,c],27,[.35,.73,.73])
            spray.face([b,e,d,c],28,[.52,1.02,1.02,.52])
            spray.face([(w*.28,w*6,0),d,e],31,[1.13,.79,.79])
    spray.write(out,'splash')
    ring=Mesh()
    for j,r in enumerate((1,.84,.55)):
        for i in range(97):
            a=i*TAU/96
            crest=r+.013*sin(a*5+j)+.009*cos(a*13)
            width=.058*max(0,.36+.38*cos(a*3+2*j)+.31*sin(a*7)+.2*sin(a*17))
            row=[(d*cos(a),0,d*sin(a)) for d in (crest,crest-.002-width)]
            if i and width>0:ring.face(last+row[::-1],30 if j==0 else 28,[.98,.52,.52,.98])
            last=row
    ring.write(out,'ring')


def lake_lights(out):
    # Keep the lamps near their painted reflections. Each group rides a different wave.
    for group,name in enumerate(('toroa','torob','toroc')):
        lights=Mesh()
        for i in range(group,len(FLOATS),3):
            x,z=FLOATS[i]
            lights.place(x,-.39,z,i*2.4)
            lights.box(0,.029,0,.29,.066,.29,2)
            lights.box(0,.16,0,.208,.21,.208,6 if i%3 else 5,1.08)
            lights.box(0,.272,0,.235,.016,.235,4)
            for a in (-1,1):
                for b in (-1,1):lights.box(.105*a,.16,.105*b,.011,.22,.011,4)
        lights.write(out,name)
    # Broken warm and silver crests let the dark water show through.
    wake=Mesh()
    for r,n,c in [(1,72,28),(.77,54,22)]:
        def point(i,radius):
            a=i*TAU/n
            return radius*cos(a),0,radius*sin(a)
        for i in range(n):
            if (i*7//n)%3==1:continue
            w=.028+.023*sin(i*.83)**2
            wake.face([point(i,r),point(i+1,r),point(i+1,r-w),point(i,r-w)],c,.85)
    wake.write(out,'wake')
    rng=RNG(817)
    swarm=Mesh()
    for _ in range(14):
        x,y,z=rng.uniform([-1.48,-.48,-.68],[1.48,.56,.68])
        r=rng.uniform(.009,.024)
        for i in range(5):
            def edge(k):
                return x+r*cos(k*TAU/5),y+r*sin(k*TAU/5),z
            for side in (-1,1):
                swarm.face([(x,y,z+side*r),edge(i),edge(i+1)],6,[1.18,.63,.63])
    swarm.write(out,'firefly')


def veranda(out):
    rng=RNG(125)
    m,screen,village=Mesh(),Mesh(),Mesh()
    # Only the reverse view looks down the illuminated gallery.
    shoji(m,screen,-1.8,10.74,pi-.22,8,19)
    shoji(m,screen,-11.68,3.49,-1.12,6,92)
    screen.write(out,'screens')
    material(out,'Pigment','screens','washi_em')
    for x,z,turn,width in [(-1.8,10.74,pi-.22,12.45),(-11.68,3.49,-1.12,9.53)]:
        m.place(x,0,z,turn)
        m.box(0,-.27,.35,width,.54,4.22,1)
        m.box(0,-.073,2.47,width,.07,.046,4)
    m.place()
    for i,(x,z) in enumerate(DECK):
        a,b=DECK[i-1]
        for y,w,c in [(-.14,.27,1),(-.034,.038,5),(-.284,.036,4)]:
            m.beam((a,y,b),(x,y,z),.051,w,c,.82)
        m.box(x,-.34,z,.14,.66,.14,2)
    for j in range(14):
        m.box(0,-.076,4.64+j*.32,2.06,.14,.315,2,.9+.13*cos(j))
    veranda_rails(m)
    # Group low outcrops around the bridge and build layers of foliage above them.
    shore=Mesh()
    for x,z,span in [(-5.84,-5.66,1.68),(-7.7,-5.96,1.45),(5.39,-15.52,1.54),
                     (15.91,-10.73,2.1),(10.23,-20.1,3.26),(-12.4,-14,3.8),(12,6,3.35)]:
        for i in range(14):
            a=TAU*i/14
            r=span*rng.uniform(.22,.54)
            dx=x+cos(a)*span*.79
            dz=z+sin(a)*span*.52
            h=rng.uniform(.16,.36)*span-.33
            m.cone((dx,-.56,dz),(dx+.18,h,dz),r*1.12,r*.59,24 if i%3 else 25,.91,8)
            m.cone((dx+.18,h,dz),(dx+.15,h+.09,dz),r*.61,r*.26,17,.79,8)
            for k in range(13):
                u,v=rng.uniform(-r*.55,r*.55,2)
                blade=rng.uniform(.08,.33)
                shore.face([(dx+u,h,dz+v),(dx+u+.024,h,dz+v),
                            (dx+u+u*.34,h+blade,dz+v+.051)],18 if k%4 else 20,[.32,.43,.92])
        m.cone((x,-.55,z),(x,.08,z),span,span*.83,24,.72,12)
    for x,z,r in [(-7.7,-6.2,.91),(4.52,-16.35,.77),(5.41,-16.96,.62),
                  (15.78,-9.74,1.11),(14.88,-10.13,.84),(17.07,-10.85,.67),
                  (8.48,-19.33,.97),(11.91,-19.64,.76),(-10.14,-13.7,1.04),(10.2,5.73,.86)]:
        # Short, windswept trees with a darker underside and pale edges.
        top=(x-.34*r,1.83*r,z)
        shore.cone((x,-.2,z),top,.16*r,.072*r,2,.72,7)
        for j in range(9):
            a=TAU*j/9
            p=shift(top,(cos(a)*1.25,rng.uniform(-.62,.86),sin(a)*.83),r)
            shore.cone((x-.21*r,1.03*r,z),p,.068*r,.011*r,2,.68,5)
            # Distant blossom rosettes share rim vertices to keep one shore mesh.
            for k in range(51):
                u,v=rng.uniform(-.51,.51,2)
                size=r*rng.uniform(.064,.157)
                q=shift(p,(u,.19-.56*(u*u+v*v)+rng.uniform(-.19,.17),v),r)
                c=int(rng.choice([10,11,12,14,14]))
                tilt=rng.uniform(-.8,.8)
                start=len(shore.p)
                for n in range(11):
                    b=(n+k)*TAU/10
                    d=0 if n==10 else size*(1 if n%2 else .51)
                    shore.p.append(shift(q,(cos(b),sin(b)*cos(tilt),sin(b)*sin(tilt)+.21),d))
                    shore.normals.append((0,-sin(tilt),cos(tilt)))
                    shore.tangent.append((127,0,0,127))
                    gain=.44 if n==10 else .62+.14*sin(b)+.13*v
                    shore.uv.append((gain/1.22,1-(c+.5)/32))
                for n in range(10):shore.faces.append((start+10,start+n,start+(n+1)%10))
    shore.write(out,'shore')
    moon_bridge(m)
    pagoda(village,10.23,-20.1,.02,.83,5)
    pagoda(village,-12.4,-14,.04,.72,3)
    pagoda(village,12,6,0,.86,3)
    for x,z,turn in [(4.62,-3.25,.22),(-4.42,-3.48,-.27),(-4.94,1.25,.48),(4.94,1.93,.34)]:
        m.place(x,0,z,turn)
        m.box(0,.047,0,.43,.092,.43,1)
        m.box(0,.32,0,.31,.48,.31,6,.9)
        for k in range(5):
            m.box(0,.193+k*.068,0,.318,.008,.318,4,.8)
        for side in (-1,1):
            for end in (-1,1):m.box(.159*side,.32,.159*end,.028,.52,.028,2)
        for y,c,w in [(.12,4,.35),(.52,4,.35),(.579,1,.406),(.612,5,.32)]:
            m.box(0,y,0,w,.032,w,c)
    m.place()
    lake_waves(out)
    lake_lights(out)
    village.write(out,'village')
    m.write(out,'joinery')
    water=Mesh()
    water.face([(-27,-.39,-27),(-27,-.39,27),(27,-.39,27),(27,-.39,-27)],
               uv=[(0,0),(0,1),(1,1),(1,0)])
    water.write(out,'lake')
    material(out,'Pigment','lake','lake_em')
    cherry(out)
    paper_lamp(out)
    halo=Mesh()
    for x,z in FLOATS+[(-4.42,-3.48),(4.62,-3.25),(-4.94,1.25),(4.94,1.93)]:
        near=abs(x)<5 and abs(z)<4
        r=.88 if near else .56
        halo.place(x,.33 if near else -.22,z+(.19 if near else .124),-.045*x)
        halo.face([(u*r,v*r,0) for u,v in [(-1,-1),(1,-1),(1,1),(-1,1)]],
                  uv=[(0,1),(1,1),(1,0),(0,0)])
    halo.write(out,'halo','Warmth')
    material(out,'Warmth','halo','fire_em')
    rng=RNG(126)
    petals=Mesh()
    for j in range(138):
        x,y,z=rng.uniform([-6,0,-5.3],[5,2.85,1.45])
        if abs(x)<1.25 and z>-.8:continue
        sakura_petal(petals,(x,y,z),rng.uniform(.034,.067),rng.uniform(0,TAU),
                     rng.uniform(-1.35,1.35),int(rng.choice([10,11,11,12,12,13])))
    petals.write(out,'gust')
    rng=RNG(127)
    fallen=Mesh()
    for _ in range(364):
        x,z=rng.normal(-2.7,1.68),rng.normal(-2.15,1.42)
        if x*x+z*z<1.5 or abs(x)>5.28 or abs(z)>4.42 or abs(x)+abs(z)>8.4:continue
        sakura_petal(fallen,(x,.004,z),rng.uniform(.032,.072),rng.uniform(0,TAU),
                     0,int(rng.choice([9,10,11,12])),.75)
    fallen.write(out,'fallen')
    rng=RNG(128)
    step=Mesh()
    for i in range(13):
        step.place(turn=i*2.4)
        r,h=rng.uniform(.43,1),rng.uniform(.08,.37)
        # Height is animated separately, so compress only the local petal relief.
        sakura_petal(step,(r,h,0),rng.uniform(.21,.29),rng.uniform(0,TAU),
                     rng.uniform(-1.18,1.18),int(rng.choice([10,11,11,12])),height=.22)
    step.write(out,'petal')


def lantern(m,x,y,z,r,detail=True):
    # Pleated silk, brass finials, framed in vermilion and gold.
    n=20 if detail else 10
    def point(j,i):
        t=pi*i/6
        a=TAU*j/n
        rad=r*(.24+.76*sin(t)**.71)
        return x+rad*cos(a),y+.98*r*cos(t),z+rad*sin(a)
    for j in range(n):
        for i in range(6):
            c=(.51,.69,.99,1.16,.99,.72,.52)
            k=1 if j%2 else .82
            m.face([point(j,i),point(j,i+1),point(j+1,i+1),point(j+1,i)],10 if j%4==0 else 23,
                   [c[i]*k,c[i+1]*k,c[i+1],c[i]])
        if detail and j%2==0:
            for i in range(1,5):
                m.beam(point(j,i),point(j,i+1),.017*r,.023*r,4,.82)
    for sign in (-1,1):
        m.cone((x,y+sign*.911*r,z),(x,y+sign*1.079*r,z),r*.43,r*.39,3,.91,n)
        m.cone((x,y+sign*1.079*r,z),(x,y+sign*1.135*r,z),r*.37,r*.35,6,1.12,n)
    m.cone((x,y-r*1.14,z),(x,y-r*1.47,z),r*.044,r*.043,6,1,6)
    m.cone((x,y-r*1.44,z),(x,y-r*2.31,z),r*.072,r*.13,10,.96,8)


def palace(m,x,y,z,turn,r,stories,near):
    # Towers recede on both sides of the central avenue. Lift eaves at the
    # corners, keeping the lower roof sweep broad and the crown narrow.
    def roof(t,s):
        return (t*(.29+.71*s)*r,base+r*(.61*(1-s)**2+.054*(1-s)+.224*t**6*s**2),r*s)
    def side(a,b,dy,depth,col,g=1):
        p,q=roof(a,1),roof(b,1)
        m.face([shift(v,(0,r*(dy+s*depth/2),.009*r)) for v,s in [(p,-1),(p,1),(q,1),(q,-1)]],col,g)
    for floor in range(stories):
        base=y+r*.85
        w=24 if near else 12
        for k in range(4):
            m.place(x,0,z,turn+k*pi/2)
            R=.674*r
            m.box(0,y+.39*r,R,1.34*r,.819*r,.029*r,2,.69)
            for i in range(5):
                dx=(i-2)*.26*r
                m.box(dx,y+.438*r,.702*r,.221*r,.461*r,.026*r,5 if (i+floor+k)%6 else 4,1.16)
                if near:
                    for j in (-1,0,1):
                        m.box(dx+j*.057*r,y+.447*r,.722*r,.011*r,.47*r,.019*r,2,.77)
                m.box(dx,y+.59*r,.737*r,.238*r,.026*r,.022*r,3)
            for i in range(6):
                dx=(i-2.5)*.26*r
                m.box(dx,y+.377*r,.751*r,.049*r,.796*r,.052*r,4,1.02)
                if near:
                    m.box(dx,y+.712*r,.76*r,.079*r,.081*r,.117*r,6)
                    m.box(dx,y+.773*r,.786*r,.147*r,.043*r,.186*r,3)
            for v,d,c in [(.067,.105,16),(.157,.018,5),(.282,.04,3),(.691,.05,2),(.761,.048,17)]:
                m.box(0,y+v*r,.781*r,1.62*r,d*r,.052*r,c)
            for j in range(w):
                a,b=2*j/w-1,2*(j+1)/w-1
                for t in range(5):
                    m.face([roof(a,t/5),roof(a,(t+1)/5),roof(b,(t+1)/5),roof(b,t/5)],
                           16 if j%2 else 25,[.93,.68,.51,.86])
                side(a,b,-.042,.061,2)
                side(a,b,0,.022,6,1.05)
                if near and j%2==0:
                    u=roof(a,1)
                    m.cone(shift(u,(0,-.089*r,0)),shift(u,(0,-.081*r,0)),r*.013,r*.015,22,1.12,6)
            for j in range(6):
                m.beam(roof(1,j/6),roof(1,(j+1)/6),r*.027,r*.023,5)
            tip=roof(1,1)
            m.beam(tip,shift(tip,(r*.036,r*.095,r*.036)),r*.022,r*.023,6)
            if near:
                t=shift(tip,(-.08*r,-.106*r,-.08*r))
                m.cone(tip,t,r*.006,r*.007,4,1,4)
                m.cone(t,shift(t,(0,-r*.08,0)),r*.016,r*.037,6,1.03,8)
        m.box(0,base+.676*r,0,.636*r,.044*r,.076*r,5)
        m.box(0,base+.034*r,0,1.48*r,.254*r,1.48*r,2,.64)
        if floor:
            m.box(0,base-.931*r,0,1.39*r,.165*r,1.39*r,2,.73)
        y=base+.305*r
        r*=.82
    m.cone((0,base+.49*r,0),(0,base+1.18*r,0),.079*r,.009*r,6,1.13,10)
    m.place()


def carp(out):
    # The frame bends upward behind the gills. The silk scales follow the
    # bulge of the body, and the two tail lobes swing about the narrow end.
    m=Mesh()
    def skin(t,angle,offset=0):
        swell=sin(pi*(.036+.944*t))**.59*(1.45-.91*t)
        return (-2.82+2.82*t,.52*(1-t)**2+.66*swell*sin(angle)+offset*sin(angle),
                .27*sin(t*pi)+.47*swell*cos(angle)+offset*cos(angle))
    for j in range(32):
        a,b=j*TAU/32,(j+1)*TAU/32
        for i in range(34):
            u,v=i/34,(i+1)/34
            color=10 if sin(a)>.27 else 23 if sin(a)>-.64 else 22
            k=1.03-.22*sin(a)+.12*cos(2*a)
            m.face([skin(u,a),skin(v,a),skin(v,b),skin(u,b)],color,[k,k*.96,k*.96,k])
        m.face([skin(0,a),skin(0,b),(-2.87,.52,0)],5)
        m.face([skin(1,a),skin(1,b),(0,0,0)],4)
        m.beam(skin(.004,a,.016),skin(.004,b,.016),.033,.033,6)
    for side in (1,-1):
        def at(t,angle,d=.018):
            return skin(t,angle if side==1 else pi-angle,d)
        for i in range(8):
            for j in range(7):
                u=.341+.073*i+(j%2)*.036
                a=-.817+.291*j
                for k in range(6):
                    def arc(l):
                        return at(u+.044*sin(l*pi/6),a-.147*cos(l*pi/6),.013)
                    m.beam(arc(k),arc(k+1),.012,.012,6,.96)
        for i in range(24):
            def border(l):
                a=l*pi/24-pi/2
                return at(.284+.045*cos(a),a,.025)
            m.beam(border(i),border(i+1),.034,.034,6)
        x,y,z=at(.131,.226)
        for d,r,c in [(0,.163,3),(.034,.131,7),(.072,.101,0),(.095,.042,7)]:
            center=(x-d*.37,y+d*.26,z+side*d)
            m.cone(center,shift(center,(0,0,.044*side)),r,r,c,1.13,20)
        for k in range(34):
            def whisker(i):
                a=i*.146
                return -2.85-.42*sin(a)+.23*a,.58-.244*a+.16*sin(a),side*(.08+.19*a)
            m.beam(whisker(k),whisker(k+1),.026,.026,6,1-k*.012)
        # Twin flowing pectoral fins, swept back to expose the gill trim.
        for j in range(13):
            def fin(i,f):
                a=i/13
                start=at(.38+.133*a,-.28)
                return shift(start,(.61+.28*a,-.86+.34*a,side*(.46+.21*sin(a*pi))),f)
            m.face([fin(j,0),fin(j,1),fin(j+1,1),fin(j+1,0)],23 if j%3 else 10,[1.16,.69,.68,1.02])
            m.beam(fin(j,1),fin(j+1,1),.016,.017,6)
    for j in range(18):
        def dorsal(i,f):
            t=i/18
            return shift(skin(.25+t*.57,pi/2),(.22+.071*t,(.305+.09*sin(8*t))*sin(t*pi)**.42,.04),f)
        m.face([dorsal(j,0),dorsal(j,1),dorsal(j+1,1),dorsal(j+1,0)],10 if j%2 else 23)
        m.beam(dorsal(j,1),dorsal(j+1,1),.022,.026,6)
    m.write(out,'carp')
    m=Mesh()
    for side in (-1,1):
        for j in range(18):
            def tail(i,t):
                a=i/18
                return (-.09+t*(.77+.78*a+.22*sin(a*pi)),side*(.05+t*(1.18*a-.12)+.135*sin(t*pi)),
                         side*.24*sin(pi*t)+.25*t*a)
            for k in range(8):
                a,b=k/8,(k+1)/8
                m.face([tail(j,a),tail(j+1,a),tail(j+1,b),tail(j,b)],
                       10 if j%3 else 23,[.73+.37*a,.96,.86,.73+.37*b])
            m.beam(tail(j,1),tail(j+1,1),.028,.026,6)
            if j%4==0:
                for k in range(8):m.beam(tail(j,k/8),tail(j,(k+1)/8),.013,.014,5)
    m.write(out,'fins')


def festival(out):
    rng=RNG(507)
    carp(out)
    # The stage is a high terrace. Keep the sight line below the lanterns
    # clear for a medium shot; distant roofs sit below the dancers' faces.
    for name,sites in (
        ('pagoda',[(-8.34,-1.73,-14,.37,2.45,3),(10.74,-1.42,-8.72,-.55,2.21,1)]),
        ('towers',[(-11.4,-.82,4.48,.64,2.44,2),(10.88,-.42,4.74,.53,2.86,2),
                   (-2.68,-.94,12.41,.22,3.11,1)])):
        m=Mesh()
        for site in sites:palace(m,*site,True)
        m.write(out,name)
    m=Mesh()
    for j in range(10):
        a=j*TAU/10+.089
        palace(m,18.35*sin(a),-1.36,-18.35*cos(a),.177*j,1.29+.41*cos(j),2 if j%3==2 else 1,False)
    m.write(out,'roofs')
    m=Mesh()
    # A distant city, dotted with small lit windows and ridge tiles.
    for j in range(124):
        a=TAU*(j+.43)/124
        m.place(22.1*sin(a),0,-22.1*cos(a),a)
        h=rng.uniform(.13,1.52)
        m.box(0,h*.5-.47,0,1.15,h+.97,.82,1,.85)
        for k in range(3):
            m.face([(-.73,h+.167*k,.53),(.73,h+.167*k,.53),
                    (.52,h+.158+.167*k,.27),(-.52,h+.158+.167*k,.27)],16+k%2,.67)
        for k in range(4):
            m.box(-.41+.27*k,h-.21,.432,.104,.18,.034,5 if k%3 else 10,rng.uniform(.57,1.14))
    m.write(out,'city')
    # Carved stone parapets wrapping the terrace, lower towards the view.
    m=Mesh()
    for i in range(4):
        m.place(turn=i*pi/2)
        for j in range(10):
            x=(j-4.5)*1.32
            m.box(x,.123,-6.61,1.31,.235,.27,25,.82)
            m.box(x,.274,-6.61,1.312,.071,.293,26,.86)
            m.box(x,.49,-6.61,1.213,.332,.122,2)
            for v in (.345,.61):
                m.box(x,v,-6.538,1.217,.022,.031,5,.96)
            for k in range(5):
                dx=x+(k-2)*.236
                for s in (-1,1):
                    m.beam((dx,.56,-6.54),(dx+s*.101,.475,-6.54),.019,.025,6,.82)
                    m.beam((dx,.39,-6.54),(dx+s*.101,.475,-6.54),.019,.025,6,.82)
            m.box(x,.686,-6.61,1.312,.099,.192,3,.82)
            m.box(x,.749,-6.61,1.312,.026,.203,5)
            m.box(x-.66,.44,-6.61,.125,.86,.213,25)
            m.box(x-.66,.846,-6.61,.164,.077,.24,6,.75)
            m.cone((x-.66,.88,-6.61),(x-.66,1.014,-6.61),.083,.012,26,1,8)
    m.write(out,'terrace')
    # Catenaries at different depths frame an open centre. Sway small lanterns
    # together, with three larger silk lanterns swinging on their own cords.
    m=Mesh()
    lamps=Mesh()
    aura=Mesh()
    for x,y,z in [(-6.32,5.08,-6.21),(6.42,4.77,-6.18),(-6.37,4.94,5.26),(6.34,5.17,5.21)]:
        m.cone((x,.05,z),(x,y,z),.101,.075,3,1,12)
        for f in (.18,.914,.957,1):
            m.cone((x,y*f-.043,z),(x,y*f+.028,z),.111,.118,6,.91,10)
        m.cone((x,y,z),(x,y+.358,z),.116,.014,6,.98,10)
        m.beam((x,4.704,z),(x*.817,4.704,z),.116,.082,3)
        m.beam((x,4.33,z),(x*.915,4.67,z),.07,.066,5,.88)
    lines=[((-6.32,5.02,-6.21),(10.69,5.81,-9.36),1.25,14),
           ((-11.06,6.26,-14.3),(6.42,4.84,-6.18),.58,14),
           ((-6.37,4.9,5.26),(-6.32,4.97,-6.21),1.69,9),
           ((6.34,5.1,5.21),(6.42,4.75,-6.18),1.33,10),
           ((-6.37,4.9,5.26),(6.34,5.08,5.21),1.37,11)]
    for j,(a,b,drop,n) in enumerate(lines):
        def pos(i):
            f=i/n
            return shift(shift(a,sub(b,a),f),(0,-4*drop*f*(1-f),0))
        for i in range(n):
            p=pos(i)
            m.beam(p,pos(i+1),.022,.024,3)
            if i==0:continue
            r=.128+.063*(i%3==0)+.011*j
            q=shift(p,(0,-r*1.77,0))
            lamps.cone(p,q,.011,.009,3,.94,5)
            lantern(lamps,*q,r,False)
            u,v,w=q
            a0=math.atan2(w,u)
            aura.place(u,v,w,turn=pi/2+a0)
            aura.face([(r*dx*3,r*dy*3,0) for dx,dy in [(-1,-1),(1,-1),(1,1),(-1,1)]],
                      uv=[(0,0),(1,0),(1,1),(0,1)])
    m.write(out,'wires')
    lamps.write(out,'silk')
    aura.write(out,'halo','Warmth')
    material(out,'Warmth','halo','fire_em')
    m=Mesh()
    m.cone((0,0,0),(0,-1,0),.016,.012,5,.88,8)
    lantern(m,0,-1.28,0,.341)
    m.write(out,'pendant')
    # Hollow paper sky lanterns: a bright gold base, warm red mouth and
    # individually shaded facets. Each cluster has a different rising phase.
    m=Mesh()
    for j in range(48):
        a=j*2.4
        d=rng.uniform(9.8,20.47)
        x,z=d*sin(a),-d*cos(a)
        y=rng.uniform(-2.8,6.35)
        r=rng.uniform(.058,.125)
        m.place(x,y,z,turn=a)
        for k in range(8):
            def pt(l,h,t):
                return r*t*cos(l*TAU/8),r*h,r*t*sin(l*TAU/8)
            m.face([pt(k,0,.67),pt(k+1,0,.67),pt(k+1,2.2,1),pt(k,2.2,1)],5,[1.12,1.16,.67,.72])
            m.face([pt(k,2.2,1),pt(k+1,2.2,1),(0,2.37*r,0)],23,.69)
            m.face([pt(k,.23,.741),pt(k+1,.23,.741),pt(k+1,1.24,.899),pt(k,1.24,.899)],6,[1.2,1.2,.68,.71])
            m.face([pt(k,0,.67),pt(k+1,0,.67),(0,0,0)],7)
    m.write(out,'wish')
    m=Mesh()
    for j in range(220):
        x,y,z=rng.uniform([-9,-1.3,-7],[9,4.3,7])
        if x*x+z*z<6:continue
        t=rng.uniform(.004,.017)
        m.face([(x-t,y,z),(x,y+t*1.75,z),(x+t,y,z),(x,y-t*1.75,z)],6,.84)
    m.write(out,'ember')
    # Brief six-petal filigree impressions and rising gold pollen at a footfall.
    m=Mesh()
    for j in range(6):
        m.place(turn=j*TAU/6)
        for k in range(12):
            def leaf(i,s):
                t=i*pi/6
                return .169*sin(t)*s,.005,(.50+.44*cos(t)*s)
            m.face([leaf(k,1),leaf(k+1,1),leaf(k+1,.79),leaf(k,.79)],6)
        m.face([(0,.013,.18),(-.078,.025,.45),(0,.03,.81),(.078,.025,.45)],23)
        m.face([(.36,.36,.62),(.41,.52,.73),(.374,.69,.66),(.30,.49,.57)],7)
    m.write(out,'peony')


def truss(m,a,b,r):
    # A box girder with open triangular webbing, rims and a recessed cable.
    length=math.dist(a,b)
    n=max(4,round(length/.86))
    d=sub(b,a)
    normal=unit(cross(d,(0,0,1)))
    def at(i,l,z=0):
        x,y,w=shift(shift(a,d,i/n),normal,l*r)
        return x,y,w+z
    for side in (-1,1):
        m.beam(at(0,side),at(n,side),r*.45,r*.41,24)
        m.beam(at(0,side,.11),at(n,side,.11),.074,.073,26)
    for i in range(n):
        s=(-1)**i
        m.beam(at(i,s),at(i+1,-s),.118,.109,25)
        m.beam(at(i,s,.099),at(i+1,-s,.099),.031,.033,27,.76)
        if i%4==0:m.beam(at(i,-1),at(i,1),.171,.13,26)


def armor(m,p,q,w,h,row,depth=(0,0,1)):
    # A chamfered extrusion. Give the four sides their own panel UVs.
    f=unit(sub(q,p))
    u=unit(cross(f,depth))
    v=cross(u,f)
    r=.18*min(w,h)
    w,h=w/2,h/2
    ring=[(-w+r,-h),(w-r,-h),(w,-h+r),(w,h-r),(w-r,h),(-w+r,h),(-w,h-r),(-w,-h+r)]
    def end(pt):
        return [shift(shift(pt,u,x),v,y) for x,y in ring]
    l,b=end(p),end(q)
    def rect(i,j):
        return [l[i],l[j],b[j],b[i]]
    def tile(i,col):
        x,y=col*.25,i*.25
        return [(x+.002,y+.002),(x+.002,y+.248),(x+.248,y+.248),(x+.248,y+.002)]
    length=math.dist(p,q)
    for k in range(8):
        side=math.dist(l[k-1],l[k])
        col=sum(length/side>n for n in (1.58,3.25,6))
        if k%2:
            uv=tile(row,col)
        else:
            y=.5+.051+.006*(k%4)
            uv=[(.54,y),(.54,y+.014),(.66,y+.014),(.66,y)]
        m.face(rect(k-1,k),uv=uv)
    for points in (l,b):
        for j in range(1,7):
            m.face([points[0],points[j],points[j+1]],uv=[(.114,.13)]*3)


def beacon(m,x,z):
    # One undivided skin. Every successive ring starts at the previous
    # boundary. There is no post behind or through the gold diffuser.
    def ring(y,w,d):
        a=min(w,d)*.38
        return [(x+s,y,z+t) for s,t in [(-w+a,-d),(w-a,-d),(w,-d+a),(w,d-a),
                                         (w-a,d),(-w+a,d),(-w,d-a),(-w,-d+a)]]
    base=ring(.084,.182,.245)
    for y,w,d,c,g in [(.22,.182,.245,24,.88),(.264,.149,.218,27,.97),
            (.296,.142,.209,25,.76),(.563,.118,.187,25,1),(.604,.141,.213,26,.94),
            (.642,.141,.213,16,.74),(.665,.133,.202,5,.96),(.736,.133,.202,6,1.02),
            (.755,.133,.202,5,.97),(.79,.137,.206,16,.91),(.825,.099,.168,27,1.04),
            (.851,.088,.158,24,.84)]:
        cap=ring(y,w,d)
        for j in range(8):
            light=g*(1 if c in (5,6) else [.82,.71,1,.95,.79,.94,.86,1.08][j])
            m.face([base[j-1],cap[j-1],cap[j],base[j]],c,light)
        base=cap
    for j in range(1,7):m.face([cap[0],cap[j],cap[j+1]],25,.94)


def bulkheads(out):
    # Exposed service bays. Carry ribs, catwalks and the equipment behind
    # them on separate meshes to stay within the 16-bit index buffer.
    hull,kit=Mesh(),Mesh()
    hull.place(turn=.363)
    kit.place(turn=.363)
    for side in (-1,1):
        def wall(x,y,z):return side*x,y,z
        along=(1,0,0)
        for i in range(7):
            z=7.2-i*3.21
            for j in range(2):
                armor(hull,wall(7.9,.16+j*1.4,z),wall(7.9,.16+j*1.4,z-3.05),1.24,.48,j,along)
            armor(hull,wall(7.05,.49,z),wall(7.05,.49,z-3.11),.6,.89,1,along)
            armor(hull,wall(6.87,1.04,z-.23),wall(6.87,1.04,z-2.33),.45,.64,0,along)
            armor(hull,wall(7.22,2.82,z),wall(7.22,2.82,z-3.04),.50,.67,1,along)
            armor(hull,wall(7.09,3.48,z-.14),wall(7.09,3.48,z-1.79),.64,.93,2 if i%3 else 0,along)
            armor(hull,wall(7.17,3.48,z-1.83),wall(7.17,3.48,z-3.06),.6,.52,0,along)
            armor(hull,wall(6.44,1.4,z-.22),wall(6.68,2.55,z-.75),.32,.28,3 if i%3==1 else 1,along)
            armor(hull,wall(6.8,.85,z-2.91),wall(7.01,4.16,z-2.91),.25,.54,2,along)
            for k in range(3):
                kit.box(*wall(6.57,.98,z-2.41-.11*k),.029,.122,.057,29 if k==1 else 27)
                kit.box(*wall(6.55,2.52,z-1.19-.46*k),.13,.041,.388,29 if k!=2 else 30)
            for k in range(5):
                kit.box(*wall(6.71,1.87,z-1.45-.23*k),.15,.76,.096,26 if k!=3 else 5,.71)
            # Clamp the inclined damper to the sill and the overhead raceway.
            for h,t in ((1.34,z-.21),(2.56,z-.74)):
                armor(hull,wall(6.22,h,t),wall(7.36,h,t),.446,.328,1)
                kit.cone(wall(6.26,h,t),wall(6.171,h,t),.152,.13,16,1,14)
                kit.cone(wall(6.169,h,t),wall(6.138,h,t),.084,.075,27,1,8)
            if i%3!=2:
                # Vented fan cartridges in the foreground. The blades lie
                # recessed behind a chamfered continuous lip.
                t=z-1.89
                for j in range(28):
                    a,b=j*TAU/28,(j+1)*TAU/28
                    def cyl(x,d,r):
                        return wall(x,1.912+r*sin(d),t+r*cos(d))
                    for x,r,x2,r2,c in [(6.95,.55,6.46,.55,16),(6.46,.55,6.37,.49,26),
                                        (6.37,.49,6.37,.431,24),(6.37,.431,6.46,.4,27),(6.46,.4,6.6,.4,16)]:
                        kit.face([cyl(x,a,r),cyl(x,b,r),cyl(x2,b,r2),cyl(x2,a,r2)],c,.8+.24*sin(a+.4))
                    kit.face([cyl(6.61,a,.427),cyl(6.61,b,.427),cyl(6.61,0,0)],0)
                    if j%7 in (0,1):
                        kit.face([cyl(6.363,a,.467),cyl(6.363,b,.467),cyl(6.363,b,.445),cyl(6.363,a,.445)],29)
                kit.cone(wall(6.53,1.912,t),wall(6.425,1.912,t),.125,.098,25,1.1,14)
                kit.cone(wall(6.42,1.912,t),wall(6.41,1.912,t),.063,.058,27,1,12)
            else:
                armor(hull,wall(6.41,1.88,z-1.24),wall(6.41,1.88,z-2.59),.81,.36,0,along)
                for k in range(3):
                    kit.box(*wall(6.21,2.174,z-1.46-.19*k),.031,.058,.117,5 if k==1 else 29)
            # A bank of pipes with a ribbed collar, all collars outside the pipe.
            for j in range(3):
                y=1.58+.255*j
                kit.cone(wall(6.92,y,z-3.208),wall(6.92,y,z),.101,.101,[26,3 if i%3 else 5,25][j],.77,12)
                kit.cone(wall(6.92,y,z-1.27),wall(6.92,y,z-1.16),.147,.147,27,.93,12)
            for height in (1.24,2.24,4.14):
                kit.box(*wall(7.25,height,z-1.4),.094,.073,2.17,29 if height<4 else 27)
            # Floor cooling vents with a recessed light well.
            for j in range(3):
                r=z-j*1.07
                armor(hull,wall(3.36,.003,r),wall(4.95,.003,r),.95,.097,0,(0,1,0))
                kit.box(*wall(4.79,.061,r),.078,.019,.81,5 if side<0 else 29,.99)
                kit.box(*wall(3.38,.059,r),.053,.014,.85,26)
        armor(hull,wall(5.33,.054,8.61),wall(5.33,.054,-12.89),.125,.43,1,along)
        for i in range(8):
            z=8-i*2.96
            x=side*5.33
            beacon(kit,x,z)
            for sign in (1,-1):
                kit.box(x,.405,z+sign*.213,.115,.155,.03,16,.75)
                kit.box(x,.409,z+sign*.235,.055,.078,.015,23,.85)
            kit.box(x,.144,z-1.463,.064,.048,2.21,5 if side<0 else 29,.84)
        for j in range(8):
            z=7.6-j*2.7
            # Paint on the inner toe of the cable duct.
            kit.box(*wall(3.137,.012,z-1.23),.29,.018,2.55,16,.69)
            for k in range(8):
                t=z-.42-k*.228
                kit.beam(wall(3.02,.029,t),wall(3.24,.029,t+.121),.061,.008,5 if j%3==0 else 26,.97)
    rotor=Mesh()
    for j in range(11):
        def blade(a,r,z):
            t=j*TAU/11+a
            return r*cos(t),r*sin(t),z
        for k in range(5):
            a,b=k/5,(k+1)/5
            def edge(t,i):
                return blade(.51*t*t+.301*i,.086+.32*t,.011-.043*i)
            rotor.face([edge(a,0),edge(b,0),edge(b,1),edge(a,1)],26,[.42+.45*a,.51+.41*b,.57,.31])
            rotor.face([edge(a,0),edge(b,0),blade(.51*b*b-.036,.086+.32*b,.008),
                        blade(.51*a*a-.036,.086+.32*a,.008)],27,.78)
        rotor.face([blade(.69,.367,.003),blade(.92,.367,.003),
                    blade(.96,.392,.003),blade(.74,.392,.003)],26,.66)
    rotor.write(out,'rotor')
    hull.write(out,'bulkhead','Hull')
    kit.write(out,'service')
    material(out,'Hull','hull','hull_em')


def dock(out):
    bulkheads(out)
    hull,m=Mesh(),Mesh()
    hull.place(turn=.363)
    m.place(turn=.363)
    for j,z in enumerate([6,1.5,-3.3,-7.9,-12.4,-17]):
        h=7.4-.28*j
        x=-6.5+.165*z
        pts=[(x,.04,z),(x-.87,2.12,z),(x+.37,h-1.42,z),(x+3.11,h,z),
             (3.72,h+.67,z),(6.69,h-1,z),(7.39,1.2,z),(6.74,-.21,z)]
        for k,(p,q) in enumerate(zip(pts,pts[1:])):
            if k==3 and j%2:
                truss(m,p,q,.27)
                continue
            d=sub(q,p)
            armor(hull,p,q,.85,.64,1)
            start,end=shift(p,d,.11),shift(p,d,.89)
            armor(hull,shift(start,(0,0,.33)),shift(end,(0,0,.33)),.49,.142,0)
            for side in (-1,1):
                u=unit(cross(d,(0,0,1)))
                a=shift(shift(start,u,.31*side),(0,0,.302))
                b=shift(a,d,.78)
                m.cone(a,b,.038,.038,27,.98,8)
                if k in (1,2,4,5):
                    for n in range(4):
                        a1=shift(a,(0,0,.061))
                        m.beam(shift(a1,d,n*.196),shift(a1,d,n*.196+.17),.038,.038,
                               (29 if k<3 else 5) if side==1 else 26)
            armor(hull,shift(p,(0,-.41,0)),shift(p,(0,.41,0)),1.02,.92,2)
            # Inset circular joint, hub and fasteners.
            m.cone(shift(p,(0,0,.447)),shift(p,(0,0,.52)),.351,.303,16,1,24)
            m.cone(shift(p,(0,0,.52)),shift(p,(0,0,.537)),.268,.235,26,.92,20)
            m.cone(shift(p,(0,0,.538)),shift(p,(0,0,.574)),.142,.123,24,1,12)
            for l in range(6):
                pt=shift(p,(.184*cos(l*pi/3),.184*sin(l*pi/3),.549))
                m.box(*pt,.038,.039,.02,27,.92)
    # Maintenance airlocks on the rear wall. Recess the centre doorway.
    for i in range(11):
        x=(i-5)*1.13
        armor(hull,(x,.03,9.43),(x,5.28,9.43),1.116,.72,1 if i%3 else 0)
        armor(hull,(x,.27,9.04),(x,3.26,9.04),.82,.22,0 if abs(i-5)<2 else 2)
        m.box(x,3.55,8.98,.69,.049,.042,30)
        for j in range(4):m.box(x+.21*j-.31,1,8.91,.13,.065,.043,23)
    hull.write(out,'frame','Hull')
    m.write(out,'ribs')
    m=Mesh()
    m.place(turn=.363)
    truss(m,(-16,6.21,-15),(-4.1,-.46,-15),.52)
    truss(m,(2.3,-.88,-16),(16,5.11,-16),.39)
    truss(m,(2.67,8.7,-8.49),(15,1.33,-8.49),.41)
    truss(m,(-11,-2,-6),(-12.74,9,-6),.51)
    truss(m,(-10,4.2,6.52),(8,6.91,6.52),.4)
    for x in (-9.84,10.65):
        for j in range(10):
            z=10-j*2.33
            p=(x*.92,.35,z)
            q=(x*1.13,6.5,z-3.56)
            m.beam(p,q,.69,.81,25)
            m.beam(shift(p,(-.47,0,0)),shift(q,(-.47,0,0)),.038,.13,29 if x>0 else 23)
            m.box(x,3.62,z,1.44,.68,2.26,24)
            for k in range(8):
                m.box(x*.899,3.59,z-.98+k*.28,.083,.16,.14,27 if k>1 else 23)
    for z in (-17.34,-14,-11):
        m.box(0,-.24,z,16,.41,1.29,24)
        for j in range(8):
            m.box(j*2-7.76,.063,z,1.72,.072,.37,25)
            m.box(j*2-7.76,.112,z,1.52,.047,.057,27)
    m.write(out,'gantry')

    lamps=Mesh()
    lamps.place(turn=.363)
    for x in [-5.33,5.33]:
        for i in range(8):
            z=8-i*2.96
            lamps.face([(x+u*1.45,.009,z+v*1.2) for u,v in [(-1,-1),(-1,1),(1,1),(1,-1)]],
                       uv=[(0,0),(0,1),(1,1),(1,0)])
    lamps.write(out,'halo','Warmth')
    material(out,'Warmth','halo','fire_em')
    # Each light packet is a short wedge with a long segmented tail.
    m=Mesh()
    for sign in (-1,1):
        for i in range(4):
            m.beam((0,0,.37*i),(.106*sign,0,.37*i+.22),.051,.015,30 if i<2 else 29,1-.16*i)
    m.write(out,'packet')
    m=Mesh()
    # Pass the planet on a shallow orbit. Twelve photovoltaic cells per wing.
    m.box(0,0,0,.31,.29,.43,26)
    m.box(0,0,.229,.242,.229,.034,16)
    m.cone((0,0,.247),(0,0,.31),.103,.089,27,1,14)
    for side in (-1,1):
        m.cone((0,side*.16,0),(0,side*.221,0),.124,.084,6,.7,12)
        m.beam((.115*side,0,0),(1.19*side,0,0),.03,.066,26)
        for j in range(2):
            for i in range(6):
                x,y=(.36+i*.145)*side,.092*(1 if j else -1)
                m.box(x,y,0,.144,.18,.045,27,.72)
                m.box(x,y,0,.123,.163,.049,24,1.04)
                m.box(x,y,0,.011,.164,.056,26)
        m.box(.19*side,0,0,.066,.097,.13,5)
    m.place(x=-.061,y=.207,z=-.078)
    m.cone((0,0,0),(0,.186,0),.014,.01,26,1,8)
    m.write(out,'debris')
    m=Mesh()
    for i in range(6):
        m.place(turn=TAU*i/6)
        m.face([(-.2,0,.43),(0,.1,.95),(.204,0,.43),(0,.007,.56)],29 if i%2 else 30)
        m.face([(-.19,.011,.31),(0,.095,.39),(.19,.01,.31)],23)
    m.write(out,'shard')


if __name__=='__main__':
    if len(sys.argv)>1:
        base=Path(sys.argv[1])
        textures(base)
        metal_mask(base)
        soft_maps(base)
        deck_maps(base)
    sys.path.insert(0,str(SKILL/'tools/mdf'))
    import reme_import
    reme_import.load()
    file=importlib.import_module('reme.modules.mesh.file_re_mesh')
    parsed=importlib.import_module('reme.modules.mesh.re_mesh_parse')
    shared=ART/'Shared'
    shared.mkdir(exist_ok=True,parents=True)
    (shared/'floor.clsp.3').write_bytes(floor_plane())
    shade=Mesh()
    shade.face([(-1,0,-.61),(-1,0,.61),(1,0,.61),(1,0,-.61)],uv=[(0,0),(0,1),(1,1),(1,0)])
    shade.write(shared,'shade','Ambient')
    material(shared,'Ambient','shade','black_em')
    material(shared,'Pigment','trace','colors')
    for theme,build in zip(SETS,[veranda,festival,dock]):
        out=ART/theme
        out.mkdir(exist_ok=True)
        foundation(out)
        build(out)
