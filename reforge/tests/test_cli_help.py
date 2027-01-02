"""Exercise real CLI processes, not translation string mocks."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
NATIVE = Path(os.environ.get("REFORGE_TEST_BINARY", HERE / "native" / ("reforge.exe" if os.name == "nt" else "reforge")))
LANGUAGES = ["zh-CN", "zh-TW", "en", "ja"]
EXPECTED = {
    "audit.py": ("离线统计", "離線統計", "Analyze classified", "オフライン"),
    "route.py": ("推理错误", "推理錯誤", "reasoning errors", "推論エラー"),
    "rsi.py": ("外置学习循环", "外置學習迴圈", "External learning loop", "外部学習ループ"),
    "orca_workflow.py": ("轻量封装", "輕量封裝", "Thin wrapper", "軽量ラッパー"),
}

class LocalizedHelpTests(unittest.TestCase):
    def call(self, script, args, lang=None):
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env.pop("QIMING_LANG",None)
        if lang:
            env["QIMING_LANG"] = lang
        return subprocess.check_output([sys.executable, str(HERE / script), *args],
                                       cwd=HERE, env=env, encoding="utf-8")

    def test_help_for_all_tools_and_languages(self):
        for script, expected in EXPECTED.items():
            for lang, phrase in zip(LANGUAGES, expected):
                with self.subTest(script=script, lang=lang):
                    self.assertIn(phrase, self.call(script, ["--lang",lang,"--help"]))
        self.assertIn(EXPECTED["audit.py"][0], self.call("audit.py",["--help"]))
        self.assertIn(EXPECTED["audit.py"][3], self.call("audit.py",["--help"],"ja"))
        self.assertIn(EXPECTED["audit.py"][2], self.call("audit.py",["--lang","en","--help"],"ja"))
        self.assertIn("向指定聊天傳送", self.call("orca_workflow.py",["--lang","zh-TW","send","--help"]))

    def test_json_contract_identical(self):
        outputs = [json.loads(self.call("audit.py", ["--lang",lang,"examples/events.jsonl"])) for lang in LANGUAGES]
        self.assertTrue(all(x == outputs[0] for x in outputs))
        self.assertEqual(outputs[0]["decision"],"review-only")

    @unittest.skipUnless(NATIVE.is_file(), "native binary not built")
    def test_native_help(self):
        binary = str(NATIVE)
        expected = ["比较已验证", "比較已驗證", "Compare verified", "検証済み"]
        for lang, phrase in zip(LANGUAGES, expected):
            out = subprocess.check_output([binary,"--lang",lang,"--help"], encoding="utf-8")
            self.assertIn(phrase, out)
        self.assertIn(expected[0],subprocess.check_output([binary,"--help"],encoding="utf-8"))
