"""Fit compact thread-link policies by running the real native CLI.

Only the judge reads expected links. A policy can change integer weights,
never the corpus, objective, executable, trusted fields or command line.
"""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import time

from .forum import record

# Same raw subject. Include a stronger normalized-title challenger in every run.
BASE = (0, 0, 0, 0, 1)
SEEDS = ((0, 1), (1, 1, 0, 1))
GOAL = "root-v1: exact ID or empty, no new false links, then bytes and time"


def encode(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(weights):
    w = tuple(weights)
    if not (2 <= len(w) <= 6 and all(type(x) is int and -16 <= x <= 16 for x in w)
            and w[0] >= 0):
        raise ValueError("invalid policy")
    return w


def invoke(exe, events, weights, *, scope="", bindings=(), holds=()):
    batch = dict(weights=checked(weights), events=events)
    if bindings or holds:
        batch.update(scope=scope, bindings=bindings, holds=holds)
    request = encode(batch)
    start = time.perf_counter_ns()
    result = subprocess.run([str(exe), "reforge", "refine"], input=request,
                            capture_output=True, check=True, timeout=90)
    elapsed = time.perf_counter_ns() - start
    rows = json.loads(result.stdout)
    if [r["id"] for r in rows] != [e["id"] for e in events]:
        raise ValueError("runner changed case identity or order")
    return rows, elapsed


def corpus(raw):
    rows = json.loads(raw)
    groups, ids, inputs, tasks = set(), set(), set(), set()
    if not rows:
        raise ValueError("empty split")
    for row in rows:
        e = row["event"]
        keys = {"id", "subject", "sender", "recipient", "text", "context"}
        if (set(e) - keys or not row["group"] or e["id"] in ids or
                any(set(c) - (keys - {"text", "context"}) for c in e["context"])):
            raise ValueError("invalid, repeated or non-blind case")
        if row["expected"] not in {""} | {c["id"] for c in e["context"]}:
            raise ValueError("missing reference root")
        key = digest(json.dumps({k: v for k, v in e.items() if k != "id"},
                                sort_keys=True).encode())
        if key in tasks:
            raise ValueError("repeated input within split")
        tasks.add(key)
        groups.add(row["group"])
        ids.add(e["id"])
        inputs.add(digest(encode([e["subject"], e["text"]])))
    roots = {c["id"] for row in rows for c in row["event"]["context"]}
    return rows, (groups, ids | roots, inputs)


def fingerprints(keys):
    # Keep task references local and opaque, including membership in older rounds.
    return {digest(encode([i, value])) for i, column in enumerate(keys) for value in column}


def freeze(dev, holdout, directory, scope, baseline=BASE, *, previous=None, exe=None):
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    files = [Path(p).read_bytes() for p in (dev, holdout)]
    a, b = (corpus(raw)[1] for raw in files)
    if not scope or any(x & y for x, y in zip(a, b)):
        raise ValueError("empty scope or overlapping task, root or input")
    development, held = fingerprints(a), fingerprints(b)
    parent = None
    if previous is not None:
        from .inbox import policy
        baseline = policy(exe, scope, previous)
        previous = Path(previous)
        prior = json.loads((previous / "finalist.json").read_bytes())
        history = prior["lock"].get("history")
        if not history:
            raise ValueError("prior experiment has no group history")
        used, reserved = set(history["dev"]), set(history["holdout"])
        if held & (used | reserved) or development & reserved:
            raise ValueError("overlap with prior development or holdout evidence")
        development.update(used)
        held.update(reserved)
        parent = dict(result=digest((previous / "result.json").read_bytes()),
                      binary=prior["binary"])
    lock = dict(goal=GOAL, scope=scope, baseline=checked(baseline), parent=parent,
                history=dict(dev=sorted(development), holdout=sorted(held)),
                dev=digest(files[0]), holdout=digest(files[1]))
    with (d / "lock.json").open("xb") as f:
        f.write(encode(lock))
    return lock


def measure(exe, cases, w):
    rows, elapsed = invoke(exe, [r["event"] for r in cases], w)
    wrong, false_links = set(), set()
    for i, (row, case) in enumerate(zip(rows, cases)):
        if row["link"] != case["expected"]:
            wrong.add(i)
            if row["link"]:
                false_links.add(i)
    metrics = dict(weights=list(w), policy_sha256=digest(encode(w)), bytes=len(encode(w)),
                   total=len(rows), passed=len(rows)-len(wrong), elapsed_ns=elapsed,
                   false_links=len(false_links), missed=len(wrong-false_links))
    return metrics, wrong, false_links


def rank(metric):
    return -metric["passed"], metric["bytes"], metric["elapsed_ns"]


def mutations(best):
    # Dev residuals determine the direction of the cutoff update. Ablate
    # features and trim trailing zeros, including after failed proposals.
    metric, wrong, false = best
    w = tuple(metric["weights"])
    # Try dropping whole suffixes before perturbing individual parameters.
    # This lets a simple rule displace a wide parent within a small budget.
    for n in range(2, len(w)):
        yield w[:n]
    delta = 1 if len(false)*2 >= len(wrong) else -1
    if 0 <= w[0]+delta <= 16:
        yield (w[0]+delta, *w[1:])
    for j in range(1, 6):
        for x in (0, 1, -1, 2):
            v = list(w) + [0]*(6-len(w))
            v[j] = x
            while len(v) > 2 and not v[-1]:
                v.pop()
            yield tuple(v)


def corrections(cases, wrong, false):
    """Dev-only counterexamples. Isolate repeats and rank by independent groups."""
    issues = {}
    for i in sorted(wrong):
        case = cases[i]
        event = case["event"]
        if i in false:
            reason = "wrong_link"
        elif event["subject"].strip().lower().startswith(("re:", "回复：")):
            reason = "missed_reply"
        else:
            reason = "missed_unmarked"
        issues.setdefault(reason, set()).add(case["group"])
    return {k: len(groups) for k, groups in issues.items()}


def priority(metrics):
    """Adaptive development loss weights from recurring independent groups."""
    errors = metrics["findings"]
    return {k: (1+n)/(len(errors)+sum(errors.values())) for k, n in errors.items()}


def propose(metrics):
    """Repair the most recurrent class first. Never rewrite the judge."""
    repairs = {"missed_reply": (1, 1, 1, 1, -1, 1),
               "wrong_link": (1, 1, 1),
               "missed_unmarked": (1, 1, 1, 1, 0, 2)}
    weights = priority(metrics)
    for k in sorted(weights, key=weights.get, reverse=True):
        yield repairs[k]


def development_reward(before, after):
    weights = priority(before)
    a, b = before["findings"], after["findings"]
    return sum(weights.get(k, 1) * (a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys())


def search(exe, cases, base, proposals, budget, board=None):
    initial = measure(exe, cases, base)
    initial[0]["findings"] = corrections(cases, initial[1], initial[2])
    best = initial
    seen = {tuple(base)}
    history = [initial[0]]
    pending = [checked(p) for p in proposals] + list(SEEDS)
    for _ in range(budget):
        pool = pending + list(propose(best[0])) + list(mutations(best))
        candidate = next((w for w in pool if w not in seen), None)
        if candidate is None:
            break
        seen.add(candidate)
        trial = measure(exe, cases, candidate)
        m, wrong, false = trial
        m["findings"] = corrections(cases, wrong, false)
        m["loss_weights"] = priority(best[0])
        m["dev_reward"] = development_reward(best[0], m)
        m["parent"] = best[0]["policy_sha256"]
        m["new_false_links"] = len(false-initial[2])
        m["regressions"] = len(wrong-initial[1])
        history.append(m)
        # A single noisy wall-clock sample must not steer exploration.
        if not (false-initial[2]) and rank(m)[:2] < rank(best[0])[:2]:
            best = trial
        if board:
            record(board, "candidates", m)
    return tuple(best[0]["weights"]), history


def validate(exe, cases, base, winner, repeats=5):
    # Interleave complete batches. Time includes process launch and I/O.
    trials = [[], []]
    for i in range(repeats):
        for j in (i % 2, 1-i % 2):
            run = measure(exe, cases, (base, winner)[j])
            if trials[j] and trials[j][0][1:] != run[1:]:
                raise ValueError("unstable decisions")
            trials[j].append(run)
    for runs in trials:
        runs[0][0]["elapsed_ns"] = int(median(r[0]["elapsed_ns"] for r in runs))
    old, new = (runs[0] for runs in trials)
    promote = (winner != base and new[0]["passed"] > 0 and not (new[2] - old[2])
               and rank(new[0]) < rank(old[0]))
    return dict(baseline=old[0], candidate=new[0], promotable=promote,
                regressions=len(new[1]-old[1]), fixes=len(old[1]-new[1]),
                new_false_links=len(new[2]-old[2]), repeats=repeats)


def run(exe, dev, holdout, directory, *, proposals=(), budget=20, board=None):
    d = Path(directory)
    lock = json.loads((d / "lock.json").read_bytes())
    exe = Path(exe).resolve(strict=True)
    binary = digest(exe.read_bytes())

    def load(path, key):
        raw = Path(path).read_bytes()
        if lock["goal"] != GOAL or digest(raw) != lock[key]:
            raise ValueError("frozen goal or cases changed")
        return corpus(raw)

    if lock.get("parent") and lock["parent"]["binary"] != binary:
        raise ValueError("prior runner changed after freeze")
    base = checked(lock["baseline"])
    if (d / "finalist.json").exists():
        raise ValueError("holdout already reserved, use fresh unseen groups")
    development, dev_keys = load(dev, "dev")
    winner, history = search(exe, development, base, proposals, budget, board)
    hold, held_keys = load(holdout, "holdout")
    if any(a & b for a, b in zip(dev_keys, held_keys)):
        raise ValueError("overlapping evidence")
    with (d / "finalist.json").open("xb") as f:
        f.write(encode(dict(policy=winner, history=history, lock=lock, binary=binary)))
    result = validate(exe, hold, base, winner)
    # Prespecified reference, never eligible for selection after freezing.
    result["normalized_control"] = measure(exe, hold, SEEDS[0])[0]
    if digest(exe.read_bytes()) != binary:
        raise ValueError("runner changed during validation")
    result.update(scope=lock["scope"], binary=binary, cases_sha256=lock["holdout"],
                  selected=winner if result["promotable"] else base, previous=base)
    with (d / "result.json").open("xb") as f:
        f.write(encode(result))
    if board:
        record(board, "comparisons", result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe", type=Path)
    p.add_argument("dev", type=Path)
    p.add_argument("holdout", type=Path)
    p.add_argument("directory", type=Path)
    p.add_argument("--scope", required=True)
    p.add_argument("--proposals", type=Path, help="JSON array of integer vectors")
    p.add_argument("--board", type=Path)
    p.add_argument("--previous", type=Path, help="prior verified experiment in this scope")
    args = p.parse_args()
    if not (args.directory / "lock.json").exists():
        freeze(args.dev, args.holdout, args.directory, args.scope,
               previous=args.previous, exe=args.exe)
    else:
        lock = json.loads((args.directory / "lock.json").read_bytes())
        if lock["scope"] != args.scope:
            p.error("scope differs from the frozen experiment")
        if args.previous and (lock.get("parent") or {}).get("result") != digest(
                (args.previous / "result.json").read_bytes()):
            p.error("parent differs from the frozen experiment")
    proposals = json.loads(args.proposals.read_bytes()) if args.proposals else ()
    print(json.dumps(run(args.exe, args.dev, args.holdout, args.directory,
                         proposals=proposals, board=args.board), indent=2))


if __name__ == "__main__":
    main()
