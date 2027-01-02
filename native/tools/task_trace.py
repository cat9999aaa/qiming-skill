"""Fold a host's append-only task events into private trace_eval input.

Usage: python task_trace.py host.jsonl > traces.jsonl
One event per line. IDs are local aliases. A request_revision identifies the
original request, never the implementation commit. Set complete_hops and
complete_retries only if the adapter covered every handoff and repeat.
Never pass prompts, secrets, diffs or verdicts through this adapter.
"""
import argparse
import json
from pathlib import Path

from trace_eval import check, digest, rows, token

BASE = {"task", "run", "uid", "at_ms", "kind"}
FIELDS = {
    "request": {"variant", "revision", "actor", "domain", "stage", "difficulty",
                "model", "plan", "engine", "policy", "runner", "version"},
    "handoff": {"node", "purpose"},
    "queue": set(), "start": {"node"}, "retry": set(), "repeat": set(),
    "finish": {"execution", "failed", "complete_hops", "complete_retries",
               "complete_repeats", "commits", "files", "insertions", "deletions"},
}
COUNTS = ("commits", "files", "insertions", "deletions")


def fold(data):
    unique = {}
    grouped = {}
    for e in rows(data, BASE.union(*FIELDS.values())):
        check(all(token(e.get(k)) for k in ("task", "run", "uid", "kind")), "invalid event id")
        name = e["kind"]
        check(name in FIELDS and BASE <= e.keys() <= BASE | FIELDS[name], "invalid projection")
        check(type(e["at_ms"]) is int and e["at_ms"] > 0, "invalid timestamp")
        if name == "finish":
            for flag in ("failed", "complete_hops", "complete_retries", "complete_repeats"):
                check(e.get(flag) is None or type(e[flag]) is bool, "invalid finish flag")
        k = e["run"], e["uid"]
        if k in unique:
            # Python equality alone conflates true with 1, or 1.0 with 1.
            check(json.dumps(unique[k], sort_keys=True) == json.dumps(e, sort_keys=True),
                  "conflicting replay")
            continue
        unique[k] = e
        grouped.setdefault(e["run"], []).append(e)
    for run, events in grouped.items():
        first = events[0]
        check(first["kind"] == "request" and token(first.get("actor")) and
              token(first.get("variant")) and digest(first.get("revision")), "invalid request")
        out = {k: first[k] for k in FIELDS["request"] if first.get(k) is not None}
        for k, value in out.items():
            check(digest(value) if k in ("engine", "policy", "revision") else token(value), "bad identity")
        out.update(run=run, task=first["task"], request_ms=first["at_ms"])
        hops, nodes = [], []
        retries = repeats = 0
        prev = first["at_ms"]
        for e in events[1:]:
            t = e["at_ms"]
            check(e["task"] == out["task"] and t >= prev and "finish_ms" not in out,
                  "mismatched task or chronology")
            prev = t
            if e["kind"] == "handoff":
                check(token(e.get("node")) and e.get("purpose") in
                      ("necessary", "redundant", "unknown"), "bad handoff")
                hops.append(e["purpose"])
                nodes.append(e["node"])
            elif e["kind"] == "queue":
                check("enqueued_ms" not in out and "start_ms" not in out, "duplicate queue")
                out["enqueued_ms"] = t
            elif e["kind"] == "start":
                check("start_ms" not in out and token(e.get("node")), "bad execution node")
                out.update(start_ms=t, executor=e["node"])
            elif e["kind"] == "repeat":
                repeats += 1
            elif e["kind"] == "retry":
                retries += 1
            elif e["kind"] == "finish":
                check("start_ms" in out and digest(e.get("execution")), "missing execution proof")
                out.update(execution=e["execution"], finish_ms=t, failed=e.get("failed"))
                for k in COUNTS:
                    if k in e:
                        check(type(e[k]) is int and e[k] >= 0, "bad work count")
                        out[k] = e[k]
                if e.get("complete_hops") is True:
                    out.update(hops=hops, nodes=nodes)
                if e.get("complete_retries") is True:
                    out["retries"] = retries
                if e.get("complete_repeats") is True:
                    out["repeated_requests"] = repeats
            else:
                raise ValueError("unexpected request")
        yield out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("events", type=Path)
    args = ap.parse_args()
    try:
        for row in list(fold(args.events.read_bytes())):
            print(json.dumps(row, sort_keys=True))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
