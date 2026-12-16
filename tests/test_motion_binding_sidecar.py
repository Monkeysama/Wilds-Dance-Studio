"""Lua sidecar parser is strict, read-only, and half-frame indexed."""
import copy
import json
import unittest
from pathlib import Path

from lupa import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures/MHWS_VMD_Player/motion_binding_bake_reference_2026-10-02_v2.json"
MODULE = ROOT / "autorun/MHWS_VMD_Player/motion_binding_bake.lua"


def as_lua(lua, value):
    if isinstance(value, dict):
        return lua.table_from({
            (key.encode() if isinstance(key, str) else key): as_lua(lua, item)
            for key, item in value.items()
        })
    if isinstance(value, list):
        return lua.table_from([as_lua(lua, item) for item in value])
    if isinstance(value, str):
        return value.encode()
    return value


@unittest.skipUnless(FIXTURE.exists(), "sidecar fixture unavailable")
class MotionBindingSidecarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lua = LuaRuntime(encoding=None)
        cls.module = cls.lua.execute(MODULE.read_bytes())
        cls.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def parse(self, data):
        result = self.module[b"parse"](as_lua(self.lua, data))
        return result if isinstance(result, tuple) else (result, None)

    def test_fixture_parses_and_samples_only_half_frames(self):
        result, error = self.parse(self.data)
        self.assertIsNotNone(result, error)
        self.assertEqual(result[b"sample_count"], 2157)
        self.assertFalse(result[b"approved_for_runtime"])
        sample = self.module[b"sample"](result, 752.5)
        self.assertAlmostEqual(sample[b"frame"], 752.5)
        count = self.lua.eval(b"function(value) local n=0 for _ in pairs(value) do n=n+1 end return n end")
        self.assertEqual(count(sample[b"upper_local"]), 12)
        missing, missing_error = self.module[b"sample"](result, 752.25)
        self.assertIsNone(missing)
        self.assertIn(b"half-frame", missing_error)

    def test_authorization_identity_and_frame_mutations_fail_closed(self):
        mutations = []
        tampered = copy.deepcopy(self.data)
        tampered["approved_for_runtime"] = True
        mutations.append((tampered, b"cannot authorize runtime"))
        tampered = copy.deepcopy(self.data)
        tampered["frames"][1]["frame"] = 0.75
        mutations.append((tampered, b"nonsequential"))
        tampered = copy.deepcopy(self.data)
        tampered["frames"][1]["upper_local"].pop("L_Hand")
        mutations.append((tampered, b"L_Hand"))
        tampered = copy.deepcopy(self.data)
        tampered["source_vmd_sha256"] = "0" * 63 + "x"
        mutations.append((tampered, b"SHA-256"))
        for data, expected in mutations:
            with self.subTest(expected=expected):
                result, error = self.parse(data)
                self.assertIsNone(result)
                self.assertIn(expected, error)

    def test_load_rejects_paths_outside_bindings(self):
        self.lua.globals()[b"sidecar_table"] = as_lua(self.lua, self.data)
        self.lua.execute(b"json={load_string=function(_) return sidecar_table end}; fs={read=function(_) return '{}' end}")
        result = self.module[b"load"](b"MHWS_VMD_Player\\bindings\\dance-reference.json")
        self.assertIsNotNone(result)
        rejected, error = self.module[b"load"](b"MHWS_VMD_Player\\profiles\\dance.json")
        self.assertIsNone(rejected)
        self.assertIn(b"path rejected", error)


if __name__ == "__main__":
    unittest.main()
