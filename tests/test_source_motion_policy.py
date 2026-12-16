"""Portable synthetic source-policy checks; no proprietary assets or game API."""
import copy
import math
import struct
import unittest
from pathlib import Path
from lupa.lua54 import LuaRuntime
from tools.source_motion_policy import audit, dependency_closure, validate_binary, track_statistics
from tools.source_pose import SourcePose
from tests.test_motion_binding_sidecar import as_lua

ROOT = Path(__file__).resolve().parents[1]


def bone(name, parent=-1, pos=(0,0,0), flags=0, **fields):
    return dict(name=name,parent=parent,position=pos,flags=flags,**fields)


def skeleton(bones):
    return dict(bones=[dict(b,id=i) for i,b in enumerate(bones)])


def vmd(records):
    header = b"Vocaloid Motion Data 0002".ljust(30,b"\0") + b"Synthetic".ljust(20,b"\0")
    raw = header + struct.pack("<I",len(records))
    for name,frame,pos,q in records:
        raw += name.encode('cp932').ljust(15,b"\0")+struct.pack('<I3f4f',frame,*pos,q[1],q[2],q[3],q[0])+bytes(64)
    return raw


def motion(records):
    lua=LuaRuntime(encoding=None,unpack_returned_tuples=True)
    reader=lua.execute((ROOT/'autorun/MHWS_VMD_Player/vmd_reader.lua').read_bytes())
    return reader[b'parse'](vmd(records)),reader


class SourceMotionPolicyTest(unittest.TestCase):
    def test_neutral_keyed_donor_allows_cancel_but_active_donor_rejects(self):
        pmx=skeleton([bone('腰'),bone('cancel',0,flags=0x100,inherit=[0,-1])])
        for q in ((1,0,0,0),(-1,0,0,0)):
            m,_=motion([('腰',0,(0,0,0),q),('cancel',0,(0,0,0),(1,0,0,0))])
            result=audit(pmx,m,{'cancel'},())
            self.assertTrue(result['fk_compatible'])
            self.assertTrue(result['append_relations'][0]['zero_append_verified'])
        m,_=motion([('腰',0,(0,0,0),(1,0,0,0)),('腰',2,(0,0,0),(math.sqrt(.5),0,math.sqrt(.5),0)),('cancel',0,(0,0,0),(1,0,0,0))])
        result=audit(pmx,m,{'cancel'},())
        self.assertFalse(result['fk_compatible'])
        self.assertEqual(result['issues'][0]['kind'],'active_or_chained_append_unsupported')

    def test_tiny_nonzero_donor_and_ik_driven_donor_do_not_pass_identity_proof(self):
        pmx=skeleton([bone('driver'),bone('grant',0,flags=0x100,inherit=[0,1])])
        m,_=motion([('driver',0,(1e-12,0,0),(1,0,0,0)),('grant',0,(0,0,0),(1,0,0,0))])
        self.assertFalse(audit(pmx,m,{'grant'},())['fk_compatible'])
        m,_=motion([('driver',0,(0,0,0),(1,0,0,0)),('grant',0,(0,0,0),(1,0,0,0))])
        pmx['bones'].append(dict(bone('IK',flags=0x20,ik=dict(effector=0,links=[])),id=2))
        self.assertFalse(audit(pmx,m,{'grant'},())['fk_compatible'])

    def test_translated_donor_chained_grant_and_zero_ratio(self):
        pmx=skeleton([bone('donor'),bone('grant',0,flags=0x200,inherit=[0,1])])
        m,_=motion([('donor',0,(.1,0,0),(1,0,0,0)),('grant',0,(0,0,0),(1,0,0,0))])
        self.assertFalse(audit(pmx,m,{'grant'},())['fk_compatible'])
        pmx['bones'][1]['inherit'][1]=0
        self.assertTrue(audit(pmx,m,{'grant'},())['fk_compatible'])
        chain=skeleton([bone('a'),bone('b',0,flags=0x100,inherit=[0,-1]),bone('c',1,flags=0x100,inherit=[1,-1])])
        m,_=motion([(name,0,(0,0,0),(1,0,0,0)) for name in ('a','b','c')])
        self.assertFalse(audit(chain,m,{'c'},())['fk_compatible'])

    def test_explicit_unkeyed_intermediate_preserves_parent_motion_not_copied_delta(self):
        pmx=skeleton([bone('parent'),bone('上半身3',0,(0,1,0))])
        q=(math.sqrt(.5),0,0,math.sqrt(.5))
        m,r=motion([('parent',0,(0,0,0),q)])
        result=audit(pmx,m,{'上半身3'},('上半身3',))
        self.assertTrue(result['fk_compatible']);self.assertEqual(result['missing_tracks'],['上半身3'])
        position,rotation=SourcePose(pmx,m,r).at(0).bone_world('上半身3')
        self.assertAlmostEqual(position[0],-1,places=6)
        self.assertAlmostEqual(abs(rotation[0]),math.sqrt(.5),places=6)
        self.assertFalse(audit(pmx,m,{'上半身3'},())['fk_compatible'])

    def test_fixed_axis_key_alignment_rejects_swing_without_repair(self):
        pmx=skeleton([bone('twist',flags=0x400,fixed_axis=(1,0,0))])
        m,_=motion([('twist',0,(0,0,0),(math.sqrt(.5),math.sqrt(.5),0,0))])
        self.assertTrue(audit(pmx,m,{'twist'},())['fk_compatible'])
        m,_=motion([('twist',0,(0,0,0),(math.sqrt(.5),0,math.sqrt(.5),0))])
        result=audit(pmx,m,{'twist'},())
        self.assertFalse(result['fk_compatible'])
        self.assertAlmostEqual(result['fixed_axes'][0]['max_perpendicular'],math.sqrt(.5),places=6)

    def test_missing_invalid_parent_or_grant_and_cycles_reject(self):
        for pmx,names in ((skeleton([bone('a',0)]),{'a'}),
                          (skeleton([bone('a',2)]),{'a'}),
                          (skeleton([bone('a',flags=0x100,inherit=[-1,1])]),{'a'}),
                          (skeleton([bone('a',flags=0x100,inherit=[0,1])]),{'a'}),
                          (skeleton([bone('a')]),{'unknown'})):
            with self.assertRaises(ValueError):dependency_closure(pmx,names)

    def test_relevant_duplicate_and_physics_reject_but_extras_not_in_fk_closure(self):
        pmx=skeleton([bone('body'),bone('extra',flags=0x1000)])
        m,_=motion([('body',0,(0,0,0),(1,0,0,0)),('extra',0,(0,0,0),(1,0,0,0)),('extra',0,(0,0,0),(1,0,0,0))])
        self.assertTrue(audit(pmx,m,{'body'},())['fk_compatible'])
        result=audit(pmx,m,{'extra'},())
        self.assertEqual({r['kind'] for r in result['issues']},{'physics_or_external_parent','duplicate_relevant_frame_keys'})

    def test_binary_nonfinite_bad_quaternion_truncated_and_bound_are_rejected(self):
        raw=vmd([('body',0,(0,0,0),(1,0,0,0))]);self.assertEqual(validate_binary(raw),1)
        for value in (raw[:20],raw[:-1],vmd([('body',0,(float('nan'),0,0),(1,0,0,0))]),
                      vmd([('body',0,(0,0,0),(0,0,0,0))]),vmd([('body',100001,(0,0,0),(1,0,0,0))])):
            with self.assertRaises(ValueError):validate_binary(value)


if __name__=='__main__':unittest.main()
