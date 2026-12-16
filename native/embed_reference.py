"""Compile our own neutral rig into the DLL. No user PMX is bundled."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.reference_rig import comparison_skeleton

Path(sys.argv[1]).write_text('R"rig(' + json.dumps(comparison_skeleton()['bones']) + ')rig"', encoding='utf8')
