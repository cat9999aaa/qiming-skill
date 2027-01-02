"""Synthetic, offline contract for the trace evaluator. No client required."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from trace_eval import evaluate


def encode(rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


def report(traces, reviews, **options):
    data = encode(reviews)
    return evaluate(encode(traces), data, sha256(data).hexdigest(), **options)


class Contract(unittest.TestCase):
    def setUp(self):
        base = dict(task="t1", revision="0"*64, run="r1", variant="baseline",
                    actor="worker", domain="text", stage="edit", execution="1"*64,
                    request_ms=100, enqueued_ms=105, start_ms=120, finish_ms=150,
                    hops=["necessary", "redundant"], repeated_requests=1,
                    failed=False, feedback="negative")
        new = dict(base, run="r2", variant="candidate", execution="2"*64, start_ms=110,
                   hops=["necessary"], repeated_requests=0, feedback="positive")
        self.traces = [base, new]
        self.reviews = [dict(task=t["task"], variant=t["variant"], run=t["run"],
                             execution=t["execution"], actor=t["actor"], revision=t["revision"],
                             judge="reviewer", criterion="fixed-v1",
                             evidence=str(i+3)*64, accepted=True, faithful=i == 0,
                             usable_ms=200-i*30, judge_ms=210) for i, t in enumerate(self.traces)]

    def test_pairs(self):
        extra = dict(self.traces[0], task="t2", run="r3", execution="5"*64, failed=True)
        g = report(self.traces + [extra], self.reviews)["groups"][0]
        self.assertEqual((g["tasks"], g["paired"], g["unpaired"]), (2, 1, 1))
        self.assertEqual(g["variants"]["baseline"]["metrics"]["failed"]["total"], 1)
        for k, value in dict(delivery_ms=-30, queue_ms=-10, necessary_hops=0, redundant_hops=-1,
                             repeated_requests=-1, accepted=0, faithful=-1).items():
            self.assertEqual(g["after_minus_before"][k]["mean"], value)
        self.assertEqual(report(self.traces + [extra], self.reviews, task="t2")["groups"][0]["tasks"], 1)

    def test_unknown(self):
        self.traces[1]["hops"] = ["unknown"]
        g = report(self.traces, self.reviews[:1])["groups"][0]
        for k in ("accepted", "faithful", "delivery_ms", "necessary_hops"):
            self.assertIsNone(g["variants"]["candidate"]["metrics"][k]["mean"])
            self.assertEqual(g["after_minus_before"][k]["unknown"], 1)
        self.reviews[1].update(accepted=False, usable_ms=None)
        g = report(self.traces, self.reviews)["groups"][0]
        self.assertEqual(g["after_minus_before"]["accepted"]["mean"], -1)
        self.assertEqual(g["after_minus_before"]["accepted"]["decreased"], 1)
        self.assertEqual(g["after_minus_before"]["delivery_ms"]["n"], 0)
        self.assertEqual(report([dict(t, revision=None) for t in self.traces], [])["groups"][0]["paired"], 0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            evaluate(encode(self.traces), encode(self.reviews), "0"*64)
        for change in (dict(judge="worker"), dict(actor="other"), dict(revision="8"*64),
                       dict(criterion="changed"), dict(execution="6"*64),
                       dict(evidence="3"*64), dict(accepted=False), dict(usable_ms=1)):
            with self.assertRaises(ValueError):
                report(self.traces, [self.reviews[0], dict(self.reviews[1], **change)])
        for change in (dict(domain="other"), dict(revision="7"*64), dict(accepted=True),
                       dict(repeated_requests=-1), dict(run="r1"), dict(variant="baseline")):
            with self.assertRaises(ValueError):
                report([self.traces[0], dict(self.traces[1], **change)], [])


if __name__ == "__main__":
    unittest.main()
