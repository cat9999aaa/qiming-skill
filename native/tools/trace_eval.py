"""Offline check of local UTF-8 JSONL. Run trace_eval.py traces.jsonl
[--judgments reviews.jsonl --sha256 PRECOMMITTED_DIGEST] [--task ID].

One run per (task, variant), with globally unique run ID. Use opaque local IDs.
Match the same task, request revision (SHA256), domain and stage across variants.
Omit unavailable fields. request_ms is the original utterance. All timestamps
are UTC epoch ms. finish_ms is execution end. Only independently confirmed
usable_ms counts as delivery. Hops are classified from recorded handoffs.
Keep raw evidence, ID mapping and both files private. The digest freezes the
review file. Its provenance and actor identities require a trusted exporter.
Paired counts describe matching requests, not proven speedups. Only
strict_delivery_delta_ms compares fully timed, independently accepted and
faithful runs on known matching conditions. Report coverage and failures too.
See tests/trace_contract.py for complete synthetic rows.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

TIMES = ("request_ms", "enqueued_ms", "start_ms", "finish_ms")
WORK = ("retries", "files", "commits", "insertions", "deletions")
TRACE = {"runner", "model", "plan", "engine", "policy", "version", "difficulty", "executor", "nodes", *WORK,"task", "variant", "run", "actor", "execution", "revision", "domain", "stage",
         "hops", "repeated_requests", "failed", "feedback", *TIMES}
REVIEW = {"task", "variant", "run", "actor", "revision", "execution", "judge", "criterion", "evidence",
          "accepted", "faithful", "usable_ms", "judge_ms"}


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def rows(data, fields):
    def unique(items):
        obj = dict(items)
        check(len(obj) == len(items), "duplicate field")
        return obj

    for index, line in enumerate(data.splitlines(), 1):
        if line.strip():
            row = json.loads(line.decode("utf-8"), object_pairs_hook=unique)
            check(isinstance(row, dict) and row.keys() <= fields, f"invalid row {index}")
            yield row


def token(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,80}", value)


def identified(value):
    return token(value) and value.lower() != "unknown"


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)


def delay(start, end):
    if start is not None and end is not None:
        check(end >= start, "negative interval")
        return end - start


def measure(t, verdict):
    for k in (*TIMES, *WORK, "repeated_requests", "usable_ms", "judge_ms"):
        value = (verdict if k in REVIEW else t).get(k)
        check(value is None or (type(value) is int and value >= 0), "invalid count/time")
    for value in (t.get("failed"), verdict.get("accepted"), verdict.get("faithful")):
        check(value is None or type(value) is bool, "expected boolean or null")
    usable = verdict.get("usable_ms")
    judged = verdict.get("judge_ms")
    times = [t.get(k) for k in TIMES] + [usable, judged]
    observed = [n for n in times if n is not None]
    check(observed == sorted(observed), "inconsistent timestamps")
    check(usable is None or verdict.get("accepted") is True, "unverified delivery")
    check(not (t.get("failed") is True and verdict.get("accepted") is True),
          "failed execution cannot be an accepted delivery")
    # Frozen historical reviews can establish acceptance without wall-clock data.
    elapsed = None
    if all(t.get(k) is not None for k in ("request_ms", "start_ms", "finish_ms")) and judged is not None:
        elapsed = delay(t["request_ms"], usable)
    hops = t.get("hops")
    if hops is not None:
        check(isinstance(hops, list) and all(
            h in ("necessary", "redundant", "unknown") for h in hops), "invalid hops")
        if "unknown" in hops:
            hops = None
    check(t.get("feedback") in (None, "positive", "negative", "neutral"), "invalid feedback")
    for k in ("runner", "model", "plan", "version", "difficulty", "executor"):
        check(t.get(k) is None or token(t[k]), "invalid tag")
    for k in ("engine", "policy"):
        check(t.get(k) is None or digest(t[k]), "invalid build or policy")
    nodes = t.get("nodes")
    if nodes is not None:
        check(isinstance(nodes, list) and isinstance(t.get("hops"), list)
              and len(nodes) == len(t["hops"]) and all(map(token, nodes)), "node mismatch")
    return dict(**{k: t.get(k) for k in WORK}, delivery_ms=elapsed,
                queue_ms=delay(t.get("enqueued_ms"), t.get("start_ms")),
                execution_ms=delay(t.get("start_ms"), t.get("finish_ms")),
                necessary_hops=None if hops is None else hops.count("necessary"),
                redundant_hops=None if hops is None else hops.count("redundant"),
                repeated_requests=t.get("repeated_requests"), failed=t.get("failed"),
                accepted=verdict.get("accepted"), faithful=verdict.get("faithful"),
                feedback_present=t.get("feedback") is not None)


def comparison_key(t, verdict, metrics):
    """Return the controlled conditions only for quality-qualified observations."""
    if (metrics["delivery_ms"] is None or metrics["failed"] is not False
            or metrics["accepted"] is not True or metrics["faithful"] is not True):
        return None
    tags = ("domain", "stage", "difficulty", "runner", "model", "plan")
    if not all(identified(t.get(k)) for k in (*tags, "executor", "version")):
        return None
    if not all(digest(t.get(k)) for k in ("engine", "policy", "revision")):
        return None
    return (*[t[k] for k in tags], verdict["judge"])


def stats(values):
    known = [v for v in values if v is not None]
    return dict(n=len(known), unknown=len(values) - len(known),
                total=sum(known) if known else None,
                mean=sum(known) / len(known) if known else None)


def evaluate(data, judgments=None, pin=None, before="baseline", after="candidate", task=None):
    check(before != after and token(before) and token(after), "invalid variants")
    check(task is None or token(task), "invalid task")
    check((judgments is None and pin is None) or
          (judgments is not None and sha256(judgments).hexdigest() == pin), "review digest mismatch")
    reviews, proofs, rules = {}, set(), set()
    for v in rows(judgments or b"", REVIEW):
        check(identified(v.get("judge")) and identified(v.get("criterion")) and token(v.get("run")),
              "missing judge or rule")
        check(digest(v.get("execution")) and digest(v.get("evidence")), "missing proof")
        check(v["run"] not in reviews and v["evidence"] not in proofs, "reused review")
        reviews[v["run"]] = v
        proofs.add(v["evidence"])
        rules.add(v["criterion"])
    check(len(rules) <= 1, "criterion changed")
    groups, identities, runs = defaultdict(dict), {}, set()
    executions, conditions = set(), {}
    for t in rows(data, TRACE):
        check(all(token(t.get(k)) for k in ("task", "variant", "run")), "invalid IDs")
        name, variant, run = t["task"], t["variant"], t["run"]
        section = tuple("unknown" if t.get(k) is None else t[k] for k in ("domain", "stage"))
        check(all(map(token, section)), "invalid domain/stage")
        revision = t.get("revision")
        check(revision is None or digest(revision), "invalid revision")
        identity = section, revision, t.get('difficulty')
        check(identities.setdefault(name, identity) == identity, "task definition changed")
        check(run not in runs and variant not in groups[section].get(name, {}), "ambiguous run")
        runs.add(run)
        execution = t.get("execution")
        if execution is not None:
            check(digest(execution), "invalid execution proof")
            check((name, execution) not in executions, "reused execution for same task")
            executions.add((name, execution))
        v = reviews.pop(run, {})
        if v:
            check(identified(t.get("actor")) and v["judge"] not in (t["actor"], t.get("executor")),
                  "non-independent judge")
            check(all(v.get(k) == t.get(k) for k in ("task", "variant", "actor", "revision", "execution")),
                  "review does not match run")
        metrics = measure(t, v)
        groups[section].setdefault(name, {})[variant] = metrics
        conditions[name, variant] = comparison_key(t, v, metrics)
    check(not reviews, "review without run")
    check(task is None or task in identities, "task not found")
    output = []
    for (domain, stage), group in sorted(groups.items()):
        if task is not None:
            if task not in group:
                continue
            group = {task: group[task]}
        arms = defaultdict(list)
        pairs, strict_deltas = [], []
        for name, runs_for_task in group.items():
            for variant, metrics in runs_for_task.items():
                arms[variant].append(metrics)
            if before in runs_for_task and after in runs_for_task and identities[name][1]:
                a, b = runs_for_task[before], runs_for_task[after]
                pairs.append((a, b))
                key = conditions[name, before]
                if key is not None and key == conditions[name, after]:
                    strict_deltas.append(b["delivery_ms"] - a["delivery_ms"])
        summaries = {key: dict(runs=len(items), metrics={
            k: stats([m[k] for m in items]) for k in items[0]}) for key, items in arms.items()}
        deltas = {}
        if pairs:
            for k in pairs[0][0]:
                diff = [None if a[k] is None or b[k] is None else b[k] - a[k] for a, b in pairs]
                deltas[k] = dict(stats(diff), increased=sum(d > 0 for d in diff if d is not None),
                                 decreased=sum(d < 0 for d in diff if d is not None))
        output.append(dict(domain=domain, stage=stage, tasks=len(group), variants=summaries,
                           paired=len(pairs), unpaired=len(group) - len(pairs),
                           strict_pairs=len(strict_deltas), strict_delivery_delta_ms=stats(strict_deltas),
                           after_minus_before=deltas))
    return dict(task=task, before=before, after=after, criterion=next(iter(rules), None),
                review_sha256=pin, groups=output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path)
    parser.add_argument("--judgments", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--before", default="baseline")
    parser.add_argument("--after", default="candidate")
    parser.add_argument("--task")
    args = parser.parse_args()
    try:
        print(json.dumps(evaluate(args.traces.read_bytes(),
                                  args.judgments.read_bytes() if args.judgments else None,
                                  args.sha256, args.before, args.after, args.task), sort_keys=True))
    except (ValueError, OSError) as error:
        parser.error(str(error))
