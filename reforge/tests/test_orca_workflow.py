import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import unittest
from reforge.orca_workflow import build_command

class OrcaCommandTests(unittest.TestCase):
    def test_targeted_profile(self):
        self.assertEqual(build_command(["profile","--bot","Admin","--mode","self"]),
            ["orca","bot","set","--bot","Admin","--code-work","self","--json"])
    def test_direct_chat(self):
        self.assertEqual(build_command(["send","--session","session-1","--text","test message","--environment","host1"]),
            ["orca","agent","send","session-1","test message","--environment","host1","--json"])
    def test_wait_same_host(self):
        self.assertEqual(build_command(["--binary","orca-ide","wait","--request","req-1","--environment","host1","--timeout","45"]),
            ["orca-ide","agent","wait","req-1","--environment","host1","--timeout","45","--json"])
    def test_refuse_broad_profile(self):
        with self.assertRaises(SystemExit): build_command(["profile","--mode","self"])
    def test_refuse_timeout_over_limit(self):
        with self.assertRaises(SystemExit): build_command(["wait","--request","r","--timeout","601"])
