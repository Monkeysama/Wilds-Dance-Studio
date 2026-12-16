"""Source footer switches cannot be silently ignored during analytic IK export."""
import struct
import unittest
from tools.vmd_sections import inspect_sections, audit_leg_ik
from tests.test_source_motion_policy import vmd


def tail(states):
    raw=struct.pack('<4I',0,0,0,0)+struct.pack('<I',len(states))
    for frame,visible,switches in states:
        raw+=struct.pack('<IBI',frame,visible,len(switches))
        for name,enabled in switches:
            raw+=name.encode('cp932').ljust(20,b'\0')+bytes([enabled])
    return raw


class VmdSectionsTest(unittest.TestCase):
    def setUp(self):self.raw=vmd([('body',0,(0,0,0),(1,0,0,0))])

    def test_absent_optional_tail_and_zero_states_keep_declared_initial_ik_policy(self):
        for data in (self.raw,self.raw+tail([])):
            sections=inspect_sections(data);r=audit_leg_ik(sections,10)
            self.assertTrue(r['analytic_leg_ik_compatible'])
            self.assertEqual(r['authored_events'],[])

    def test_leg_ik_true_and_toe_false_is_not_a_foot_setter_or_toe_expansion(self):
        data=self.raw+tail([(0,1,[('左足ＩＫ',1),('右足ＩＫ',1),('左つま先ＩＫ',0)])])
        sections=inspect_sections(data);r=audit_leg_ik(sections,10)
        self.assertTrue(sections['tail_complete']);self.assertTrue(r['analytic_leg_ik_compatible'])
        self.assertEqual(len(r['authored_events']),2)
        self.assertTrue(r['toe_switches_not_evaluated'])

    def test_disabled_interval_rejects_even_when_later_reenabled(self):
        data=self.raw+tail([(0,1,[('左足ＩＫ',1)]),(5,1,[('左足ＩＫ',0)]),(8,1,[('左足ＩＫ',1)])])
        sections=inspect_sections(data)
        r=audit_leg_ik(sections,10);self.assertFalse(r['analytic_leg_ik_compatible'])
        self.assertEqual(r['issues'][0]['frame'],5)
        self.assertTrue(audit_leg_ik(sections,4)['analytic_leg_ik_compatible'])

    def test_truncated_sections_unknown_bytes_duplicate_and_bad_flags_reject(self):
        for data in (self.raw+b'\0', self.raw+struct.pack('<I',0xffffffff),
                     self.raw+tail([])+b'bad', self.raw+tail([(0,1,[('左足ＩＫ',2)])]),
                     self.raw+tail([(0,1,[('左足ＩＫ',1),('左足ＩＫ',1)])]),
                     self.raw+tail([(0,1,[]),(0,1,[])])):
            with self.assertRaises(ValueError):inspect_sections(data)


if __name__=='__main__':unittest.main()
