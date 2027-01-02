import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from reforge.forum import collect, record


class BoardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.board = Path(directory.name) / "board"
        self.private = self.board.with_name("archive")

    def test_cli_archives_raw_but_only_projects_metadata(self):
        raw = '{"id": "hidden", "text": "隐藏", "error": "hidden", "exitCode": 2}\r\n'.encode()
        script = Path(__file__).parents[1] / "forum.py"
        subprocess.run([sys.executable, str(script), str(self.board),
                        "--private", str(self.private)], input=raw * 2, check=True)
        stored, = (self.private / "events").glob("*.json")
        stream, = (self.private / "streams").glob("*.json")
        self.assertEqual(json.loads(stream.read_bytes()), [stored.stem] * 2)
        self.assertEqual(stored.read_bytes(), raw)
        for topic in ("failures", "traces"):
            path, = (self.board / topic).iterdir()
            report = json.loads(path.read_bytes())
            self.assertEqual(set(report), {"id_ref", "exitCode", "error"})
            self.assertIs(report["error"], True)
            self.assertNotIn(b"hidden", path.read_bytes())

    def test_absence_is_not_success_or_failure(self):
        collect(self.board, self.private, io.BytesIO(b'{"task":"x"}\n'))
        self.assertFalse((self.board / "failures").exists())
        path, = (self.board / "traces").iterdir()
        self.assertEqual(list(json.loads(path.read_bytes())), ["task_ref"])
        collect(self.board, self.private, [b'{"feedback":"reject","diff_ratio":0.6}'])
        path, = (self.board / "failures").iterdir()
        self.assertEqual(json.loads(path.read_bytes()), {"feedback": "reject", "diff_ratio": 0.6})

    def test_allowlist_applies_recursively_and_deduplicates(self):
        report = {"candidate": {"passed": 2, "total": 3, "prompt": "hidden"},
                  "promotable": False, "policy_sha256": "hidden"}
        path = record(self.board, "comparisons", report)
        safe = {"candidate": {"total": 3, "passed": 2}, "promotable": False}
        self.assertEqual(json.loads(path.read_bytes()), safe)
        self.assertEqual(path, record(self.board, "comparisons", safe))
        data = {"weights": [1, -2], "bytes": 8}
        self.assertEqual(json.loads(record(self.board, "candidates", data).read_bytes()), data)
        for bad in ([0] * 33, [True], [-32769], ["hidden"]):
            with self.assertRaises(ValueError):
                record(self.board, "candidates", {"weights": bad})

    def test_bad_input_and_overlapping_directories(self):
        for private in (self.board, self.board / "inside", self.board.parent):
            with self.assertRaises(ValueError):
                collect(self.board, private, [b"{}"])
        with self.assertRaises(ValueError):
            record(self.board, "../outside", {})
        for bad in (b"null", b'{"x":NaN}', b"\xff"):
            with self.assertRaisesRegex(ValueError, "line 1"):
                collect(self.board, self.private, [bad])
        self.assertFalse(self.board.exists())

    def test_redirected_topic_rejected(self):
        self.board.mkdir()
        self.private.mkdir()
        try:
            (self.board / "traces").symlink_to(self.private, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        with self.assertRaises(ValueError):
            record(self.board, "traces", {})
        self.assertFalse(list(self.private.iterdir()))
