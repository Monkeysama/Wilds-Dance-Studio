"""Native pause rollback owns only components actually touched by this lease."""
import unittest
from pathlib import Path
from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]
HARNESS = '''
native_writes={}
function component(kind,value)
    local c={kind=kind,value=value}
    function c:get_type_definition()return {get_full_name=function()return self.kind end}end
    function c:call(method,arg)
        if method=='get_PlayState' or method=='get_Paused' then
            if self.unreadable then return nil end
            return self.value
        end
        native_writes[#native_writes+1]={kind=self.kind,value=arg}
        if self.fail_before then error('before setter') end
        self.value=arg
        if self.fail_after then error('after setter') end
        return self.result
    end
    return c
end
motion=component('via.motion.Motion',0)
fsm=component('via.motion.MotionFsm2',false)
function node(components)
    local n={components=components}
    function n:call(method)
        if method=='get_GameObject' then return {call=function(_,m)
            if m=='get_Components' then return self.components end
        end}end
        if method=='get_Child' then return self.child end
        if method=='get_Next' then return self.next end
    end
    return n
end
transform=node({motion,fsm})
'''


class MotionPauseLeaseTest(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute(HARNESS)
        self.g = self.lua.globals()
        self.lease = self.lua.execute((ROOT / 'autorun/WildsDanceStudio/motion_pause_lease.lua').read_text(encoding='utf-8'))

    def test_capture_pause_and_exact_false_restore(self):
        lease = self.lease.prepare(self.g.transform)
        self.assertEqual(len(lease['items']), 2)
        self.assertTrue(self.lease.pause(lease))
        self.assertEqual(self.g.motion.value, 1)
        self.assertTrue(self.g.fsm.value)
        self.assertTrue(self.lease.verify(lease))
        self.assertTrue(self.lease.restore(lease))
        self.assertEqual(self.g.motion.value, 0)
        self.assertIs(self.g.fsm.value, False)
        count = len(self.g.native_writes)
        self.assertTrue(self.lease.restore(lease))
        self.assertEqual(len(self.g.native_writes), count)

    def test_already_paused_and_changed_before_acquisition_never_resume_foreign_state(self):
        self.g.fsm.value = True
        rejected = self.lease.prepare(self.g.transform)
        self.assertIsNone(rejected[0])
        self.assertEqual(len(self.g.native_writes), 0)
        self.g.fsm.value = False
        lease = self.lease.prepare(self.g.transform)
        self.g.motion.value = 1
        self.assertIsNone(self.lease.pause(lease)[0])
        self.assertTrue(self.lease.restore(lease))
        self.assertEqual(self.g.motion.value, 1)
        self.assertEqual(len(self.g.native_writes), 0)

    def test_partial_throw_or_false_setter_is_rolled_back_only_for_touched_components(self):
        for failure in ('fail_after', 'fail_before', 'false'):
            with self.subTest(failure=failure):
                self.setUp()
                self.lua.execute("third=component('via.motion.Motion',2);transform.components[3]=third")
                lease = self.lease.prepare(self.g.transform)
                if failure == 'false':
                    self.g.fsm.result = False
                else:
                    self.g.fsm[failure] = True
                self.assertIsNone(self.lease.pause(lease)[0])
                self.g.fsm.fail_after = False
                self.g.fsm.fail_before = False
                self.g.fsm.result = None
                self.assertTrue(self.lease.restore(lease))
                self.assertEqual(self.g.motion.value, 0)
                self.assertFalse(self.g.fsm.value)
                self.assertEqual(self.g.third.value, 2)
                self.assertEqual(len(self.g.native_writes), 4 if failure != 'fail_before' else 3)

    def test_restore_failure_retains_ownership_until_retry_readback_succeeds(self):
        lease = self.lease.prepare(self.g.transform)
        self.assertTrue(self.lease.pause(lease))
        self.g.motion.fail_before = True
        result = self.lease.restore(lease)
        self.assertIsNone(result[0])
        self.assertTrue(lease.acquired)
        self.assertFalse(self.g.fsm.value)
        self.assertTrue(lease['items'][1].touched)
        self.g.motion.fail_before = False
        self.assertTrue(self.lease.restore(lease))
        self.assertFalse(lease.acquired)

    def test_managed_indexed_array_and_dense_elements_match_existing_scan_contract(self):
        for array in (
            "{call=function(_,m,i)if m=='get_Count'then return 2 elseif m=='get_Item(System.Int32)' then return ({motion,fsm})[i+1]end end}",
            "{get_size=function()return 2 end,get_element=function(_,i)return ({motion,fsm})[i+1] end}",
            "{get_elements=function()return {motion,fsm}end}",
        ):
            with self.subTest(array=array):
                self.lua.execute('transform.components=' + array)
                lease = self.lease.prepare(self.g.transform)
                self.assertNotIsInstance(lease, tuple, lease)
                self.assertEqual(len(lease['items']), 2)
        self.assertEqual(len(self.g.native_writes), 0)

    def test_cycles_limits_missing_root_and_invalid_arrays_fail_before_writes(self):
        for code in (
            'transform.child=transform',
            'transform.child=node({});transform.child.next=transform.child',
            'local t=transform;for i=1,17 do t.child=node({});t=t.child end',
            'local t=transform;transform.child=node({});t=transform.child;for i=1,512 do t.next=node({});t=t.next end',
            'transform.components={fsm}',
            'transform.components={}',
            'transform.components={get_size=function()return 513 end}',
            'transform.components={get_size=function()return 2 end,get_element=function()return nil end}',
            'motion.unreadable=true',
            'fsm.unreadable=true',
        ):
            with self.subTest(code=code):
                self.setUp()
                self.lua.execute(code)
                rejected = self.lease.prepare(self.g.transform)
                self.assertIsNone(rejected[0])
                self.assertEqual(len(self.g.native_writes), 0)

    def test_motion_only_player_matches_historical_inventory_and_never_scans_root_siblings(self):
        self.lua.execute('''
            transform.components={motion}
            -- 35 player nodes, 14 Motion, 0 Fsm2; root sibling is NOT the player.
            local last=nil
            for index=1,34 do
                local child=node(index<=13 and {component('via.motion.Motion',0)} or {})
                if last then last.next=child else transform.child=child end
                last=child
            end
            fsm.value=true
            transform.next=node({fsm})
        ''')
        lease = self.lease.prepare(self.g.transform)
        self.assertNotIsInstance(lease, tuple, lease)
        self.assertEqual(lease.nodes, 35)
        self.assertEqual(lease.motion_count, 14)
        self.assertEqual(lease.fsm_count, 0)
        self.assertEqual(lease.root_motion, 1)
        self.assertTrue(self.lease.pause(lease))
        self.assertTrue(self.lease.verify_identity(lease, self.g.transform))
        self.assertTrue(self.lease.restore(lease))
        self.assertEqual(len(self.g.native_writes), 28)
        self.assertTrue(self.g.fsm.value)

    def test_missing_root_has_complete_scan_evidence_and_no_pause_attempt(self):
        self.lua.execute('transform.components={};transform.child=node({motion})')
        rejected = self.lease.prepare(self.g.transform)
        self.assertIsNone(rejected[0])
        self.assertIn('root Motion missing', rejected[1])
        self.assertEqual(rejected[2].root_motion, 0)
        self.assertEqual(rejected[2].motion_count, 1)
        self.assertTrue(rejected[2].traversal_complete)
        self.assertEqual(len(self.g.native_writes), 0)


if __name__ == '__main__':
    unittest.main()
