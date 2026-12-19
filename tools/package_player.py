"""Build the core, base or local complete Wilds Dance Studio package."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
DIST=ROOT/'dist'
ENTRY=ROOT/'autorun/WildsDanceStudio.lua'
RELEASE=ROOT/'release'
PLUGINS=RELEASE/'reframework/plugins'
ART=Path('natives/STM/Art/WildsDanceStudio')
FLOOR=ART/'Scenes/Shared/floor.clsp.3'
SONGS=Path('reframework/data/WildsDanceStudio/Songs')
VOICE_VERSION='v1.1.4'
VOICE_SHA256='e7d6acec702fcf8cb3076420ba3165ee78fd35a5d43ea68b80e3a3b9b40f6702'
AUDIO_DLLS=('reframework/plugins/REFAudio.dll','reframework/data/REFAudio/REFAudio_BASS.dll')


def modules(path=ENTRY,seen=None):
    if seen is None:
        seen=set()
    if path not in seen:
        seen.add(path)
        for name in re.findall(r"""(?:require\(|pcall\(require,\s*)['"]WildsDanceStudio\.([A-Za-z0-9_]+)""",
                               path.read_text(encoding='utf8')):
            if name!='preview_room':  # Installed with the local DanceStudio scenery pack.
                modules(ROOT/'autorun/WildsDanceStudio'/(name+'.lua'),seen)
    return seen


def release_files(dll,link,*,core=False,base=False):
    runtime=Path('reframework')
    data=runtime/'data/WildsDanceStudio'
    contact=ROOT/'profiles/hand_contacts/kawaikute_gomen.json'
    files={runtime/path.relative_to(ROOT):path for path in modules()}
    plugin=runtime/'reff/plugins/monkeysama.wds'
    files[plugin/'manifest.json']=ROOT/'web/manifest.json'
    files[plugin/'THIRD_PARTY_NOTICES.txt']=ROOT/'web/THIRD_PARTY_NOTICES.txt'
    for name in ('index.html','index.css','studio.js','manrope-latin-wght-normal.woff2'):
        files[plugin/'ui'/name]=ROOT/'web/dist'/name
    # Stage 1 uses the player's current location. Fixed stages use their formation IDs.
    for stage in range(2,13):
        path=Path('covers')/f'stage-{stage}.jpg'
        files[plugin/'ui'/path]=ROOT/'web/dist'/path
    files.update({runtime/'plugins/WDSImport.dll':dll,
                  data/'target_hands.json':ROOT/'profiles/target_hands.json',
                  data/'target_shoes.json':ROOT/'profiles/target_shoes.json',
                  data/'npc_face.json':ROOT/'profiles/npc_face.json',
                  data/'palico_face.json':ROOT/'profiles/palico_face.json',
                  data/'known_contacts.json':contact,
                  runtime/'plugins/WDSLink.dll':link})
    if core:
        # Core updates also work with previously installed stage sets.
        files[FLOOR]=ROOT/FLOOR
    else:
        files.update(base_assets())
    if core or base:
        files[Path('THIRD_PARTY_NOTICES.txt')]=ROOT/'THIRD_PARTY_NOTICES.txt'
        return files
    for name in (*AUDIO_DLLS,'THIRD_PARTY_NOTICES.txt'):
        files[Path(name)]=RELEASE/name
    for name in ('motion.anim','camera.json','expression.json','background.json','music.ogg'):
        path=SONGS/'Unity/Halloween Devil'/name
        files[path]=RELEASE/path
    for name in ('background.mesh.241111606','background.mdf2.45','atos.tex.241106027',
                 'nrro180.tex.241106027',*(f'atlas_{i:02}_em.tex.241106027' for i in range(18))):
        path=ART/'HalloweenDevil'/name
        files[path]=RELEASE/path
    return files


def base_assets():
    files={FLOOR:ROOT/FLOOR}
    studio=ART/'WhiteStudio'
    for name in ('studio.mesh.241111606','studio.mdf2.45','marble_em.tex.241106027',
                 'stone_albd.tex.241106027','stone_nrro.tex.241106027',
                 'arch_em.tex.241106027','arch_albd.tex.241106027','arch_nrro.tex.241106027',
                 'studio_em.tex.241106027','nrro180.tex.241106027','atos.tex.241106027'):
        files[studio/name]=ROOT/studio/name
    night=studio.parent/'Nocturne'
    for name in ('deck.mesh.241111606','deck.mdf2.45',
                 'orbit.mesh.241111606','meter.mesh.241111606','sweep.mesh.241111606','electric.mdf2.45',
                 'stars.mesh.241111606','meteor.mesh.241111606','galaxy.mesh.241111606',
                 'wave.mesh.241111606','rose.mesh.241111606','pendant.mesh.241111606',
                 'halo.mesh.241111606','flow.mesh.241111606','vault.mesh.241111606','vault.mdf2.45',
                 'floor_em.tex.241106027','sky_em.tex.241106027',
                 'glass_albd.tex.241106027','glass_nrro.tex.241106027',
                 'ripple.mesh.241111606','ripple.mdf2.45','ripple_em.tex.241106027','ripple_atos.tex.241106027',
                 'sweep.mdf2.45','sweep_em.tex.241106027','sweep_atos.tex.241106027'):
        files[night/name]=ROOT/night/name
    scenes=studio.parent/'Scenes'
    surface='stage.mesh stage.mdf2 sky.mesh sky.mdf2 art.mdf2 floor_em.tex sky_em.tex colors.tex '
    assets={
        'Sundown':surface+'panes.mesh strips.mesh dust.mesh aura.mesh aura.mdf2 bloom_em.tex gold.mesh '
                  'paving_albd.tex paving_nrro.tex',
        'Moonlit':surface+'walk.mesh hedge.mesh roses.mesh field.mesh arbor.mesh wreath.mesh dust.mesh '
                  'aura.mesh aura.mdf2 bloom_em.tex flurry.mesh frost.mesh paving_albd.tex paving_nrro.tex',
        'Dollhouse':surface+'wall.mesh wall.mdf2 wall_em.tex house.mesh curtains.mesh toys.mesh bulbs.mesh '
                    'aura.mesh aura.mdf2 blue_em.tex ribbon.mesh glitter.mesh confetti.mesh paving_albd.tex paving_nrro.tex',
        'Castle':surface+'wall.mesh wall.mdf2 wall_em.tex hall.mesh gallery.mesh railing.mesh gate.mesh webs.mesh '
                 'chandelier.mesh flames.mesh gourds.mesh lanterns.mesh pumpkin.mesh halo.mesh halo.mdf2 '
                 'embers.mesh cinders.mesh paving_albd.tex paving_nrro.tex',
        'Rooftop':surface+'terrace.mesh hedges.mesh skyline.mesh offices.mesh offices.mdf2 offices_em.tex windows.mesh festoon.mesh halo.mesh halo.mdf2 '
                  'flight.mesh glimmers.mesh spark.mesh aura.mesh aura.mdf2 blue_em.tex paving_albd.tex paving_nrro.tex',
        'Garden':surface+'arcade.mesh trees.mesh meadow.mesh vines.mesh dew.mesh halo.mesh halo.mdf2 '
                 'canopy0.mesh canopy1.mesh canopy2.mesh canopy3.mesh canopy4.mesh canopy5.mesh '
                 'motes.mesh drift.mesh leaf.mesh paving_albd.tex paving_nrro.tex',
        'Shared':'shade.mesh shade.mdf2 trace.mdf2 soft_atos.tex trace_atos.tex black_em.tex fire_em.tex colors.tex',
        'Veranda':surface+'joinery.mesh trunk.mesh sprays.mesh bloom.mesh blossoms.mesh crown.mesh boughs.mesh '
                  'trunk.mdf2 bark_em.tex screens.mesh screens.mdf2 washi_em.tex village.mesh '
                  'lake.mesh lake.mdf2 lake_em.tex shore.mesh fallen.mesh halo.mesh halo.mdf2 lamp.mesh '
                  'toroa.mesh torob.mesh toroc.mesh wake.mesh firefly.mesh wave.mesh glint.mesh splash.mesh ring.mesh '
                  'gust.mesh petal.mesh cedar_albd.tex cedar_nrro.tex',
        'Festival':surface+'pagoda.mesh towers.mesh roofs.mesh city.mesh terrace.mesh wires.mesh silk.mesh halo.mesh halo.mdf2 '
                   'pendant.mesh carp.mesh fins.mesh wish.mesh ember.mesh peony.mesh stone_albd.tex stone_nrro.tex',
        'Dock':surface+'ribs.mesh gantry.mesh debris.mesh packet.mesh shard.mesh halo.mesh halo.mdf2 alloy_albd.tex alloy_nrro.tex '
               'frame.mesh bulkhead.mesh service.mesh rotor.mesh hull.mdf2 hull_em.tex hull_nrro.tex'}
    versions={'mesh':'241111606','tex':'241106027','mdf2':'45'}
    for folder,items in assets.items():
        for item in items.split():
            path=scenes/folder/(item+'.'+versions[item.split('.')[-1]])
            files[path]=ROOT/path
    poses=list((RELEASE/SONGS/'Poses').glob('Kawaii - *.anim'))
    if len(poses)!=85:
        raise ValueError(f'Expected 85 Kawaii poses, found {len(poses)}')
    files.update({p.relative_to(RELEASE):p for p in poses})
    for name in ('motion.vmd','camera.vmd','model.pmx','music.ogg','ReadMe.txt','credits.json'):
        path=SONGS/'VMD/Kawaikute Gomen - Full'/name
        files[path]=RELEASE/path
    return files


def refaudio_files():
    url=('https://github.com/Monkeysama/MHWS-Voice-Controller/releases/download/'
         f'{VOICE_VERSION}/MHWS-Voice-Controller-{VOICE_VERSION}.zip')
    print(f'Downloading REFAudio from {url}')
    with urlopen(url,timeout=60) as response:
        data=response.read()
    if sha256(data).hexdigest()!=VOICE_SHA256:
        raise ValueError('Voice Controller release SHA-256 mismatch')
    with ZipFile(BytesIO(data)) as source:
        return {name:source.read(name) for name in AUDIO_DLLS}


def package(dll=PLUGINS/'WDSImport.dll',link=PLUGINS/'WDSLink.dll',*,core=False,base=False):
    panel=(ENTRY.parent/'WildsDanceStudio/player_panel.lua').read_text(encoding='utf8')
    version,author=re.search(r"local version,author='v(\d+\.\d+\.\d+)','([^']+)'",panel).groups()
    info=(f'name=Wilds Dance Studio\nversion={version}\nauthor={author}\n'
          'description=Play VMD and Unity dances and poses in Monster Hunter Wilds. '
          'Requires REFramework. '+('Core only.\n' if core else 'REFAudio included.\n'))
    files=release_files(dll,link,core=core,base=base)
    for src in files.values():
        if not src.is_file():
            raise FileNotFoundError(src)
    audio=refaudio_files() if base else {}
    DIST.mkdir(exist_ok=True)
    suffix='-core' if core else '-base' if base else ''
    archive=DIST/f'Wilds-Dance-Studio-v{version}{suffix}.zip'
    with ZipFile(archive,'w',compression=ZIP_DEFLATED,compresslevel=9) as z:
        z.writestr('modinfo.ini',info)
        for name,src in sorted(files.items()):
            z.write(src,name.as_posix())
        for name,contents in audio.items():
            z.writestr(name,contents)
    return archive


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dll',type=Path,nargs='?',default=PLUGINS/'WDSImport.dll')
    parser.add_argument('--link',type=Path,default=PLUGINS/'WDSLink.dll')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--core',action='store_true',help='Exclude stages, third-party audio and song packs')
    mode.add_argument('--base',action='store_true',help='Bundle the tracked assets and download REFAudio from GitHub')
    args=parser.parse_args()
    print(package(args.dll,args.link,core=args.core,base=args.base))
