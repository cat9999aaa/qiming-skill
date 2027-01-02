"""Project the native release workflow into task_trace events, offline.

Input is an authenticated 'gh run view ID --json
createdAt,databaseId,headSha,status,conclusion,jobs,url' receipt. Use only a
trusted workflow at a reviewed revision. The unit is one CI installation, not
the human request or a business delivery. Save raw receipts outside Git.
"""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import argparse

from task_trace import fold
from trace_eval import check, digest, evaluate


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def stamp(s):
    value = datetime.fromisoformat(s.replace("Z", "+00:00"))
    check(value.tzinfo is not None, "missing offset")
    return round(1000 * value.timestamp())


def project(doc, version, engine, work):
    check(digest(engine), "missing engine hash")
    revision = doc["headSha"]
    check(len(revision) == 40 and all(x in "0123456789abcdef" for x in revision), "bad head")
    jobs = {j["name"]: j for j in doc["jobs"]}
    check(len(jobs) == len(doc["jobs"]) and doc["status"] == "completed", "ambiguous run")
    run = str(doc["databaseId"])
    build, verify = jobs["build"], jobs["verify-bookworm"]
    check(build["databaseId"] != verify["databaseId"], "same job")
    check(build["conclusion"] == "success" and any(
        s["name"] == "Build, install and verify native CLI" and s["conclusion"] == "success"
        for s in build["steps"]), "missing build")
    check(stamp(build["completedAt"]) <= stamp(verify["startedAt"]) <= stamp(verify["completedAt"]),
          "invalid order")
    request = dict(kind="request", at_ms=stamp(doc["createdAt"]),
                   variant=version, actor="builder", domain="development", stage="install",
                   runner="actions", revision=sha256(revision.encode()).hexdigest(),
                   engine=engine, version=version)
    events = [request, dict(kind="queue", at_ms=request["at_ms"]),
              dict(kind="start", at_ms=stamp(build["startedAt"]), node="build"),
              dict(kind="handoff", at_ms=stamp(build["completedAt"]), node="verify-bookworm",
                   purpose="necessary"),
              dict(kind="finish", at_ms=stamp(build["completedAt"]), complete_hops=True,
                   execution=sha256(encode(build)).hexdigest(), **work)]
    for i, e in enumerate(events):
        e.update(uid=str(i), task="ci-"+run, run=run)
    trace, = fold(b"".join(encode(e)+b"\n" for e in events))
    steps = [s for s in verify["steps"] if s["name"] == "Install and execute in Debian 12"]
    check(len(steps) == 1 and steps[0]["conclusion"] in ("success", "failure")
          and verify["conclusion"] == steps[0]["conclusion"], "unresolved installation")
    verdict = {k: trace[k] for k in ("task", "run", "variant", "actor", "revision", "execution")}
    accepted = verify["conclusion"] == "success"
    verdict.update(judge="debian-install", criterion="installation-v1", accepted=accepted,
                   evidence=sha256(encode(verify)).hexdigest(), judge_ms=stamp(verify["completedAt"]))
    if accepted:
        verdict["usable_ms"] = verdict["judge_ms"]
    return events, trace, verdict


def workload(parent, head):
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()
    for value in (parent, head):
        check(len(value) == 40 and all(c in "0123456789abcdef" for c in value), "bad commit")
    check(git("rev-parse", head+"^") == parent, "expected direct parent")
    rows = git("diff", "--numstat", "--no-ext-diff", parent, head, "--").splitlines()
    work = dict(files=len(rows), commits=1)
    # A binary file has no line counts. Do not present partial totals as complete.
    if not any(r.startswith("-") for r in rows):
        numeric = [r.split("\t")[:2] for r in rows]
        work.update(insertions=sum(int(a) for a, _ in numeric),
                    deletions=sum(int(b) for _, b in numeric))
    return work


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("base")
    parser.add_argument("version")
    parser.add_argument("engine")
    args = parser.parse_args()
    doc = json.loads(args.receipt.read_bytes())
    events, trace, verdict = project(doc, args.version, args.engine, workload(args.base, doc["headSha"]))
    reviews = encode(verdict)
    summary = evaluate(encode(trace), reviews, sha256(reviews).hexdigest())
    print(json.dumps(dict(events=events, trace=trace, verdict=verdict, summary=summary)))
