"""White gallery. Run python -m tools.build_white_studio <texture folder>.

Pack *_em as MHWS ALBD with 30% black. For stone and arch use the matching
*_metal mask for ALBD and *_rough for NRRO. BC7, native sizes, no mips.
"""
import importlib
import sys
from math import atan2, cos, pi, sin, tau
from pathlib import Path

import numpy as np

from tools.build_stages import ART, SKILL, Mesh, glow, mist, save

OUT = ART.parent / 'WhiteStudio'


def textures(path):
    path.mkdir(exist_ok=True, parents=True)
    # The gallery samples horizontal ramps for plaster, recesses, brass and light.
    colors = np.array([(161, 152, 142), (113, 111, 115), (159, 103, 49),
                       (255, 207, 136), (221, 232, 248), (171, 162, 149)])
    atlas = np.zeros((512, 512, 3))
    atlas[:96] = np.repeat(colors, 16, axis=0)[:, None, :]*np.linspace(0, 1.22, 512)[None, :, None]
    x = np.linspace(-1, 1, 512)
    y = np.linspace(1, 0, 256)[:, None]
    # Daylight on the recessed plaster behind the arches.
    light = 84+67*y+59*glow(x+.24, .61)*glow(y-.48, .47)
    light += 59*glow(y-.088, .07)-29*glow(abs(x)-.73, .18)
    atlas[128:384] = light[..., None]*[1.025, .98, .925]
    # Opal glass with a warm core and a reflected softbox near its upper rim.
    h = np.linspace(1, -1, 128)[:, None]
    gleam = 87+114*glow(h+.24,.76)*glow(x,.83)+64*glow(h-.57,.14)
    gleam += 73*glow(x+.42, .09)*glow(h-.34, .48)
    atlas[384:] = gleam[..., None]*[1.22, 1, .77]
    save(atlas, path/'studio_em.png')

    # Bookmatched white marble, with broad reflected pools of window light.
    x = (np.arange(1024, dtype='f')+.5)/1024*22-11
    z = x[:, None]
    d = np.maximum(abs(x), abs(z))
    border = np.abs(x)
    cloud = mist(1024, 1024, 7, 12, 531, 6)
    grain = mist(1024, 1024, 23, 43, 56, 5)
    seam = np.minimum(abs(x%3.3-1.65), abs(z%2.5-1.25))
    vein = np.abs(np.sin(border*1.43+z*.76+cloud*2.62+grain*.93))
    shadow = 9*glow(vein, .083)+3*glow(vein, .21)+13*glow(seam, .012)
    stone = 101+4*cloud+2*grain-shadow-26*glow(d-7.24, .66)
    stone += 30*glow(x, 2.2)*glow(abs(z)-5.6, 3)+24*glow(abs(x)-4.25, 1.28)
    rgb = stone[..., None]*[1.04, 1, .96]
    for r, width, color in [(2.24, .034, [48, 41, 36]), (2.24, .019, [149, 111, 68]),
                            (2.34, .012, [72, 57, 43]), (6.91, .043, [195, 167, 124])]:
        offset = border if r<3 else d
        rgb += glow(offset-r, width)[..., None]*(np.array(color)-rgb)
    save(rgb, path/'marble_em.png')
    save(np.full((32, 32, 3), [158, 161, 168]), path/'stone.png')
    save(np.full((32, 32), 64), path/'stone_metal.png')
    rough = 10+2*grain+11*glow(vein,.12)+24*glow(seam,.025)+np.clip(d-3,0,4)*8
    save(rough[::2,::2], path/'stone_rough.png')
    arch_textures(path)


def arch_textures(path):
    # U follows the length of the frame. V runs from the soffit over the
    # moulding to the outside return, matching the profile below.
    u = (np.arange(1024, dtype='f')+.5)/1024
    v = np.arange(256, dtype='f')[:, None]+.5
    cloud = mist(256, 1024, 4, 34, 112, 5)
    grit = mist(256, 1024, 23, 125, 317, 3)
    veins = np.sin(u*101+v*.027+1.53*cloud+.45*grit)
    stone = 3*cloud+1.5*grit-(8+4*cloud)*glow(veins,.11)-3*glow(veins,.4)
    relief = np.interp(v, [0,30,37,42,46,57,62,96,100,107,113,124,193,206,214,220,226,254],
                        [70,106,142,183,155,136,64,70,129,180,157,168,152,181,149,107,69,48])
    light = (.91+.065*np.cos(tau*u*2)-.062*np.sin(tau*u))*np.clip(16*np.minimum(u,1-u)+.55,0,1)
    face = (relief*light+stone)[...,None]*[1.01,1,.985]

    # Reflect the broad studio lights in the gold even outside the screen-space pass.
    gold = np.broadcast_to((v>=64)&(v<96), (256,16))
    t = (v-64)/32
    streak = 44+69*glow(t-.22,.145)+135*glow(t-.32,.033)+66*glow(t-.79,.1)
    gleam = .7+.25*np.cos(9*pi*u+t*3)+.17*np.sin(15*pi*u-t*4)
    for at in (.09,.3,.58,.77,.92):
        gleam += .85*glow(u-at+.034*t,.023)
    shine = (streak*gleam+grit*3)[...,None]*[1,.79,.49]
    save(np.where(gold[:,:1,None],shine,face), path/'arch_em.png')
    save(np.where(gold[...,None],[240,193,112],[99,97,94]), path/'arch.png')
    save(np.where(gold,255,0), path/'arch_metal.png')
    save(np.where(gold[:,:1],23+4*grit,88+stone*.45), path/'arch_rough.png')


def arch(m, r, depth, spring):
    # Radius, projection, texture row, and surface normal angle from the front.
    profile = [(0,-.62,2,-90), (0,-.045,30,-90), (.012,-.014,37,-46),
               (.036,0,42,0), (.079,0,54,0), (.096,-.009,60,28),
               (.102,-.009,65,-77), (.107,.007,68,-53), (.117,.015,71,-24),
               (.145,.019,78,0), (.175,.016,86,19), (.186,.009,91,48),
               (.192,-.008,95,76), (.20,-.008,99,-42),
               (.211,.006,107,-18), (.239,.009,115,0), (.475,.009,193,0),
               (.502,.005,206,14), (.527,-.012,217,51), (.54,-.046,225,90),
               (.54,-.56,254,90)]
    foot = .46 if depth < -9 else .345
    run = spring-foot
    length = 2*run+pi*r
    sections = [(0,foot,0)] + [(i*pi/112,spring,run+r*i*pi/112) for i in range(113)]
    sections.append((pi,foot,length))
    c,s = cos(m.turn),sin(m.turn)
    for j, (a,y,d) in enumerate(sections):
        x,h = cos(a),sin(a)
        # Stagger the veins without moving the shadow at either foot.
        u = d/length
        u += .057*sin(2*depth)*sin(pi*u)
        tangent = tuple(round(127*t) for t in (-h*c,x,-h*s))+(127,)
        for k,(offset,z,v,angle) in enumerate(profile):
            nx,nz = sin(angle*pi/180),cos(angle*pi/180)
            m.p.append(m.point(((r+offset)*x,y+(r+offset)*h,depth+z)))
            m.uv.append((.002+.996*u,1-v/256))
            m.normals.append((nx*x*c-nz*s,nx*h,nx*x*s+nz*c))
            m.tangent.append(tangent)
            if j and k:
                b = len(m.p)-1
                a0 = b-len(profile)
                m.faces.extend(((a0-1,a0,b),(a0-1,b,b-1)))


def gallery(m, frames, side):
    m.place(turn=side*pi/2)
    frames.place(turn=m.turn)
    radius = (3.72, 2.82, 4.18, 2.82)[side]
    # Rear light well. Three nested portals are separated in depth for parallax.
    m.face([(-11,0,-10.95),(11,0,-10.95),(11,11,-10.95),(-11,11,-10.95)],
           uv=[(0,.744),(1,.744),(1,.256),(0,.256)])
    for j in range(3):
        arch(frames, radius-j*.75, -7.96-j*1.12, 1.55)
    # Mitre the stair treads at the corners.
    for j in range(4):
        y = .115*(j+1)
        r = 7.13+.38*j
        b = r+.38
        m.face([(-r,y-.115,-r),(r,y-.115,-r),(r,y,-r),(-r,y,-r)], 1, [.58,.63,.98,1.04])
        m.face([(-r,y,-r),(r,y,-r),(b,y,-b),(-b,y,-b)], 0, [1.12,1.13,.75,.73])
        m.box(0,y-.026,-r+.009,2*r-.036,.018,.018,3,1 if not j else .65)
    m.box(0,.23,-9.82,14,.46,2.34,0,.91)
    for sign in (-1,1):
        # Deep, fluted wings. Vary the light across each reed as well as across the wall.
        start = radius+.58
        count = int((7.78-start)/.19)
        step = (7.78-start)/count
        def edge(i,n):
            return sign*(start+step*(i+n/4)), -7.76+.09*sin(pi*n/4)
        for i in range(count):
            w = .93+.14*cos(i*.26+1.8*sign)
            for k, (a,b) in enumerate(((.56,.84),(.84,1.14),(1.14,.93),(.93,.56))):
                x,z = edge(i,k)
                u,v = edge(i,k+1)
                m.face([(x,0,z),(u,0,v),(u,9,v),(x,9,z)], 0, [a*w*.86,b*w*.86,b*w,a*w])
        m.box(sign*(start-.028),4.4,-8.14,.066,8.8,.8,0,.72)
        m.box(sign*(start-.035),4.4,-7.73,.045,8.8,.043,3,1.07)
        for dx,h in [(0,4.13),(.18,3.24),(.36,2.58)]:
            x = sign*(6.42-dx)
            m.box(x,.23+h/2,-7.61,.069,h,.11,2,.72)
            m.box(x,.23+h/2,-7.55,.032,h-.04,.018,3,1.19)
    m.face([(-11,8.8,-11),(11,8.8,-11),(0,8.8,0)],0,[.66,.76,1.18])


def pendants(m, glass, glow_mesh, side):
    # Hang the two clusters at different heights, leaving a clear centre.
    m.place(turn=side*pi)
    glass.place(turn=side*pi)
    for x,y,z,r in [(-3.31,2.86,-6.7,.29),(-2.83,3.74,-6.46,.12),(-3.82,2.12,-6.51,.15),
                    (3.48,2.7,-6.24,.18),(3.04,1.93,-6.73,.32)]:
        m.box(x, (9+y)/2, z, .011, 9-y, .011, 2, .59)
        m.cone((x,y+r*.89,z),(x,y+r*1.08,z),r*.41,r*.34,2,.81,24)
        m.cone((x,y+r*1.08,z),(x,y+r*1.29,z),r*.16,r*.16,2,.64,16)
        m.cone((x,y-r*1.03,z),(x,y-r*.95,z),r*.12,r*.32,2,.82,20)
        for j in range(15):
            a = pi*(j+.5)/16
            def point(k, t):
                u = k*tau/24
                return (x+r*cos(u)*sin(t), y+r*cos(t), z+r*sin(u)*sin(t))
            def uv(k, t):
                return .5+.49*cos(k*tau/24)*sin(t), .876-.116*cos(t)
            for k in range(24):
                corners = [(k,a),(k+1,a),(k+1,a+pi/16),(k,a+pi/16)]
                glass.face([point(*p) for p in corners],uv=[uv(*p) for p in corners])
        # Face the stage centre. The opaque globe hides the brightest part of the halo.
        glow_mesh.place(*m.point((x,y,z)),turn=m.turn+atan2(x,-z))
        span = 3*r
        glow_mesh.face([(-span,-span,0),(span,-span,0),(span,span,0),(-span,span,0)],
                       uv=[(0,1),(1,1),(1,0),(0,0)])


def build_shell(parsed):
    mesh = parsed.ParsedREMesh()
    mesh.bufferHasPosition = mesh.bufferHasNorTan = mesh.bufferHasUV = True
    mesh.boundingBox.min.x = mesh.boundingBox.min.z = -11
    mesh.boundingBox.max.x = mesh.boundingBox.max.z = 11
    mesh.boundingBox.min.y, mesh.boundingBox.max.y = -.04, 11
    mesh.boundingSphere.r = 20
    lod, group = parsed.LODLevel(), parsed.VisconGroup()
    mesh.mainMeshLODList.append(lod)
    lod.visconGroupList.append(group)

    floor, walls, frames = Mesh(), Mesh(), Mesh()
    glass, glow_mesh = Mesh(), Mesh()
    floor.face([(-11,0,-11),(-11,0,11),(11,0,11),(11,0,-11)],
               uv=[(0,0),(0,1),(1,1),(1,0)])
    for side in range(4):
        gallery(walls,frames,side)
    for side in range(2):
        pendants(walls,glass,glow_mesh,side)
    for name, m in [('WhiteStudio',floor), ('Arcade',walls), ('Arch',frames),
                    ('Opal',glass), ('Halo',glow_mesh)]:
        part = parsed.SubMesh()
        assert 0<len(m.p)<65535 and len(m.p)==len(m.uv)
        part.materialIndex = part.subMeshIndex = len(mesh.materialNameList)
        mesh.materialNameList.append(name)
        part.vertexPosList, part.uvList, part.faceList = m.p, m.uv, m.faces
        part.normalList, part.tangentList = m.normals, m.tangent
        part.uv2List = part.colorList = None
        group.subMeshList.append(part)
    return mesh


def build():
    sys.path.insert(0, str(SKILL / 'tools/mdf'))
    import reme_import
    from mdf_clone import Preset
    from mdf_mixed import write_mixed
    reme_import.load()
    meshfile = importlib.import_module('reme.modules.mesh.file_re_mesh')
    parsed = importlib.import_module('reme.modules.mesh.re_mesh_parse')
    OUT.mkdir(parents=True, exist_ok=True)
    shell = build_shell(parsed)
    meshfile.writeREMesh(meshfile.ParsedREMeshToREMesh(shell, 241111606), str(OUT/'studio.mesh.241111606'))
    material = Preset(SKILL/'assets/materials/self-luminous.mdf2.45')
    slots = []
    for name in shell.materialNameList:
        if name=='Halo':
            halo = Preset(ART/'Veranda/halo.mdf2.45')
            mat = halo.add(name)
            mat.props.update(Emissive_Power=[3.5], Emissive_Color=[1,2.45,6,1],
                             BB_Min=[-5,0,-8,0], BB_Max=[5,5,8,0])
            slots.append((halo,mat))
            continue
        mat = material.add(name)
        mat.flags[0] |= 5
        mat.props.update(UseDetail=[0], Use_VertexColor_Offset=[0], Emissive_Power=[1.72 if name=='Opal' else .86],
                         CounterExposureEmit_Blend=[1])
        maps = {'EmissiveMap':'studio_em', 'NormalRoughnessOcclusionMap':'nrro180',
                'AlphaTranslucentOcclusionSSSMap':'atos'}
        if name in ('WhiteStudio','Arch'):
            floor = name=='WhiteStudio'
            base = 'stone' if floor else 'arch'
            mat.props.update(ColorParam=[1,1,1,1], MetalParam=[1], RoughnessParam=[.76 if floor else 1],
                             Film_Blend=[0], OcclusionParam=[1], AO_to_Cavity=[0],
                             Emissive_Power=[.94 if floor else .84])
            maps.update(EmissiveMap='marble_em' if floor else 'arch_em', BaseDielectricMap=base+'_albd',
                        NormalRoughnessOcclusionMap=base+'_nrro')
        for texture in mat.textures:
            if texture[0] in maps:
                texture[1] = 'Art/WildsDanceStudio/WhiteStudio/'+maps[texture[0]]+'.tex'
        slots.append((material,mat))
    write_mixed(OUT/'studio.mdf2.45',slots)


if __name__ == '__main__':
    textures(Path(sys.argv[1]))
    build()
