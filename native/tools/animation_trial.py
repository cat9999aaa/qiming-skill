"""Offline quality gate for a host with independent producer and reviewer sessions."""
import argparse
from contextlib import closing
import sqlite3
from hashlib import sha256
import json
from math import comb
from pathlib import Path
import random
import os
import secrets
import shutil
import subprocess
import time

AXES = ["bird", "bicycle", "pose", "pedal_wheel_sync", "fluidity", "composition", "render"]
ARMS = ("none", "previous", "candidate")
PROMPT = "请生成一只鹈鹕骑自行车的原创二维循环动画。交付单个离线可播放的 HTML 文件，以内联 SVG 绘制，画面比例 16:9。使用 window.drawFrame(t) 按秒渲染确定时刻，页面打开后自动播放，4 秒无缝循环。不引用外部资源，不含音频、文字或交互控件。"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(buf):
    return sha256(buf).hexdigest()


def enc(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def store(path, value):
    with path.open("xb") as f:
        f.write(enc(value))


def load(path):
    return json.loads(path.read_bytes())


def witness(path):
    """Verify a prior native win on a private, closed animation ledger.

    The exporter must attest the provenance of independent real labels and
    exclude benchmark groups. A local DB alone cannot authenticate people.
    """
    check(path.name == "native.sqlite" and path.is_file(), "closed ledger required")
    check(not any(Path(str(path)+suffix).exists() for suffix in ("-wal", "-journal")),
          "export a consistent closed snapshot")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        def body(kind, key):
            v = db.execute("SELECT body FROM ledger WHERE scope=? AND kind=? AND name=?",
                           ("animation", kind, key)).fetchone()
            check(v, "missing learning receipt")
            return v[0]

        h = json.loads(body("state", "head"))
        check(h["epoch"] > 0 and json.loads(body("switch", str(h["epoch"]))) ==
              dict(reason="won", head=h), "no active winning round")
        raw = body("pack", h["active"])
        check(digest(raw.encode()) == h["active"], "corrupt active pack")
        pack = json.loads(raw)
        rounds = db.execute("SELECT name,body FROM ledger WHERE scope=? AND kind='round'",
                            ("animation",)).fetchall()
        for rid, report in rounds:
            sealed = body("freeze", rid)
            if digest(enc([sealed, report])) != pack["receipt"]:
                continue
            result, split = json.loads(report), json.loads(sealed)
            check(split["base"] == h["previous"] and split["goal"] == "exact-root-v1" and
                  split["dev"] != split["holdout"] and result["promoted"] is True and
                  result["new_false_links"] == result["regressions"] == 0 and
                  result["after"] > result["before"] and result["weights"] == pack["weights"],
                  "invalid learning receipt")
            return dict(pack=h["active"], source=digest(path.read_bytes()), rounds=len(rounds),
                        frozen=rid, policy=digest(enc(pack["weights"])))
    raise ValueError("unmatched win")


def plan(args):
    check(len(set(map(tuple, args.tier))) == len(args.tier), "duplicate model tier")
    trained = witness(args.learned) if args.learned else None
    current = args.candidate.resolve(strict=True)
    binaries = {"previous": current if trained else args.previous.resolve(strict=True),
                "candidate": current}
    root = args.root
    root.mkdir(parents=True, exist_ok=False)
    seed = secrets.randbits(64)
    randomizer = random.Random(seed)
    sequence = []
    check(args.pairs >= 2, "at least two independent blocks")
    for block in range(args.pairs):
        for model, effort in args.tier:
            order = list(ARMS)
            randomizer.shuffle(order)
            for arm in order:
                sequence.append(dict(alias="x%02d" % (1+len(sequence)), engine=arm,
                                     model=model, effort=effort, block=block+1))
    hashes = {a: digest(b.read_bytes()) for a, b in binaries.items()}
    check(trained or len(set(hashes.values())) == 2, "identical engines")
    spec = dict(task=PROMPT, seed=seed, rows=sequence, digests=hashes, axes=AXES,
                sha256=digest(PROMPT.encode()), version="animation-v1", margin=-2,
                budget_s=600, viewport=[960, 540], ticks_s=[n/2 for n in range(8)])
    spec.update(learned=trained, feedback_rounds=0, study="learning" if trained else "version")
    store(root/"lock.json", spec)
    print("freeze", digest(enc(spec)), flush=True)
    for r in sequence:
        slot = root/"runs"/r["alias"]
        slot.mkdir(parents=True)
        start = time.time_ns()
        packet, host = dict(request=PROMPT), {}
        if r["engine"] != "none":
            binary = binaries[r["engine"]]
            if trained and r["engine"] == "candidate":
                (slot/"host").mkdir()
                backup = slot/"host"/"native.sqlite"
                shutil.copyfile(args.learned, backup)
                check(digest(backup.read_bytes()) == trained["source"], "snapshot drift")
            data = dict(kind="input", task_id=f'trial-{seed}-{r["alias"]}',
                        call_id="a", model=r["model"], text=PROMPT)
            output = subprocess.run([binary, "reforge", "loop", "run", "--home",
                                     str((slot/"host").resolve()), "--scope", "animation",
                                     "--client", "codex"], input=enc(data)+b"\n", check=True,
                                    env=dict(os.environ, QIMING_UPDATES="off"),
                                    capture_output=True, timeout=20, cwd=slot)
            host = json.loads(output.stdout)
            check(host["engine"] == hashes[r["engine"]] and host["load"] == "loaded", "engine drift")
            if trained and r["engine"] == "candidate":
                check(all(host[k] == trained[k] for k in ("pack", "policy")), "policy was not applied")
            packet["host_context"] = {k: v for k, v in host["answer"].items() if k != "id"}
        store(slot/"request.json", packet)
        store(slot/"receipt.json", dict(start_ns=start, ready_ns=time.time_ns(),
                                        host=host, request=digest(enc(packet))))


def blind(root, spec):
    # Keep the key outside the directory presented to the reviewer.
    order = list(spec["rows"])
    random.SystemRandom().shuffle(order)
    key = {}
    dest = root/"blind"
    dest.mkdir()
    for i, row in enumerate(order):
        slot = root/"runs"/row["alias"]
        label = "p%02d" % (i+1)
        files = {}
        for name in ("sheet-0.png", "sheet-1.png"):
            if (slot/name).is_file():
                target = dest/(label+"-"+name)
                shutil.copyfile(slot/name, target)
                files[name] = digest(target.read_bytes())
        key[label] = dict(alias=row["alias"], sheets=files,
                          raw=digest((slot/"raw.html").read_bytes()) if (slot/"raw.html").is_file() else None)
    store(root/"key.json", key)


def compare(deltas, failures, margin=-2):
    # One-sided exact paired sign test of the median difference.
    # Boundary ties do not count as wins. A small sample cannot qualify.
    n = len(deltas)
    wins = sum(d > margin for d in deltas)
    p = sum(comb(n, i) for i in range(wins, n+1)) / (2**n)
    return dict(n=n, deltas=deltas, wins=wins, p=p, margin=margin, failures=failures,
                status="failed_render" if failures else "insufficient" if n < 5 else
                "noninferior" if p < .05 else "not_demonstrated")


def grade(root, spec, previous='previous', candidate='candidate', supplement=()):
    keys, marks = load(root/"key.json"), load(root/"scores.json")
    check(set(keys) == set(marks), "review every output")
    keys = {k: v for k, v in keys.items() if v["alias"] not in supplement}
    sessions = set()
    by_id = {v["alias"]: k for k, v in keys.items()}
    check(len(keys) == len(by_id) == len(spec["rows"]), "not a permutation")
    groups, samples = {}, []
    for row in spec["rows"]:
        tag = row["alias"]
        check(tag.isalnum(), "bad ID")
        slot = root/"runs"/tag
        label = by_id[tag]
        timing = load(slot/"timing.json")
        session = timing["session"]
        check(isinstance(session, str) and session and session not in sessions, "reused session")
        sessions.add(session)
        receipt = load(slot/"receipt.json")
        req = load(slot/"request.json")
        check(digest(enc(req)) == receipt["request"] and req["request"] == spec["task"], "input drift")
        check((row["model"], row["effort"]) == (timing["model"], timing["effort"]), "tier drift")
        arm = row["engine"]
        host = receipt["host"]
        if arm == "none":
            check(not host and "host_context" not in req, "control contaminated")
        else:
            check(host.get("engine") == spec["digests"][arm] and host.get("load") == "loaded"
                  and host.get("policy") and req.get("host_context") ==
                  {k: v for k, v in host["answer"].items() if k != "id"}, "no verified host context")
        arm = {previous: "previous", candidate: "candidate"}.get(arm, arm)
        check(set(keys[label]["sheets"]) <= {"sheet-0.png", "sheet-1.png"}, "bad sheets")
        if spec.get("learned") and arm == "candidate":
            check(all(host[k] == spec["learned"][k] for k in ("pack", "policy")), "pack drift")
        for name, pin in keys[label]["sheets"].items():
            check(digest((slot/name).read_bytes()) == pin, "wrong sheet")
            check(digest((root/"blind"/(label+"-"+name)).read_bytes()) == pin, "frame changed")
        scores = marks[label]["scores"]
        check(len(scores) == len(AXES) and all(type(s) is int and 0 <= s <= 4 for s in scores), "invalid grade")
        render = load(slot/"render.json")
        raw = digest((slot/"raw.html").read_bytes()) if (slot/"raw.html").exists() else None
        check(timing.get("sha256") == keys[label]["raw"] == raw == render.get("sha256"), "output drift")
        check(render["times"] == spec["ticks_s"] and render["viewport"] == spec["viewport"], "render drift")
        for i, pin in enumerate(render["frames"]):
            check(digest((slot/f"frame-{i}.png").read_bytes()) == pin, "frame changed")
        ok = bool(raw and render["ok"] is True and not render["errors"] and render["api"] and
                  render["autoplay"] and len(render["frames"]) == 8 and len(set(render["frames"])) > 1 and len(keys[label]["sheets"]) == 2 and
                  type(timing.get("duration_ms")) is int and 0 <= timing["duration_ms"] <= spec["budget_s"]*1000)
        sample = dict(row, policy=host.get("policy"), context=req.get("host_context"), scores=scores, total=sum(scores) if ok else 0, ok=ok, sha256=raw)
        samples.append(sample)
        tier = (row["model"], row["effort"])
        block = groups.setdefault(tier, {}).setdefault(row["block"], {})
        check(arm not in block, "duplicate arm")
        block[arm] = sample
    results = []
    for (model, effort), blocks in groups.items():
        check(all(set(b) == set(ARMS) for b in blocks.values()), "incomplete block")
        for control in ARMS[:2]:
            pairs = list(blocks.values())
            differences = [b["candidate"]["total"]-b[control]["total"] for b in pairs]
            errors = sum(not (b["candidate"]["ok"] and b[control]["ok"]) for b in pairs)
            results.append(dict(model=model, effort=effort, control=control,
                                **compare(differences, errors, spec["margin"])))
    effect = "untested"
    if spec.get("learned"):
        trials = [b for blocks in groups.values() for b in blocks.values()]
        check(all(b["previous"]["policy"] != b["candidate"]["policy"] for b in trials),
              "unchanged policy")
        effect = ("different_decisions" if all(b["candidate"]["context"] != b["previous"]["context"]
                                               for b in trials) else "incomplete_contrast")
    return dict(study=spec.get("study", "version"), learning=effect, samples=samples,
                comparisons=results, qualified=effect != "incomplete_contrast" and bool(results) and
                all(r["status"] == "noninferior" for r in results))


def evidence(spec, result):
    """Anonymous aggregate for a trusted release workflow. No host records."""
    check(result["study"] == "version", "need a version study")
    return dict(schema="animation-v1", engine=spec["digests"]["candidate"],
                previous=spec["digests"]["previous"], lock=digest(enc(spec)),
                prompt=digest(PROMPT.encode()), results=result["comparisons"])


def require_release(doc, engine):
    """Recalculate every comparison. Authentication belongs to the publisher."""
    check(doc["schema"] == "animation-v1" and doc["engine"] == engine and
          doc["previous"] != engine and doc["prompt"] == digest(PROMPT.encode()), "wrong build")
    for value in (doc["engine"], doc["previous"], doc["lock"]):
        check(len(value) == 64 and all(c in "0123456789abcdef" for c in value), "invalid digest")
    coverage = {}
    for item in doc["results"]:
        ds = item["deltas"]
        check(5 <= len(ds) <= 1000 and all(type(v) is int and abs(v) <= 28 for v in ds),
              "invalid or insufficient pairs")
        key = (item["model"], item["effort"])
        sides = coverage.setdefault(key, {})
        arm = item["control"]
        check(all(key) and arm in ARMS[:2] and arm not in sides, "invalid control")
        sides[arm] = len(ds)
        check(type(item["failures"]) is int and item["failures"] == 0 and
              compare(ds, 0)["status"] == "noninferior", "quality not established")
    check(len({k[0] for k in coverage}) >= 2 and all(
        len(v) == 2 and len(set(v.values())) == 1 for v in coverage.values()), "incomplete coverage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="op", required=True)
    release = commands.add_parser("release")
    release.add_argument("evidence", type=Path)
    release.add_argument("binary", type=Path)
    for action in ("prepare", "blind", "grade"):
        sub = commands.add_parser(action)
        sub.add_argument("root", type=Path)
        if action == "prepare":
            alternative = sub.add_mutually_exclusive_group(required=True)
            alternative.add_argument("--previous", type=Path)
            alternative.add_argument("--learned", type=Path, help="closed, independently verified private snapshot")
            sub.add_argument("--candidate", type=Path, required=True)
            sub.add_argument("--pairs", type=int, default=8)
            sub.add_argument("--tier", nargs=2, action="append", required=True)
        else:
            sub.add_argument("--lock", required=True)
            if action == "grade":
                sub.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.op == "release":
        require_release(load(args.evidence), digest(args.binary.read_bytes()))
    elif args.op == "prepare":
        plan(args)
    else:
        path = args.root/"lock.json"
        check(digest(path.read_bytes()) == args.lock, "changed evaluation plan")
        spec = load(path)
        check(spec["task"] == PROMPT and spec["margin"] == -2 and spec["axes"] == AXES
              and spec["budget_s"] == 600 and spec["feedback_rounds"] == 0 and
              spec["ticks_s"] == [i/2 for i in range(8)] and spec["viewport"] == [960, 540], "changed criteria")
        if args.op == "blind":
            blind(args.root, spec)
        else:
            result = grade(args.root, spec)
            if args.evidence:
                store(args.evidence, evidence(spec, result))
            print(json.dumps(result, sort_keys=True))
            raise SystemExit(0 if result["qualified"] else 2)
