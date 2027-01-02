#!/usr/bin/env python3
"""Run against a built native binary and the Python reference from #12.
Usage: python native/tests/reforge_parity.py /path/to/qiming [--unified]
Python is a developer test dependency, not a runtime dependency.
"""
from pathlib import Path
import json, os, subprocess, sys, tempfile, unittest
from unittest.mock import patch
repo=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo))
from reforge.audit import analyze
from reforge.route import next_model
from reforge.tests import test_rsi
binary=Path(sys.argv[1]).resolve()
entry=[str(binary)]+(["reforge"] if "--unified" in sys.argv else [])
def cli(*args,data=None,env=None,cwd=repo):
    return subprocess.run([*entry,*map(str,args)],input=data,text=True,capture_output=True,timeout=25,env=env,cwd=cwd)
class CLI(unittest.TestCase):
    def parsed(self, *args, data=None):
        r=cli(*args,data=data)
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)
    def test_audit(self):
        sample={"task":"T-1","scope":"dev:t","kind":"workflow_approval","minutes":2}
        cases=[[],[sample],[sample,sample|{"minutes":1.25,"extra":"redact"}],
               [sample,sample|{"kind":"scope_change"},sample,sample], [sample,sample|{"scope":"other"},sample|{"task":"n"}],
               [sample|{"kind":"required_control"}]*2, [sample|{"kind":"overdesign"}], [sample|{"minutes":0}]*2,
               [{k:v for k,v in sample.items() if k!="minutes"}]*2]
        for events in cases:
            with self.subTest(events=events):
                self.assertEqual(self.parsed("audit","-",data="\n".join(map(json.dumps,events))),analyze(events))
        for bad in [sample|{"minutes":True},sample|{"scope":""}, sample|{"minutes":-1},sample|{"task":"abc中文"}, sample|{"kind":"?"},sample|{"minutes":None}]:
            self.assertNotEqual(cli("audit","-",data=json.dumps(bad)).returncode,0,bad)
        self.assertNotEqual(cli("audit","-",data="{{").returncode,0)
        self.assertEqual(self.parsed("audit",repo/"reforge/examples/events.jsonl")["avoidable_minutes_estimate"],4)
    def test_route(self):
        e={"task":"t","scope":"dev","model":"a","kind":"reasoning_error","fingerprint":"x","progress":False}
        for history in [[],[e],[e,e],[e]*3,[e,e|{"kind":"required_control"}],[e,e|{"kind":"provider_refusal"}],[e,e|{"kind":"environment_error"}],[e,e|{"model":None}],[e,e|{"fingerprint":"y"}],[e,e|{"progress":True}],[e,e|{"progress":0}],[e,e|{"task":"other"}],[e,e|{"progress":True},e]]:
            for threshold in [-1,1,2,3]:
                self.assertEqual(self.parsed("route","-","a","b","--threshold",str(threshold),data=json.dumps(history)),{"next_model":next_model(history,["a","b"],threshold)})
    def test_observer_and_orca(self):
        e={"task":"1","scope":"dev","kind":"workflow_approval","ignored":"not included"}
        self.assertEqual(self.parsed("observe",data=json.dumps(e)),{k:v for k,v in e.items() if k!="ignored"}|{"minutes":0})
        ignored=cli("observe",data="{}")
        self.assertEqual((ignored.returncode,ignored.stdout),(0,""))
        self.assertIn("ignored",ignored.stderr)
        from reforge.orca_workflow import build_command
        with tempfile.TemporaryDirectory() as temp:
            # The first argv word names a local Python script. This also
            # exercises the native host process API on Windows without sh.
            recorder=sys.executable
            for name in ("bot", "agent"):
                (Path(temp)/name).write_text(
                    "import sys, pathlib\nprint(pathlib.Path(sys.argv[0]).name)\n"
                    "print(*sys.argv[1:], sep='\\n')\n")
            for args in [
                ["profile","--bot","Demo","--mode","self"],
                ["send","--session","session","--text","--lang","--environment","local"],
                ["wait","--request","req","--environment","local","--timeout","45"]]:
                actual=cli("orca","--binary",recorder,*args,cwd=temp)
                self.assertEqual(actual.returncode,0,actual.stderr)
                self.assertEqual(actual.stdout.splitlines(),(build_command(["--binary",str(recorder),*args])[1:] if "--lang" not in args else ["agent","send","session","--lang","--environment","local","--json"]))
            (Path(temp)/"agent").write_text("raise SystemExit(37)")
            self.assertEqual(cli("orca","--binary",recorder,"wait","--request","r",cwd=temp).returncode,37)
            for args in [["profile","--mode","self"],["wait","--request","r","--timeout","999"],["send","--text","x"]]:
                self.assertNotEqual(cli("orca","--binary",recorder,*args,cwd=temp).returncode,0)
    def test_measured_comparator_replay(self):
        rows=json.loads((repo/"reforge/native/observed_sample.json").read_text())
        for row in rows:
            for field in ["baseline","candidate"]:
                row[field]["elapsed_ns"]=round(row[field].pop("seconds")*1e9)
        r=cli("compare",data=json.dumps(rows))
        self.assertEqual((r.returncode,r.stdout.strip()),(0,"candidate"))
    def test_learn_failure_budget(self):
        import time
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp); (p/"seed").mkdir(); (p/"goal").write_text("x"*300000); (p/"initial").write_text("baseline")
            marker=str(p/"started")
            spec=dict(seed="seed",goal="goal",initial="initial",
                      runner=[sys.executable,"-c","pass"],
                      judge=[sys.executable,"-c",'print(\'{"passed":0,"total":6,"cases":"dev"}\')'],
                      proposer=[sys.executable,"-c","import pathlib,sys,time; pathlib.Path(sys.argv[1]).touch(); time.sleep(8)",marker],
                      rounds=1,timeout=1)
            fn=p/"spec.json"; fn.write_text(json.dumps(spec))
            start=time.monotonic(); r=cli("learn",fn)
            self.assertNotEqual(r.returncode,0)
            self.assertTrue(Path(marker).exists(), "timeout must exercise the proposer")
            self.assertLess(time.monotonic()-start,4,"native loop must enforce the proposer timeout even when its stdin is not consumed")

    def test_proposer_drains_large_input(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            (p / "seed").mkdir()
            (p / "initial").write_text("original")
            (p / "goal").write_text("z" * 300000)
            spec = dict(seed="seed", initial="initial", goal="goal", rounds=1, timeout=3,
                        runner=[sys.executable, "-c", "pass"],
                        judge=[sys.executable, "-c", 'print(\'{"passed":1,"total":1}\')'],
                        proposer=[sys.executable, "-c",
                                  "import json,sys,time; time.sleep(0.05); "
                                  "assert json.load(sys.stdin)['goal']=='z'*300000; "
                                  "print('original',end='')"])
            path = p / "spec.json"
            path.write_text(json.dumps(spec))
            self.assertEqual(self.parsed("learn", path)["selected"], "original")

    def test_locales(self):
        for lang,fragment in [("zh-CN","重复"),("zh-TW","重複"),("en","Reforge"),("ja","重複")]:
            self.assertIn(fragment,cli("--lang",lang,"--help").stdout)
            self.assertIn(fragment,cli("--help",env=dict(os.environ,QIMING_LANG=lang)).stdout)
    def test_real_loop(self):
        def native(spec,base):
            fn=Path(base)/"native-spec.json"
            fn.write_text(json.dumps(spec))
            return self.parsed("learn",fn)
        # Reuse the existing reference test with accepting and rejecting judges. Results
        # come from independent external processes, not fixtures scored by Reforge.
        with patch.object(test_rsi,"run",native):
            test_rsi.RSITests("test_real_subprocess_and_holdout").test_real_subprocess_and_holdout()
            with tempfile.TemporaryDirectory() as temp:
                p=Path(temp)
                (p/"seed").mkdir(); (p/"seed"/"clean").write_text("seed")
                (p/"goal").write_text("six outcomes"); (p/"initial").write_text("old")
                runner=[sys.executable,"-c","from pathlib import Path; import sys; assert Path('clean').read_text() == 'seed'; Path('result').write_bytes(Path(sys.argv[1]).read_bytes())","{strategy}"]
                judge=[sys.executable,"-c","from pathlib import Path; import sys,json; print(json.dumps(dict(passed=6 if (Path(sys.argv[1])/'result').read_text()=='new' else 0, total=6,cases=sys.argv[2])))","{workspace}","{split}"]
                proposer=[sys.executable,"-c","import sys,json; assert 'development_scores' in json.load(sys.stdin); print('new',end='')"]
                spec=dict(seed="seed",goal="goal",initial="initial",rounds=2,timeout=3,runners={"a":runner,"b":runner},judge=judge,proposer=proposer)
                result=native(spec,p)
                self.assertTrue(result["promotable"])
                self.assertEqual(result["selected"],"new")
                self.assertEqual({k:v["passed"] for k,v in result["holdout_candidate"].items()},{"a":6,"b":6})
                self.assertFalse((p/"seed"/"result").exists())
if __name__=="__main__":
    unittest.main(argv=[__file__],verbosity=2)

