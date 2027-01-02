"""Synthetic, offline contract for the trace evaluator. No client required."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from trace_eval import evaluate
from task_trace import fold
from ci_trace import project, workload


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
        self.assertEqual(g["strict_pairs"], 0)
        self.assertIsNone(g["strict_delivery_delta_ms"]["mean"])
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

    def test_handoffs(self):
        events = [
            dict(kind="request", variant="baseline", actor="worker", revision="0"*64,
                 model="model", difficulty="standard", runner="editor", engine="1"*64),
            dict(kind="handoff", node="exec", purpose="necessary"),
            dict(kind="queue"), dict(kind="start", node="exec"),
            dict(kind="retry"), dict(kind="repeat"),
            dict(kind="finish", execution="a"*64, complete_hops=True,
                 complete_retries=True, commits=2, files=5)]
        rows = [dict(e, task="t", run="r", at_ms=100+i, uid=str(i)) for i, e in enumerate(events)]
        one, = fold(encode(rows + [rows[0]]))
        self.assertEqual(one["nodes"], ["exec"])
        stats = evaluate(encode([one]))["groups"][0]["variants"]["baseline"]["metrics"]
        self.assertEqual([stats[k]["total"] for k in ("queue_ms", "retries", "necessary_hops", "commits")], [1, 1, 1, 2])
        for k in ("repeated_requests", "accepted", "delivery_ms", "faithful"):
            self.assertEqual(stats[k]["unknown"], 1)
        with self.assertRaises(ValueError):
            list(fold(encode(rows + [dict(rows[0], actor="changed")])))
        with self.assertRaises(ValueError):
            evaluate(encode([one, dict(one, run="r2", variant="candidate", difficulty="easy")]))
        with self.assertRaises(ValueError):
            list(fold(encode([dict(rows[0], accepted=True)])))

        for change in (dict(complete_hops=1), dict(commits=2.0), dict(failed="false")):
            with self.assertRaises(ValueError):
                list(fold(encode(rows + [dict(rows[-1], **change)])))

    def controlled(self):
        for i, (t, v) in enumerate(zip(self.traces, self.reviews)):
            t.update(model="same", plan="local", runner="shell", executor="exec",
                     difficulty="fixed", engine=str(5+i)*64, policy=str(7+i)*64,
                     version="v"+str(i))
            v.update(faithful=True)

    def test_strict_pairs(self):
        self.controlled()
        g = report(self.traces, self.reviews)["groups"][0]
        self.assertEqual(g["strict_pairs"], 1)
        self.assertEqual(g["strict_delivery_delta_ms"], dict(n=1, unknown=0, mean=-30, total=-30))
        for change in (dict(model="fast"), dict(plan="other"), dict(runner="other"),
                       dict(executor=None), dict(version=None), dict(engine=None),
                       dict(policy=None), dict(failed=None)):
            traces = [self.traces[0], dict(self.traces[1], **change)]
            self.assertEqual(report(traces, self.reviews)["groups"][0]["strict_pairs"], 0)
        for key in ("model", "plan", "runner", "difficulty", "domain", "stage"):
            traces = [dict(t, **{key: "unknown"}) for t in self.traces]
            self.assertEqual(report(traces, self.reviews)["groups"][0]["strict_pairs"], 0)
        for change in (dict(faithful=False), dict(faithful=None), dict(judge="different"),
                       dict(accepted=False, usable_ms=None)):
            reviews = [self.reviews[0], dict(self.reviews[1], **change)]
            self.assertEqual(report(self.traces, reviews)["groups"][0]["strict_pairs"], 0)
        self.assertEqual(report(self.traces, self.reviews[:1])["groups"][0]["strict_pairs"], 0)

    def test_historical_acceptance_without_timing(self):
        self.controlled()
        for key in ("request_ms", "start_ms", "finish_ms", "usable_ms", "judge_ms"):
            traces, reviews = [dict(t) for t in self.traces], [dict(v) for v in self.reviews]
            (traces if key in traces[1] else reviews)[1].pop(key)
            g = report(traces, reviews)["groups"][0]
            self.assertEqual(g["variants"]["candidate"]["metrics"]["accepted"]["total"], 1)
            self.assertEqual(g["after_minus_before"]["delivery_ms"]["n"], 0)
            self.assertEqual(g["strict_pairs"], 0)

    def test_provenance_and_order(self):
        self.controlled()
        for run, verdict in (({}, dict(judge="exec")), ({}, dict(judge="unknown")),
                             ({}, dict(usable_ms=111, judge_ms=112)),
                             ({}, dict(usable_ms=None, judge_ms=112)),
                             (dict(failed=True), {}),
                             (dict(execution="1"*64), dict(execution="1"*64))):
            with self.assertRaises(ValueError):
                report([self.traces[0], dict(self.traces[1], **run)],
                       [self.reviews[0], dict(self.reviews[1], **verdict)])
        with self.assertRaises(ValueError):
            report(self.traces, self.reviews + [self.reviews[1]])

    def test_installation_scope(self):
        def at(n):
            return f"2026-01-01T00:00:{n:02d}Z"

        def job(name, i, step):
            return dict(name=name, databaseId=i, steps=[dict(name=step, conclusion="success")],
                        conclusion="success", startedAt=at(i), completedAt=at(i+1))

        build = job("build", 2, "Build, install and verify native CLI")
        verify = job("verify-bookworm", 4, "Install and execute in Debian 12")
        doc = dict(headSha="a"*40, status="completed", databaseId=99, createdAt=at(1),
                   conclusion="success", jobs=[build, verify])
        _, trace, review = project(doc, "rc", "1"*64, {})
        result = report([trace], [review])
        g = result["groups"][0]
        self.assertEqual((result["criterion"], g["stage"]), ("installation-v1", "install"))
        self.assertEqual(g["variants"]["rc"]["metrics"]["accepted"]["total"], 1)
        self.assertEqual((g["paired"], g["strict_pairs"]), (0, 0))
        verify["completedAt"] = at(3)
        with self.assertRaises(ValueError):
            project(doc, "rc", "1"*64, {})

    def test_binary_diff_lines_unknown(self):
        parent, head = "a"*40, "b"*40
        for rows in ("-\t-\tasset", "2\t1\tfile\n-\t-\tasset"):
            with patch("ci_trace.subprocess.check_output", side_effect=[parent, rows]):
                self.assertEqual(workload(parent, head), dict(files=len(rows.splitlines()), commits=1))
        with patch("ci_trace.subprocess.check_output", side_effect=[parent, "2\t0\tfile"]):
            self.assertEqual(workload(parent, head), dict(files=1, commits=1, insertions=2, deletions=0))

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
