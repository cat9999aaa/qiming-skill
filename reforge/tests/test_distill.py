"""Synthetic independent judges, immutable splits and error grouping."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from reforge import distill as d
from reforge.forum import findings
from reforge.inbox import policy


def fixture(uid, group, root):
    event = dict(id=uid, subject="re: "+uid, text=uid,
                 context=[dict(id=root, subject=uid)])
    return dict(group=group, event=event, expected=root)


class Distillation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe, self.dev, self.hold, self.exp = (
            self.root / n for n in ("bin", "dev", "hold", "exp"))
        self.exe.write_bytes(b"test")
        self.dev.write_bytes(d.encode([fixture("a", "dev", "r")]))
        self.hold.write_bytes(d.encode([fixture("b", "test", "s")]))

    def freeze(self):
        d.freeze(self.dev, self.hold, self.exp, "s")

    def test_contamination(self):
        for row in (fixture("b", "dev", "s"), fixture("b", "g", "r"),
                    fixture("a", "test", "s")):
            self.hold.write_bytes(d.encode([row]))
            with self.assertRaises(ValueError):
                self.freeze()
        for name in ("expected", "target", "accepted", "label", "source"):
            row = fixture("b", "test", "s")
            row["event"][name] = "s"
            with self.assertRaises(ValueError):
                d.corpus(d.encode([row]))

    def test_changed_cases(self):
        self.freeze()
        self.dev.write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "frozen"):
            d.run(self.exe, self.dev, self.hold, self.exp)

    def test_development_only_and_rollback(self):
        self.freeze()
        def runner(exe, events, w):
            e, = events
            self.assertNotIn("expected", e)
            if e["id"] == "b":
                self.assertTrue((self.exp / "finalist.json").exists())
            return [dict(id=e["id"], link="" if w == d.BASE else e["context"][0]["id"])], 10
        with patch.object(d, "invoke", runner):
            report = d.run(self.exe, self.dev, self.hold, self.exp, budget=8)
            self.assertTrue(report["promotable"])
            self.assertEqual(policy(self.exe, "s", self.exp), (0, 1))
            self.assertEqual(policy(self.exe, "s", self.exp, rollback=True), d.BASE)
            with self.assertRaises(ValueError):
                policy(self.exe, "other", self.exp)
            with self.assertRaisesRegex(ValueError, "reserved"):
                d.run(self.exe, self.dev, self.hold, self.exp)
            self.exe.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                policy(self.exe, "s", self.exp)

    def test_prior_evidence_cannot_return_as_fresh_groups(self):
        self.freeze()
        def runner(exe, events, w):
            return [dict(id=e["id"], link=e["context"][0]["id"]) for e in events], 10
        with patch.object(d, "invoke", runner):
            first = d.run(self.exe, self.dev, self.hold, self.exp, budget=1)
            second = self.root / "second"
            def next_round(out, prev):
                return d.freeze(self.dev, self.hold, out, "s", previous=prev, exe=self.exe)
            # Neither an overlapping subset nor an ID change may reset the split.
            copy = fixture("new", "other", "z")
            copy["event"].update(text="b", subject="re: b")
            fresh = fixture("c", "next", "t")
            for old in (fixture("d", "test", "v"), fixture("e", "old", "s"),
                        fixture("b", "old", "v"), copy):
                self.hold.write_text(json.dumps([fresh, old], indent=2), encoding="utf8")
                with self.assertRaisesRegex(ValueError, "prior"):
                    next_round(second, self.exp)
            self.hold.write_bytes(d.encode([fresh]))
            self.dev.write_bytes(d.encode([fixture("n", "test", "w")]))
            with self.assertRaisesRegex(ValueError, "prior"):
                next_round(second, self.exp)
            self.dev.write_bytes(d.encode([fixture("f", "new-dev", "y")]))
            lock = next_round(second, self.exp)
            self.assertEqual(list(lock["baseline"]), list(first["selected"]))
            d.run(self.exe, self.dev, self.hold, second, budget=1)
            for old_group in ("dev", "test", "next", "new-dev"):
                self.hold.write_bytes(d.encode([fixture("g", old_group, "u")]))
                with self.assertRaisesRegex(ValueError, "prior|overlapping"):
                    next_round(self.root / "third", second)

    def test_changed_prior_lock_rejected(self):
        self.freeze()
        with patch.object(d, "invoke", lambda exe, events, w:
                          ([dict(id=e["id"], link="") for e in events], 10)):
            d.run(self.exe, self.dev, self.hold, self.exp, budget=1)
        lock = self.exp / "lock.json"
        data = json.loads(lock.read_bytes())
        data["history"] = {}
        lock.write_bytes(d.encode(data))
        with self.assertRaises(ValueError):
            policy(self.exe, "s", self.exp)

    def test_gain_cannot_buy_a_wrong_link(self):
        cases = [fixture(x, x, "r"+x) for x in "xyz"]
        cases[-1]["expected"] = ""
        def runner(exe, events, w):
            return [dict(id=e["id"], link="" if w == d.BASE else "r"+e["id"])
                    for e in events], 42
        with patch.object(d, "invoke", runner):
            report = d.validate(self.exe, cases, d.BASE, (0, 1))
            self.assertEqual(report["fixes"], 2)
            self.assertEqual(report["new_false_links"], 1)
            self.assertFalse(report["promotable"])

    def test_aggregate_recheck_and_reopen(self):
        a = dict(task="a", step="compile", tool="example", criterion="v1", exitCode=2)
        b = dict(a, task="b")
        verified = dict(a, exitCode=0, passed=True, independent=True, evidence="c")
        events = [a, b, b, dict(verified, criterion="v2"), dict(verified, independent=False)]
        self.assertEqual(list(findings(events))[0]["open"], 2)
        events += [verified, dict(verified, task="b")]
        self.assertEqual(list(findings(events))[0]["open"], 0)
        events += [a]
        result, = findings(events)
        self.assertEqual((result["affected"], result["open"]), (2, 1))
        self.assertTrue(result["recurring"])
        feedback = dict(a, exitCode=0, feedback="edit", predicted="A", corrected="B")
        self.assertFalse(list(findings([feedback])))
        self.assertTrue(list(findings([dict(feedback, cause="wrong_link")])))

    def test_learning_signal_changes_without_moving_acceptance(self):
        wrong = {"findings": {"wrong_link": 5, "missed_reply": 1}}
        missed = {"findings": {"wrong_link": 1, "missed_reply": 5}}
        self.assertNotEqual(next(d.propose(wrong)), next(d.propose(missed)))
        self.assertGreater(d.development_reward(wrong, missed), 0)
        self.assertEqual(d.development_reward(missed, missed), 0)
        self.assertEqual(d.priority({"findings": {}}), {})

    def test_policies_are_data(self):
        for w in ([], [1, False], [0, 17], [0, "cmd"], [1] * 7):
            with self.assertRaises(ValueError):
                d.checked(w)


if __name__ == "__main__":
    unittest.main()
