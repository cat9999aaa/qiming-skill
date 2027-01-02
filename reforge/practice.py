"""Pair two trusted native builds on the same real work record, in copies."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

from .distill import digest, encode
from .forum import record

RECORD = ".qiming/work/w-0001.json"
MANIFEST = ".qiming/workspace.json"


def snapshot(workspace):
    """A narrow fixture. Never copy a complete project or follow workspace links."""
    files = {}
    root = Path(workspace).resolve(strict=True)
    for name in (MANIFEST, ".qiming/profile.json", ".qiming/qiming-user/instance.json", RECORD):
        p = root / name
        if p.resolve(strict=True) != p or not p.is_file():
            raise ValueError("use regular local files")
        files[name] = p.read_bytes()
    manifest = json.loads(files[MANIFEST])
    if (manifest["roots"]["project"]["location"] != ".." or
            manifest["instance"]["manifest"] != "qiming-user/instance.json" or
            manifest["profile"] != "profile.json"):
        raise ValueError("use a default local workspace")
    return files


def trial(binary, files, uid):
    instance = json.loads(files[MANIFEST])["instance"]["id"]
    events = json.loads(files[RECORD]).get("events", [])
    if any(e["id"] == uid for e in events):
        raise ValueError("trial ID already exists")
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in files.items():
            path = Path(tmp, name)
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)

        def check(step, args, judge):
            start = time.perf_counter_ns()
            p = subprocess.run([str(binary), *args, "--workspace-manifest", MANIFEST],
                               cwd=tmp, capture_output=True, timeout=30)
            ns = time.perf_counter_ns() - start
            try:
                reply = json.loads(p.stdout)
                actual = json.loads(Path(tmp, RECORD).read_bytes())["events"]
                passed = bool(judge(p.returncode, reply, actual))
            except (KeyError, TypeError, ValueError, OSError, IndexError):
                passed = False
            rows[step] = dict(exit_code=p.returncode, passed=passed, elapsed_ns=ns,
                              evidence=digest(p.stdout + b"\0" + p.stderr))

        check("version", ["version"], lambda rc, r, a:
              rc == 0 and r["result"]["installed"]["instance_id"] == instance and a == events)
        args = ["log", RECORD, "Paired native check", "--event-id", uid]
        def appended(rc, r, a):
            return (rc == 0 and r["status"] == "ok" and a[:-1] == events and
                    a[-1]["id"] == uid and a[-1]["summary"] == args[2])
        check("log", args, appended)
        written = Path(tmp, RECORD).read_bytes()
        check("retry", args, lambda rc, r, a: appended(rc, r, a) and
              r["result"]["already_recorded"] is True and Path(tmp, RECORD).read_bytes() == written)
        check("conflict", ["log", RECORD, "Changed", "--event-id", uid],
              lambda rc, r, a: rc != 0 and r["diagnostics"][0]["code"] == "WRITE_CONFLICT"
              and a[-1]["id"] == uid and Path(tmp, RECORD).read_bytes() == written)
    return rows


def compare(old, new, workspace, out, repeats=3):
    """The external judge owns the task, inputs, acceptance and clock."""
    if repeats < 1 or repeats % 2 == 0:
        raise ValueError("use a positive odd number of trials")
    files = snapshot(workspace)
    case = digest(encode({k: digest(v) for k, v in files.items()}))
    uid = "trial-" + case[:20]
    exe = [Path(p).resolve(strict=True) for p in (old, new)]
    hashes = [digest(p.read_bytes()) for p in exe]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    runs = [[], []]
    for i in range(repeats):
        for j in (i % 2, 1-i % 2):
            runs[j].append(trial(exe[j], files, uid))
    if files != snapshot(workspace) or hashes != [digest(p.read_bytes()) for p in exe]:
        raise ValueError("workspace or binary changed")
    summary = []
    for group in runs:
        passed = [k for k in group[0] if all(r[k]["passed"] for r in group)]
        summary.append(dict(passed=passed, total=len(group[0]),
                            elapsed_ns=statistics.median(sum(v["elapsed_ns"] for v in r.values())
                                                         for r in group)))
    report = dict(cases=case, versions=hashes, trials=runs, scores=summary,
                  cost=None, owner_feedback=None,
                  improved=set(summary[1]["passed"]) > set(summary[0]["passed"]))
    (out / "comparison.json").write_bytes(encode(report))
    return report


def log_result(workspace, report, binary, board=None):
    """Write one idempotent summary via the project's own native work log."""
    a, b = report["scores"]
    if digest(Path(binary).read_bytes()) != report["versions"][1] or len(b["passed"]) != b["total"]:
        raise ValueError("require the exact candidate that passed all work log checks")
    proof = digest(encode(report))
    summary = (f"Native replay {report['cases'][:12]}: {len(a['passed'])}/{a['total']} "
               f"to {len(b['passed'])}/{b['total']} checks. Evidence {proof}")
    subprocess.run([str(Path(binary).resolve()), "log", RECORD, summary,
                    "--event-id", "check-" + proof[:20], "--workspace-manifest", MANIFEST],
                   cwd=workspace, check=True, capture_output=True, timeout=30)
    if board:
        def metrics(row):
            return dict(passed=len(row["passed"]), total=row["total"], elapsed_ns=row["elapsed_ns"])
        record(board, "comparisons", dict(cases_sha256=report["cases"],
                                          baseline=metrics(a), candidate=metrics(b)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("old", "new", "workspace", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--log", action="store_true", help="append verified local work evidence")
    parser.add_argument("--board", type=Path)
    args = parser.parse_args()
    result = compare(args.old, args.new, args.workspace, args.out)
    if args.log:
        log_result(args.workspace, result, args.new, args.board)
    print(json.dumps(result["scores"]))
