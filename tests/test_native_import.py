"""Exercise the production plugin via two independent Lua states and a temporary library."""
import json
from math import dist
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from tests.test_source_motion_policy import vmd
from tests.test_vmd_sections import tail
from tools.convert_vmd import convert
from tools.source_pose import ZERO, IDENTITY

ROOT=Path(__file__).resolve().parents[1]
HOST=Path(os.getenv('WDS_IMPORT_TEST',ROOT/'native/build/Release/import_test.exe')).resolve()
PMX=next((ROOT/'test model').glob('*.pmx'),None)
UNITY_SAMPLES=ROOT/'fixtures/MHWS_VMD_Player/static_pose_2026-12-10/yixiafanshang2'


def pose_source():
    source=next(UNITY_SAMPLES.glob('*AFK*.anim'),None)
    if source:
        return source.read_bytes()
    return b"""AnimationClip:
  m_FloatCurves:
  - curve:
      m_Curve:
      - serializedVersion: 3
        time: 0
        value: 0.15
        inSlope: 0
        outSlope: 0
    attribute: Spine Front-Back
    classID: 95
  m_AnimationClipSettings:
    m_StopTime: 0
"""


def body(x=1):
    return vmd([('センター',0,ZERO,IDENTITY),('センター',6,(x,0,0),IDENTITY)])


def morphs(*keys):
    return struct.pack('<I',len(keys))+b''.join(
        struct.pack('<15sIf',name.encode('cp932'),frame,weight) for name,frame,weight in keys)


def camera(ortho=0):
    def key(frame):
        return struct.pack('<I7f24sIB',frame,-3,1,2,0,.1,.3,0,bytes((20,107,20,107))*6,30,ortho)
    return vmd([])+struct.pack('<II',0,3)+key(0)+key(5)+key(6)


@unittest.skipUnless(HOST.is_file(),'Build the native import_test target first')
class NativeImport(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd=Path(temp.name)
        self.root=self.cwd/'reframework/data/WildsDanceStudio'
        self.songs=self.root/'Songs/VMD'
        self.songs.mkdir(parents=True)

    def test_preview_stages_require_all_three_room_assets(self):
        room=self.cwd/'natives/STM/Art/WildsDanceStudio/Scenes/DanceStudio'
        probe=self.cwd/'room.lua'
        probe.write_text("""package.path=project..'/autorun/?.lua'
local stages=require('WildsDanceStudio.formation').stages
print(#stages)
""",encoding='utf8')
        def check(count):
            lines=subprocess.check_output([HOST,probe,ROOT],cwd=self.cwd,text=True).splitlines()
            self.assertEqual(lines,[str(count)]*2)
        check(12)
        room.mkdir(parents=True)
        assets=[room/name for name in ('stage.mesh.241111606','stage.mdf2.45','room.mmtr.240906211')]
        for path in assets:
            path.touch()
        check(14)
        for path in assets:
            path.unlink()
            check(12)
            path.touch()

    def scan(self,clean=False):
        host=subprocess.run([HOST,ROOT/'native/test_host.lua',ROOT],cwd=self.cwd,
                            env=dict(os.environ,CLEAN_UNUSED=str(int(clean)),TEST_MOTION_IDS='1'),
                            capture_output=True,timeout=50,encoding='utf8')
        self.assertEqual(host.returncode,0,host.stderr)
        lines=host.stdout.splitlines()
        self.assertEqual(len(lines)%2,0)
        first={}
        self.details={}
        self.ids={}
        for line in lines[:len(lines)//2]:
            action,name,value,*fields=line.split('\t')
            if action=='IDS':
                self.ids[name]=(value,fields[0])
                continue
            self.details[name]=fields[3:]
            first[name]=(action,value if action=='ERROR' else self.cwd/'reframework/data'/value)
        return first

    @unittest.skipUnless(UNITY_SAMPLES.is_dir(),'Requires original Unity calibration samples')
    def test_humanoid_matches_unity_samples_and_rejects_hand_only_clip(self):
        fixtures=ROOT/'fixtures/MHWS_VMD_Player'
        folder=fixtures/'halloween_devil_2026-12-11'
        pose=fixtures/'static_pose_2026-12-10/yixiafanshang2'
        dance=self.songs.parent/'Unity'
        poses=self.songs.parent/'Poses'
        dance.mkdir();poses.mkdir()
        (dance/'sample.anim').write_bytes(next((folder/'source/Animation').glob('*.anim')).read_bytes())
        (poses/'pose.anim').write_bytes(next(pose.glob('*AFK*.anim')).read_bytes())
        (poses/'hands.anim').write_bytes(next(pose.glob('*Gesture*.anim')).read_bytes())
        rows=self.scan()
        self.assertEqual(rows['hands.anim'][0],'ERROR')
        def compare(name,ref):
            animation=json.loads(rows[name][1].read_bytes())
            for actual,expected in zip(animation['frames'],ref,strict=True):
                for key,values in actual['bones'].items():
                    q=values['wrot']
                    r=expected['bones'][key]['wrot']
                    self.assertGreater(abs(sum(x*y for x,y in zip(q,r))),.99999,(key,actual['time']))
                self.assertLess(dist(actual['bones']['Hip']['wpos'],expected['bones']['Hip']['wpos']),.0001)
        compare('sample.anim',json.loads(next((folder/'library/animation').glob('*.json')).read_bytes())['frames'])
        compare('pose.anim',json.loads(next(pose.glob('*bones.json')).read_bytes())['frames'][:2])
        self.assertEqual(self.scan()['pose.anim'][0],'HIT')

    def test_humanoid_unicode_companions_invalidate_only_their_own_cache(self):
        folder=self.songs.parent/'Unity/接力摇'
        folder.mkdir(parents=True)
        sample=pose_source().replace(b'm_StopTime: 0',b'm_StopTime: 1')
        (folder/'motion.anim').write_bytes(sample)
        for i in (1,2):
            (folder/'expression.json').write_text(json.dumps({'tracks':{'test':[[0,i/3]]}}))
            key=self.scan()['接力摇'][1]
            self.assertEqual(json.loads(key.read_bytes())['expression']['tracks']['test'][0][1],i/3)
        self.assertEqual(self.scan()['接力摇'][0],'HIT')

    @unittest.skipUnless(os.name=='nt','Windows file locking')
    def test_unchanged_anim_skips_source_reads_across_processes(self):
        import msvcrt
        folder=self.songs.parent/'Unity/Dance'
        folder.mkdir(parents=True)
        motion=folder/'motion.anim'
        motion.write_bytes(pose_source().replace(b'm_StopTime: 0',b'm_StopTime: 1'))
        original=self.scan()['Dance'][1]
        identity=self.ids['Dance']
        # A byte-range lock permits file metadata queries but fails a full source read.
        with motion.open('r+b') as stream:
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            (folder/'music.ogg').touch()
            self.assertEqual(self.scan()['Dance'],('HIT',original))
            self.assertEqual(self.ids['Dance'],identity)
            self.assertTrue(self.details['Dance'][0].endswith('music.ogg'))
        original.unlink()
        self.assertEqual(self.scan()['Dance'],('BUILT',original))
        motion.unlink()
        self.assertNotIn('Dance',self.scan(clean=True))
        self.assertFalse(original.exists())

    def test_anim_index_tracks_companions_and_preserved_mtime(self):
        folder=self.songs.parent/'Unity/Dance'
        folder.mkdir(parents=True)
        motion=folder/'motion.anim'
        motion.write_bytes(pose_source().replace(b'm_StopTime: 0',b'm_StopTime: 1'))
        original=self.scan()['Dance'][1]
        identity=self.ids['Dance']
        face=folder/'expression.json'
        face.write_text('{"tracks":{"eye":[[0,0.2]]}}')
        first=self.scan()['Dance'][1]
        self.assertNotEqual(first,original)
        stamp=face.stat()
        face.write_text('{"tracks":{"eye":[[0,0.5]]}}')
        os.utime(face,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        second=self.scan()['Dance'][1]
        self.assertNotEqual(first,second)
        self.assertEqual(self.ids['Dance'],identity)
        face.unlink()
        self.assertEqual(self.scan()['Dance'],('HIT',original))
        camera=folder/'camera.json'
        camera.write_text('{"frames":[{"time":0}]}')
        with_camera=self.scan()['Dance'][1]
        self.assertNotEqual(with_camera,original)
        self.assertEqual(self.ids['Dance'],identity)
        (self.root/'Cache/anim-index.json').write_text('{')
        self.assertEqual(self.scan()['Dance'],('HIT',with_camera))
        camera.unlink()
        self.assertEqual(self.scan()['Dance'],('HIT',original))
        stamp=motion.stat()
        motion.write_bytes(b'!'*stamp.st_size)
        os.utime(motion,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        self.assertEqual(self.scan()['Dance'][0],'ERROR')

    def test_shared_motion_matches_renamed_tracks_without_camera_or_filename(self):
        folder=self.songs/'Duet'
        folder.mkdir()
        (folder/'Motion 1.vmd').write_bytes(body(1))
        (folder/'Motion 2.vmd').write_bytes(body(2))
        (folder/'Cam.vmd').write_bytes(camera())
        (self.songs/'First.vmd').write_bytes(body(1))
        (self.songs/'Second.vmd').write_bytes(body(2))
        rows=self.scan()
        first,second=self.ids['Duet']
        self.assertTrue(first and second)
        self.assertNotEqual(first,second)
        self.assertEqual(first,self.ids['First.vmd'][0])
        self.assertEqual(second,self.ids['Second.vmd'][0])
        self.assertNotEqual(rows['Duet'][1],rows['First.vmd'][1])
        (self.songs/'First.vmd').write_bytes(body(3))
        self.scan()
        self.assertNotEqual(first,self.ids['First.vmd'][0])

    def test_background_cache_matches_baked_rotations_and_rejects_paths_outside_cache(self):
        (self.songs/'Pair.vmd').write_bytes(body())
        (self.songs/'Pair_camera.vmd').write_bytes(camera())
        poses=self.songs.parent/'Poses'
        poses.mkdir()
        (poses/'Hold.anim').write_bytes(pose_source())
        rows=self.scan()
        script=self.cwd/'load.lua'
        script.write_text("""
            local api=wds_import
            local ok,err=api.read_cache('../not-a-cache.json',{})
            assert(ok==false and err=='Invalid motion cache request')
            api.refresh()
            local limit=os.clock()+15
            local entries
            repeat entries=api.poll();assert(os.clock()<limit) until entries
            for _,entry in ipairs(entries) do
                assert(entry.path,entry.error)
                local raw={}
                repeat
                    local done,why=api.read_cache(entry.path,raw)
                    assert(done~=false,why)
                    assert(os.clock()<limit)
                until done
                assert(raw.frameCount==#raw.frames)
                if entry.camera then assert(#raw.camera.frames>=2) end
                local f=assert(io.open(entry.name..'.bin','wb'))
                for _,frame in ipairs(raw.frames) do
                    f:write(frame.rotations,string.pack('dddd',frame.time,table.unpack(frame.bones.Hip.wpos)))
                end
                f:close()
            end
        """,encoding='utf8')
        p=subprocess.run([HOST,script,ROOT],cwd=self.cwd,capture_output=True,timeout=35)
        self.assertEqual(p.returncode,0,p.stderr)
        for name in ('Pair.vmd','Hold.anim'):
            raw=json.loads(rows[name][1].read_bytes())
            values=[]
            for frame in raw['frames']:
                for key in raw['boneList']:
                    values.extend(frame['bones'][key]['wrot'])
                values.extend([frame['time'],*frame['bones']['Hip']['wpos']])
            actual=(self.cwd/(name+'.bin')).read_bytes()
            self.assertEqual(len(actual),8*len(values))
            self.assertLess(max(abs(a-b) for a,b in zip(struct.unpack(f'<{len(values)}d',actual),values)),1e-12)

    def test_facial_companion_merges_channels_and_only_invalidates_the_cache(self):
        folder=self.songs/'Dance'
        folder.mkdir()
        (folder/'motion.vmd').write_bytes(body()+morphs(('あ',0,.25),('あ',6,1),('い',3,.5)))
        (folder/'camera.vmd').write_bytes(camera())
        original=self.scan()['Dance'][1]
        identity=self.ids['Dance']
        face=folder/'Facial.vmd'
        # Ignore unrelated bone keys, including a later end frame and a different centre.
        face.write_bytes(vmd([('センター',90,(5,0,0),IDENTITY)])+
                         morphs(('あ',3,.75),('い',0,0),('まばたき',30,1)))
        merged=self.scan()['Dance'][1]
        self.assertNotEqual(original,merged)
        self.assertEqual(identity,self.ids['Dance'])
        before,after=[json.loads(path.read_bytes()) for path in (original,merged)]
        for key in ('duration','frames','camera'):
            self.assertEqual(before[key],after[key])
        self.assertEqual(after['expression']['tracks'],
                         {'あ':[[.1,.75]],'い':[[.1,.5]],'まばたき':[[1,1]]})
        self.assertEqual(self.scan()['Dance'],('HIT',merged))
        face.write_bytes(vmd([])+morphs(('あ',0,1)))
        self.assertEqual(self.scan()['Dance'][0],'BUILT')
        face.unlink()
        self.assertEqual(self.scan()['Dance'],('HIT',original))

    def test_morph_only_files_are_not_body_tracks(self):
        folder=self.songs/'Dance'
        folder.mkdir()
        face=vmd([])+morphs(('あ',0,1))
        (folder/'表情.vmd').write_bytes(face)
        (folder/'dance.vmd').write_bytes(body())
        (folder/'Cam.vmd').write_bytes(camera())
        (self.songs/'Flat.vmd').write_bytes(body())
        (self.songs/'Flat_facial.vmd').write_bytes(face)
        rows=self.scan()
        self.assertEqual(set(rows),{'Dance','Flat.vmd'})
        for _,path in rows.values():
            self.assertEqual(json.loads(path.read_bytes())['expression']['tracks'],{'あ':[[0,1]]})
        (folder/'dance.vmd').rename(folder/'1.vmd')
        (folder/'2.vmd').write_bytes(body(2))
        (folder/'口パク.vmd').write_bytes(vmd([])+morphs(('い',3,.5)))
        rows=self.scan()
        self.assertIn('facial.vmd',self.details['Dance'][3])
        self.assertFalse(json.loads(rows['1.vmd'][1].read_bytes())['hasExpression'])
        (folder/'表情.vmd').rename(folder/'facial.vmd')
        rows=self.scan()
        for name in ('1.vmd','2.vmd'):
            self.assertEqual(json.loads(rows[name][1].read_bytes())['expression']['tracks'],{'あ':[[0,1]]})

    def test_multi_cache_preserves_each_track(self):
        folder=self.songs/'Duet'
        folder.mkdir()
        for i in (2,1):(folder/f'Motion {i}.vmd').write_bytes(body(i))
        (folder/'Cam.vmd').write_bytes(camera())
        (folder/'WAV.wav').touch()
        rows=self.scan(clean=True)
        self.assertEqual(rows['Duet'],('BUILT',rows['Motion 1.vmd'][1]))
        self.assertEqual(self.details['Duet'][2],'Cam.vmd')
        self.assertTrue(self.details['Duet'][0].endswith('/WAV.wav'))
        second=rows['Motion 2.vmd'][1]
        self.assertTrue(second.is_file())
        self.assertNotEqual(rows['Duet'][1],second)
        self.assertEqual(self.scan()['Duet'][0],'HIT')
        (folder/'Motion 2.vmd').unlink()
        self.scan(clean=True)
        self.assertFalse(second.exists())

    def test_six_tracks_follow_numbers_instead_of_filename_order(self):
        folder=self.songs/'Six'
        folder.mkdir()
        names=[f'{letter} {i}.vmd' for i,letter in enumerate('ZYXWVU',1)]
        for i,name in enumerate(names,1):
            (folder/name).write_bytes(body(i))
        rows=self.scan()
        self.assertEqual(list(rows),names+['Six'])
        self.assertEqual(rows['Six'][1],rows[names[0]][1])
        self.assertEqual(len({rows[n][1] for n in names}),6)
        (folder/names[2]).unlink()
        self.assertEqual(self.scan()['Six'][0],'ERROR')

    def test_unrenamed_set_and_music_priority(self):
        d=self.songs/'气泡'
        d.mkdir()
        (d/'dance.vmd').write_bytes(body())
        (d/'镜头.vmd').write_bytes(camera())
        (d/'dance.WAV').touch()
        path=self.scan()['气泡'][1]
        self.assertEqual(self.details['气泡'][1:],['dance.vmd','镜头.vmd',''])
        self.assertTrue(self.details['气泡'][0].lower().endswith('dance.wav'))
        for filename in ('dance.mp3','dance.ogg','music.mp3'):
            (d/filename).touch()
            self.assertEqual(self.scan()['气泡'],('HIT',path))
            self.assertTrue(self.details['气泡'][0].endswith('/'+filename))
        (self.songs/'flat.vmd').write_bytes(body())
        (self.songs/'flat.mp3').touch()
        (self.songs/'flat_镜头.vmd').write_bytes(camera())
        self.assertEqual(len(self.scan()),2)
        self.assertEqual(self.details['flat.vmd'][:3],
                         ['WildsDanceStudio/Songs/VMD/flat.mp3','flat.vmd','flat_镜头.vmd'])

    def test_empty_zero_morph_and_extra_neutral_center(self):
        (self.songs/'blank.vmd').write_bytes(body()+struct.pack('<I15sIf',1,b'',0,0))
        (self.songs/'invalid.vmd').write_bytes(body()+struct.pack('<I15sIf',1,b'',0,.7))
        keys=[('センター',0,(.21,0,0),IDENTITY),('センター',1,(.20,0,0),IDENTITY)]
        (self.songs/'clean.vmd').write_bytes(vmd(keys))
        for i,k in enumerate((ZERO,(.32,0,0))):
            (self.songs/f'dup{i}.vmd').write_bytes(vmd(keys+[('センター',0,k,IDENTITY)]))
        entries=self.scan()
        self.assertEqual(entries['blank.vmd'][0],'BUILT')
        self.assertEqual(entries['invalid.vmd'][0],'ERROR')
        self.assertEqual(entries['dup1.vmd'][0],'ERROR')
        self.assertEqual(entries['dup0.vmd'][1].read_bytes(),entries['clean.vmd'][1].read_bytes())

    def test_ambiguous_assets_and_explicit_overrides(self):
        d=self.songs/'mixed'
        d.mkdir()
        for name in ('a','b'):
            (d/(name+'.vmd')).write_bytes(body())
            (d/(name+' cam.vmd')).write_bytes(camera())
            (d/(name+'.wav')).touch()
        self.assertIn('motion.vmd',self.scan()['mixed'][1])
        (d/'motion.vmd').write_bytes(body())
        self.assertEqual(self.scan()['mixed'][0],'BUILT')
        music,_,cam,warning=self.details['mixed']
        self.assertFalse(music or cam)
        self.assertIn('camera.vmd',warning)
        self.assertIn('music',warning)
        (d/'camera.vmd').write_bytes(camera())
        (d/'music.wav').touch()
        self.scan()
        self.assertEqual(self.details['mixed'][2:],['camera.vmd',''])

    def test_cleanup_keeps_shared_cache_and_skips_failed_scan(self):
        a,b=self.songs/'a.vmd',self.songs/'b.vmd'
        a.write_bytes(body())
        b.write_bytes(body())
        old=self.scan()[a.name][1]
        self.assertTrue(old.name.startswith('2-'))
        legacy=old.with_name('1-'+old.name[2:])
        legacy.write_bytes(old.read_bytes())
        unrelated=old.with_name('my.json')
        unrelated.write_text('{}')
        a.write_bytes(body(2))
        new=self.scan(clean=True)[a.name][1]
        self.assertFalse(legacy.exists())
        self.assertTrue(old.is_file())
        b.write_bytes(b'broken')
        self.scan(clean=True)
        self.assertTrue(old.is_file())
        b.unlink()
        self.scan()
        self.assertTrue(old.is_file())
        self.scan(clean=True)
        self.assertFalse(old.exists())
        self.assertTrue(new.is_file() and unrelated.is_file())

    def test_change_same_size_and_mtime_or_remove_camera(self):
        path=self.songs/'示例.vmd'
        path.write_bytes(body())
        cam=self.songs/'示例_camera.vmd'
        cam.write_bytes(camera())
        entries=self.scan()
        self.assertEqual(list(entries),[path.name])
        action,file=entries[path.name]
        self.assertEqual(action,'BUILT')
        old=file.read_bytes()
        baked=json.loads(old)
        self.assertEqual(len(baked['camera']['frames']),12)
        self.assertTrue(baked['camera']['frames'][-1]['cut'])
        self.assertEqual(self.scan()[path.name],('HIT',file))
        previous=path.stat()
        path.write_bytes(body(3))
        os.utime(path,ns=(previous.st_atime_ns,previous.st_mtime_ns))
        cam.write_bytes(camera(1))
        self.assertIn('Orthographic',self.scan()[path.name][1])
        self.assertEqual(file.read_bytes(),old)
        self.assertFalse(list(file.parent.glob('*.tmp')))
        cam.unlink()
        action,new=self.scan()[path.name]
        self.assertEqual(action,'BUILT')
        self.assertNotEqual(file,new)
        clip=json.loads(new.read_bytes())
        self.assertNotIn('camera',clip)
        self.assertNotEqual(baked['frames'][-1]['bones']['Hip'],clip['frames'][-1]['bones']['Hip'])

    def test_morph_ik_and_broken_neighbor(self):
        (self.songs/'bad.vmd').write_bytes(body()[:-1])
        raw=vmd([('センター',6,ZERO,IDENTITY),('左足ＩＫ',0,ZERO,IDENTITY)])
        switches=tail([(2,1,[('左足ＩＫ',0)]),(5,1,[('左足ＩＫ',1)])])
        morph=struct.pack('<I15sIf',1,'あ'.encode('cp932'),3,.5)
        (self.songs/'dance.vmd').write_bytes(raw+morph+switches[4:])
        report=self.scan()
        self.assertEqual(report['bad.vmd'][0],'ERROR')
        clip=json.loads(report['dance.vmd'][1].read_bytes())
        self.assertEqual(clip['expression']['tracks']['あ'],[[.1,.5]])
        self.assertEqual(['ik' in f['bones']['L_Foot'] for f in clip['frames']],
                         [True,True,False,False,False,True,True])

    @unittest.skipUnless(PMX,'Local reference PMX required')
    def test_folder_override_and_cache_input_pairing(self):
        d=self.songs/'测试曲'
        d.mkdir()
        path=d/'motion.vmd'
        path.write_bytes(body())
        plain=self.scan()['测试曲'][1]
        (self.root/'reference.pmx').write_bytes(PMX.read_bytes())
        default=self.scan()['测试曲'][1]
        self.assertNotEqual(plain,default)
        (d/'model.pmx').write_bytes(b'broken')
        self.assertEqual(self.scan()['测试曲'][0],'ERROR')
        (d/'model.pmx').write_bytes(PMX.read_bytes())
        (self.root/'reference.pmx').unlink()
        self.assertEqual(self.scan()['测试曲'],('HIT',default))
        (d/'contacts.json').write_text('{"version":1,"ranges":[]}',encoding='utf8')
        updated=self.scan()['测试曲'][1]
        self.assertNotEqual(default,updated)
        native=json.loads(updated.read_bytes())
        reference=convert(PMX,path,self.cwd/'reference.json')
        self.assertEqual(native['boneList'],reference['boneList'])
        for key in ('head','shoulder'):
            self.assertAlmostEqual(native['cameraRig'][key],reference['cameraRig'][key],places=6)
        self.assertGreater(native['cameraRig']['head'],native['cameraRig']['shoulder'])
        self.assertGreater(native['cameraRig']['shoulder'],.2)
        self.assertEqual(native['handContacts'],{'version':1,'ranges':[]})
        for a,b in zip(native['frames'],reference['frames'],strict=True):
            self.assertLess(dist(a['bones']['Hip']['wpos'],b['bones']['Hip']['wpos']),1e-6)
            for name in reference['boneList']:
                self.assertLess(dist(a['bones'][name]['wrot'],b['bones'][name]['wrot']),1e-6,name)
