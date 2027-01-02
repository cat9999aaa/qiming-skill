"""Offline synthetic checks for the optional version quality gate."""
from pathlib import Path
import os
import json
import subprocess
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from animation_trial import compare, witness, plan, load, require_release, PROMPT, digest
from types import SimpleNamespace
import poll_policy as schedule
from ci_trace import project


class Gate(unittest.TestCase):
    def test_sample_floor_and_failures(self):
        self.assertEqual(compare([5, 5], 0)["status"], "insufficient")
        self.assertEqual(compare([0]*5, 0)["status"], "noninferior")
        self.assertEqual(compare([-2]*10, 0)["status"], "not_demonstrated")
        self.assertEqual(compare([1]*5, 1)["status"], "failed_render")

    def test_publisher_recomputes_both_tiers(self):
        doc = dict(schema="animation-v1", engine="1"*64, previous="2"*64, lock="3"*64,
                   prompt=digest(PROMPT.encode()), results=[
                       dict(model=model, effort="default", control=arm, **compare([0]*6, 0))
                       for model in ("slow", "fast") for arm in ("none", "previous")])
        require_release(doc, "1"*64)
        with self.assertRaises(ValueError):
            require_release(doc, "2"*64)
        with self.assertRaises(ValueError):
            require_release(dict(doc, results=doc["results"][:2]), "1"*64)
        doc["results"][2]["deltas"] = [-2]*6
        with self.assertRaises(ValueError):
            require_release(doc, "1"*64)

    def test_cost_with_failure_veto(self):
        def cases(start):
            return [dict(group=f"{i:064x}", receipt=f"{i+100:064x}", failed=i%3 == 0, duration=61)
                    for i in range(start, start+8)]

        dev, held = cases(0), cases(8)
        old = bytes([38, 38])
        new = schedule.fit(dev, old)
        self.assertTrue(schedule.evaluate(dev, held, old, new)["promote"])
        for row in held:
            if row['failed']:
                row['duration'] = 38
        self.assertFalse(schedule.evaluate(dev, held, old, new)["promote"])
        with self.assertRaises(ValueError):
            schedule.evaluate(dev, dev, old, new)
        with self.assertRaises(ValueError):
            schedule.fit([dict(v, duration=0) for v in dev], old)

    @unittest.skipUnless(os.getenv("QIMING_TEST_BINARY"), "requires a native build")
    def test_learning_requires_actual_native_receipts(self):
        # Synthetic wiring only, never eligible for a product claim.
        exe = Path(os.environ["QIMING_TEST_BINARY"]).resolve(strict=True)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root/"native.sqlite"
            def call(op, rows=()):
                data = b"".join(json.dumps(r).encode()+b"\n" for r in rows)
                result = subprocess.check_output([exe, "reforge", "loop", op, "--home", root,
                                                  "--scope", "animation", "--client", "codex"],
                                                 input=data, env=dict(os.environ, QIMING_UPDATES="off"))
                return json.loads(result.splitlines()[-1])
            call("status")
            with self.assertRaises(ValueError):
                witness(db)
            jobs, reviews = [], []
            for i in range(16):
                author, reader = ("writer", "editor") if i % 4 == 0 else ("editor", "writer")
                ref = dict(id=f"ref{i}", subject=f"draft{i}", sender="writer", recipient="editor")
                jobs.append(dict(task_id=f"job{i}", call_id="u", kind="input", subject=ref["subject"],
                                 sender=author, recipient=reader, text=f"note{i}", context=[ref]))
                reviews.append(dict(task=f"job{i}", uid="u", group=f"batch{i}", evidence=f"check{i}",
                                    expected=ref["id"] if i % 4 else ""))
            call("run", jobs)
            self.assertTrue(call("verify", reviews)["promoted"])
            self.assertEqual(witness(db)["rounds"], 1)
            study = root/"trial"
            plan(SimpleNamespace(candidate=exe, learned=db, pairs=2, tier=[["dummy", "low"]], root=study))
            info = load(study/"lock.json")
            self.assertEqual(info["study"], "learning")
            for r in info["rows"]:
                slot = study/"runs"/r["alias"]
                host = load(slot/"receipt.json")["host"]
                if r["engine"] == "none":
                    self.assertFalse(host)
                else:
                    self.assertEqual(host["policy"] == info["learned"]["policy"], r["engine"] == "candidate")
            call("rollback")
            with self.assertRaises(ValueError):
                witness(db)

    def test_independent_install_receipt(self):
        def instant(n):
            return f"2026-01-01T00:00:{n:02d}Z"

        def job(name, start, step):
            return dict(name=name, databaseId=start, startedAt=instant(start),
                        completedAt=instant(start+2), conclusion="success",
                        steps=[dict(name=step, conclusion="success")])

        jobs = [job("build", 2, "Build, install and verify native CLI"),
                job("verify-bookworm", 6, "Install and execute in Debian 12")]
        run = dict(headSha="a"*40, databaseId=1, jobs=jobs, createdAt=instant(1), status="completed")
        run.update(attempt=1, conclusion="success", updatedAt="2030-01-01T00:00:00Z")
        self.assertEqual(schedule.observation(run)["duration"], 7)
        events, trace, verdict = project(run, "demo", "0"*64, dict(files=3))
        self.assertTrue(verdict["accepted"])
        self.assertEqual(verdict["usable_ms"]-trace["request_ms"], 7000)
        self.assertEqual(trace["nodes"], ["verify-bookworm"])
        self.assertNotIn("retries", trace)
        jobs[1]["conclusion"] = "cancelled"
        with self.assertRaises(ValueError):
            project(run, "demo", "0"*64, dict(files=3))


if __name__ == "__main__":
    unittest.main()
