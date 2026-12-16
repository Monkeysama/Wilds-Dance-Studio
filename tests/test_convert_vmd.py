"""Check the converter through the actual Lua loader, without a running game."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lupa.lua54 import LuaRuntime
from tests.test_source_motion_policy import vmd
from tests.test_vmd_sections import tail
from tools.convert_vmd import convert, LEG_LENGTH
from tools.source_constrained_pose import quaternion_distance
from tools.source_pose import IDENTITY, ZERO, SourcePose, minus, length, quat_rotate
from tools.pmx_skeleton import read_pmx_skeleton

ROOT = Path(__file__).resolve().parents[1]
MODEL = next((ROOT / 'test model').glob('*.pmx'), None)


@unittest.skipUnless(MODEL, 'Local reference PMX required')
class ConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rest = SourcePose(read_pmx_skeleton(MODEL)).at(0)
        cls.lua = LuaRuntime()
        cls.lua.globals().base = (ROOT / 'autorun/?.lua').as_posix()
        cls.lua.execute("package.path=base..';'..package.path")
        cls.sample = cls.lua.eval("""function(data,time)
            local clip=require('MHWS_VMD_Player.implementer_clip')
            local channels={{key='Hip',name='Hip'},{key='L_UpperArm',name='Arm'}}
            return clip.sample(clip.open(data),time,channels)
        end""")

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / 'motion.vmd'
        self.out = Path(directory.name) / 'motion_bones.json'

    def export(self, records):
        self.source.write_bytes(vmd(records))
        convert(MODEL, self.source, self.out)
        return json.loads(self.out.read_bytes())

    def test_time_axes_and_full_horizontal_travel(self):
        data = self.export([('センター',0,ZERO,IDENTITY),('センター',30,(12,2,3),IDENTITY)])
        self.assertEqual((data['frameCount'], data['duration']), (31, 1))
        pose, offset, frame, *_ = self.sample(self.lua.table_from(data, recursive=True), 1)
        self.assertEqual(frame, 31)
        leg = self.rest.leg('左')
        factor = LEG_LENGTH / (leg['upper'] + leg['lower'])
        for k, distance in zip('xyz', (12,2,-3)):
            self.assertAlmostEqual(offset[k], distance * factor, places=5)
        q = tuple(pose.Arm[k] for k in 'wxyz')
        direction = minus(self.rest.bone_world('左ひじ')[0], self.rest.bone_world('左腕')[0])
        expected = tuple(x / length(direction) for x in (direction[0], direction[1], -direction[2]))
        self.assertLess(length(minus(quat_rotate(q, (1,0,0)), expected)), 1e-6)

    def test_authored_and_unkeyed_knees_use_the_same_format(self):
        records = [('左足ＩＫ',0,ZERO,IDENTITY), ('左足ＩＫ',2,(0,1,-1),IDENTITY)]
        ccd = self.export(records)
        keyed = self.export(records + [('左ひざ',0,ZERO,(math.cos(.25),-math.sin(.25),0,0))])
        self.assertEqual(ccd['boneList'], keyed['boneList'])
        for data in (ccd, keyed):
            first, _, last = data['frames']
            self.assertNotEqual(first['bones']['L_Knee'], last['bones']['L_Knee'])
            self.assertEqual(last['bones']['L_Knee'], last['bones']['L_Shin'])
            for track in last['bones'].values():
                self.assertAlmostEqual(length(track['wrot']), 1, places=6)

    def test_authored_ik_switch_changes_the_exact_frame(self):
        records = [('左足ＩＫ',i,(0,1,-1),IDENTITY) for i in (0,2)]
        switches = [(1,1,[('左足ＩＫ',0)]), (2,1,[('左足ＩＫ',1)])]
        self.source.write_bytes(vmd(records) + tail(switches))
        data = convert(MODEL, self.source, self.out)
        before, disabled, after = [f['bones']['L_Knee'] for f in data['frames']]
        self.assertEqual(before, after)
        self.assertNotEqual(before, disabled)
        self.assertEqual(data['frames'][0]['bones']['L_Foot']['ik'],data['frames'][2]['bones']['L_Foot']['ik'])
        self.assertNotIn('ik', data['frames'][1]['bones']['L_Foot'])
        self.assertNotIn('ik', data['frames'][0]['bones']['R_Foot'])

    def test_wrist_axis_crossing_and_authored_fast_roll(self):
        # Adjacent authored keys from the sign crossing and the fast roll.
        records = [
            ('右手捩',0,ZERO,(.9582208,.137968,-.243027,.060956)),
            ('右手捩',1,ZERO,(.949549,.210937,-.211717,.095070)),
            ('右手首',0,ZERO,(.9946063,-.083194,-.061912,-.001979)),
            ('右手首',1,ZERO,(.988288,-.122395,-.091092,-.002910)),
            ('左手捩',0,ZERO,(.088309,-.919157,.333019,-.190920)),
            ('左手捩',1,ZERO,(-.805392,-.521306,.144956,-.242016)),
            ('左手首',0,ZERO,(.9818123,-.152273,.113333,.003625)),
            ('左手首',1,ZERO,(.8235788,-.454929,.338586,.010830)),
        ]
        data = self.lua.table_from(self.export(records), recursive=True)
        sample_hands = self.lua.eval("""function(data,time)
            local clip=require('MHWS_VMD_Player.implementer_clip')
            local channels={}
            for _,side in ipairs({'L','R'}) do
                local parent
                for _,bone in ipairs({'Forearm','Hand','IndexF1'}) do
                    local key=side..'_'..bone
                    channels[#channels+1]={key=key,name=key,parent=parent}
                    parent=key
                end
            end
            return (clip.sample(clip.open(data),time,channels))
        end""")
        first, middle, last = (sample_hands(data,t/30) for t in (0,.5,1))

        def step(a, b, key):
            return math.degrees(quaternion_distance(*(tuple(p[key][k] for k in 'wxyz') for p in (a,b))))

        self.assertAlmostEqual(step(first,last,'R_Hand'), 3.643, places=2)
        self.assertAlmostEqual(step(first,middle,'R_Hand'), 3.643/2, places=2)
        self.assertAlmostEqual(step(first,last,'L_Hand'), 173.871, places=2)
        for side in ('L','R'):
            self.assertLess(step(first,middle,side+'_IndexF1'), 1e-5)
            self.assertLess(step(first,last,side+'_IndexF1'), 1e-5)

    def test_rejected_input_leaves_existing_dance_intact(self):
        self.out.write_text('previous', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'No playable body animation'):
            self.export([('カメラ',1,ZERO,IDENTITY)])
        self.assertEqual(self.out.read_text(encoding='utf-8'), 'previous')
