"""Small, provider-neutral heuristic-learning loop; never publishes a policy."""
import hashlib
import json
if __package__:
    from .cli_help import select, parser
else:
    from cli_help import select, parser
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

def better(a, b):
    if a["total"] != b["total"]:
        raise ValueError("comparison requires the same cases")
    return (a["passed"], -a["seconds"] if a["passed"] else 0) > (b["passed"], -b["seconds"] if b["passed"] else 0)

def run(spec, base):
    """Run operator-configured commands on disposable snapshots; judge independently."""
    base = Path(base).resolve()
    goal = (base / spec["goal"]).read_text()
    initial = (base / spec["initial"]).read_text()
    seed = base / spec["seed"]
    rounds, timeout = spec["rounds"], spec["timeout"]
    if type(rounds) is not int or rounds < 1 or timeout <= 0:
        raise ValueError("provide a positive iteration and time budget")
    runners = spec.get("runners") or {"default": spec["runner"]}
    def command(argv, cwd, **kw):
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ValueError("commands must be operator-specified argv arrays")
        return subprocess.run(argv, cwd=cwd, text=True, capture_output=True,
                              timeout=timeout, check=True, **kw).stdout
    def trial(strategy, split):
        out = {}
        for name, argv in runners.items():
            with tempfile.TemporaryDirectory(prefix="rsi-") as d:
                d = Path(d)
                ws = d / "work"
                shutil.copytree(seed, ws)
                policy = d / "strategy.txt"
                policy.write_text(strategy)
                goal_file = d / "goal.txt"
                goal_file.write_text(goal)
                fields = {"workspace": str(ws), "strategy": str(policy),
                          "goal": str(goal_file), "split": split, "model": name}
                def args(xs):
                    # Only whole argument placeholders are replaced, never shell-expanded.
                    return [fields.get(x[1:-1], x) if x.startswith("{") and x.endswith("}") else x for x in xs]
                start = time.monotonic()
                command(args(argv), ws)
                elapsed = time.monotonic() - start
                score = json.loads(command(args(spec["judge"]), base))
                n, total = score["passed"], score["total"]
                if type(n) is not int or type(total) is not int or not 0 <= n <= total or total <= 0:
                    raise ValueError("judge must return integer passed/total")
                out[name] = {"passed": n, "total": total, "seconds": elapsed}
                if "cases" in score:
                    out[name]["cases"] = score["cases"]
        return out
    def wins(new, old):
        if "native_scorer" in spec:
            if __package__:
                from .native.host_adapter import compare
            else:
                from native.host_adapter import compare
            rows = [{"model": k, "baseline": old[k], "candidate": new[k]} for k in old]
            return compare(base / spec["native_scorer"], rows)
        if any(new[k]["total"] != old[k]["total"] for k in old):
            raise ValueError("judge case count changed")
        if any(new[k]["passed"] < old[k]["passed"] for k in old):
            return False
        return any(better(new[k], old[k]) for k in old) and (
            sum(x["passed"] for x in new.values()), -sum(x["seconds"] for x in new.values())
        ) > (sum(x["passed"] for x in old.values()), -sum(x["seconds"] for x in old.values()))
    incumbent, score = initial, trial(initial, "dev")
    history = [{"strategy_sha256": hashlib.sha256(initial.encode()).hexdigest(), "scores": score}]
    for _ in range(rounds):
        proposal = command(spec["proposer"], base, input=json.dumps({
            "goal": goal, "strategy": incumbent, "development_scores": score,
            "history": history}, ensure_ascii=False))
        if not proposal.strip() or proposal == incumbent:
            break
        candidate = trial(proposal, "dev")
        history.append({"strategy_sha256": hashlib.sha256(proposal.encode()).hexdigest(), "scores": candidate})
        if wins(candidate, score):
            incumbent, score = proposal, candidate
    # No holdout feedback goes to proposer. Freeze first; compare both on fresh cases.
    old_holdout, new_holdout = trial(initial, "holdout"), trial(incumbent, "holdout")
    promote = incumbent != initial and wins(new_holdout, old_holdout)
    return {"development_winner": incumbent, "selected": incumbent if promote else initial,
            "promotable": promote, "development": history,
            "holdout_baseline": old_holdout, "holdout_candidate": new_holdout}

if __name__ == "__main__":
    argv, t = select()
    p = parser(t, "rsi")
    p.add_argument("spec", type=Path, help=t("spec"))
    args = p.parse_args(argv)
    print(json.dumps(run(json.loads(args.spec.read_text()), args.spec.resolve().parent),
                     ensure_ascii=False, indent=2))
