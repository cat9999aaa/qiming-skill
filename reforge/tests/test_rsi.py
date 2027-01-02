import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import json
import tempfile
import unittest
from reforge.rsi import better, run

NATIVE = Path(os.environ.get("REFORGE_TEST_BINARY", Path(__file__).resolve().parents[1] / "native" / ("reforge.exe" if os.name == "nt" else "reforge")))

class RSITests(unittest.TestCase):
    def test_result_first(self):
        self.assertTrue(better({"passed":6,"total":6,"seconds":100}, {"passed":0,"total":6,"seconds":1}))
        self.assertFalse(better({"passed":5,"total":6,"seconds":1}, {"passed":6,"total":6,"seconds":100}))
        self.assertFalse(better({"passed":6,"total":6,"seconds":100}, {"passed":6,"total":6,"seconds":100}))
        self.assertTrue(better({"passed":6,"total":6,"seconds":9}, {"passed":6,"total":6,"seconds":10}))
        self.assertFalse(better({"passed":0,"total":6,"seconds":1}, {"passed":0,"total":6,"seconds":10}))

    def test_real_subprocess_and_holdout(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root); seed=p/"seed"; seed.mkdir(); (seed/"state").write_text("clean")
            (p/"goal").write_text("make six outcomes pass")
            (p/"initial").write_text("bad")
            (p/"agent.py").write_text("import pathlib,sys\nassert pathlib.Path('state').read_text()=='clean'\npathlib.Path('result').write_text(pathlib.Path(sys.argv[1]).read_text())\n")
            (p/"judge.py").write_text("import pathlib,sys,json\nv=(pathlib.Path(sys.argv[1])/'result').read_text()\nprint(json.dumps({'passed':6 if v=='good' and sys.argv[2]=='dev' else (6 if v=='bad' and sys.argv[2]=='holdout' else 0), 'total':6}))\n")
            (p/"proposer.py").write_text("print('good', end='')")
            spec={"seed":"seed","goal":"goal","initial":"initial","runner":[sys.executable,str(p/"agent.py"),"{strategy}"],
                  "judge":[sys.executable,str(p/"judge.py"),"{workspace}","{split}"],
                  "proposer":[sys.executable,str(p/"proposer.py")],"rounds":1,"timeout":10}
            result=run(spec,p)
            self.assertEqual(result["development_winner"],"good")
            self.assertFalse(result["promotable"])
            self.assertEqual(result["selected"],"bad")
            self.assertFalse((seed/"result").exists())
            # Same real processes; judge recognizes good in both cohorts.
            (p/"judge.py").write_text("import pathlib,sys,json\nv=(pathlib.Path(sys.argv[1])/'result').read_text()\nprint(json.dumps({'passed':6 if v=='good' else 0,'total':6}))\n")
            result=run(spec,p)
            self.assertTrue(result["promotable"])
            self.assertEqual(result["selected"],"good")

    @unittest.skipUnless(NATIVE.is_file(), "native binary not built on this host")
    def test_native_selection(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root); seed=p/"seed"; seed.mkdir()
            (p/"goal").write_text("real target")
            (p/"initial").write_text("bad")
            (p/"agent.py").write_text("import pathlib,sys\npathlib.Path('result').write_text(pathlib.Path(sys.argv[1]).read_text())\n")
            (p/"judge.py").write_text("import pathlib,sys,json\nv=(pathlib.Path(sys.argv[1])/'result').read_text()\nprint(json.dumps({'passed':6 if v=='good' else 0, 'total':6, 'cases':sys.argv[2]}))\n")
            (p/"proposer.py").write_text("print('good', end='')")
            argv=[sys.executable,str(p/"agent.py"),"{strategy}"]
            result=run({"seed":"seed","goal":"goal","initial":"initial","runners":{"one":argv,"two":argv},
                        "judge":[sys.executable,str(p/"judge.py"),"{workspace}","{split}"],
                        "proposer":[sys.executable,str(p/"proposer.py")],"rounds":1,"timeout":10,
                        "native_scorer":str(NATIVE)},p)
            self.assertTrue(result["promotable"])
            self.assertEqual(result["selected"],"good")

if __name__=="__main__": unittest.main()
