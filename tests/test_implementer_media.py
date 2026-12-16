"""P3 asset pairing, authoring coordinates, and game callback boundaries."""
import json
from math import dist
from pathlib import Path
import struct
import tempfile
import unittest

from lupa.lua54 import LuaRuntime
from tools.convert_vmd import export_expression
from tools.source_pose import plus, quat_rotate
from tools.vmd_media import camera_frames


ROOT=Path(__file__).resolve().parents[1]


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute("package.path=base..';'..package.path; Camera=require('WildsDanceStudio.implementer_camera')")

    def test_music_priority_stays_inside_each_folder(self):
        self.lua.execute('''
            local Library=require('WildsDanceStudio.implementer_library')
            local dir='WildsDanceStudio/Songs/Unity/'
            fs={glob=function()return {dir..'A/motion.json',dir..'B/motion.json',
                dir..'A/music.ogg',dir..'A/music.wav',dir..'B/music.mp3',dir..'B/music.wav'} end}
            local entries=Library.scan()
            assert(entries[1].music==dir..'A/music.ogg')
            assert(entries[2].music==dir..'B/music.mp3')
        ''')

    def test_library_filters_are_literal_and_preserve_a_visible_selection(self):
        self.lua.execute('''
            local Library=require('WildsDanceStudio.implementer_library')
            local entries={{source=2,path='a',name='VMD - Dance'},{source=2,path='b',name='VMD - Kawaikute Gomen'},
                {source=3,path='c',name='See Tinh'},{source=3,path='d',name='Up & Down'}}
            local filtered,names,index=Library.filter(entries,2,'vmd','b')
            assert(#filtered==2 and names[index]=='VMD - Kawaikute Gomen')
            filtered,names,index=Library.filter(entries,3,'&','b')
            assert(#filtered==1 and names[index]=='Up & Down')
            assert(#Library.filter(entries,1,'[','b')==0)
        ''')

    def test_imported_camera_looks_at_target_in_body_coordinates(self):
        load=self.lua.eval('function(raw)return Camera.open(raw)[1] end')
        for rotation in ((0,0,0),(.15,.30,.1)):
            raw=struct.pack('<I7f24sIB',0,-3,1,2,0,*rotation,bytes([20,107,20,107])*6,30,0)
            for origin,expected in (((0,0,0),(1,2,0)),((-.25,1,.4),(.75,2,-.4))):
                with self.subTest(rotation=rotation,origin=origin):
                    data={'frames':camera_frames([raw],1,origin)}
                    case=load(self.lua.table_from(data,recursive=True))
                    pos=tuple(case.p[k] for k in 'xyz')
                    q=tuple(case.q[k] for k in 'wxyz')
                    self.assertLess(dist(plus(pos,quat_rotate(q,(0,0,-3))),expected),1e-6)
                    self.assertAlmostEqual(dist(pos,expected),3)

    def test_native_fov_setter_receives_float_even_on_exact_keys_and_restore(self):
        self.lua.execute('''
            local q={w=1,x=0,y=0,z=0}
            local p={x=0,y=0,z=0}
            local fov=45
            local transform={get_address=function()return 1 end}
            function transform:call(name,value)
                if name=='get_Position' then return p end
                if name=='get_Rotation' then return q end
                if name=='set_Position' then p=value end
                if name=='set_Rotation' then q=value end
            end
            local cam={get_address=function()return 2 end}
            function cam:call(name,value)
                if name=='get_GameObject' then return {call=function()return transform end} end
                if name=='get_FOV' then return fov end
                if name=='set_FOV' then assert(math.type(value)=='float');fov=value end
            end
            sdk={get_primary_camera=function()return cam end}
            Vector3f={new=function(x,y,z)return {x=x,y=y,z=z} end}
            Quaternion={new=function(w,x,y,z)return {w=w,x=x,y=y,z=z} end}
            local plan=Camera.bind({frames={{time=0,pos={0,1,3},rot={0,1,0,0},fov=30},
                {time=1,pos={2,1,3},rot={0,1,0,0},fov=1}}},transform)
            Camera.apply(plan,0);assert(fov==30)
            Camera.apply(plan,.25);assert(fov==22.75)
            Camera.apply(plan,1.5);assert(fov==1)
            Camera.restore(plan);assert(fov==45)
        ''')

    def test_reconversion_clears_only_our_generated_expression(self):
        header=b'Vocaloid Motion Data 0002'.ljust(30,b'\0')+bytes(20)+struct.pack('<I',0)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            raw=root/'motion.vmd'
            record=struct.pack('<15sIf','あ'.encode('cp932'),1,.5)
            raw.write_bytes(header+struct.pack('<I',1)+record)
            companion=export_expression(raw,root,'test')
            self.assertIn('あ',json.loads(companion.read_bytes())['tracks'])
            raw.write_bytes(header)
            self.assertIsNone(export_expression(raw,root,'test'))
            self.assertFalse(companion.exists())
            user=b'{"tracks":{"sample":[[0,1]]}}'
            companion.write_bytes(user)
            export_expression(raw,root,'test')
            self.assertEqual(companion.read_bytes(),user)
