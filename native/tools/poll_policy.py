"""Learn a two-byte polling schedule for one local workflow.

Only changes when to ask for a result. A host must still verify the run ID,
revision and final verdict. No network, executors or permissions here.
"""
from hashlib import sha256


def delay(policy, attempts):
    """Seconds before the first probe or between subsequent probes."""
    first, repeat = policy
    if not (1 <= first <= 90 and 10 <= repeat <= 38 and attempts >= 0):
        raise ValueError("invalid schedule")
    return first if not attempts else repeat


def validate(rows):
    if len(rows) < 8:
        raise ValueError("need independent groups")
    for r in rows:
        if type(r["duration"]) is not int or r["duration"] <= 0 or type(r["failed"]) is not bool:
            raise ValueError("missing observed duration or outcome")
        for k in ("receipt", "group"):
            if not isinstance(r[k], str) or len(r[k]) != 64 or any(c not in '0123456789abcdef' for c in r[k]):
                raise ValueError("missing provenance")
    for k in ("receipt", "group"):
        if len({r[k] for r in rows}) != len(rows):
            raise ValueError("non-independent observations")


def replay(rows, policy):
    first, repeat = delay(policy, 0), delay(policy, 1)
    lags, failures, probes = [], [], 0
    for r in rows:
        n = max(0, (r["duration"] - first + repeat - 1) // repeat)
        lag = first + n * repeat - r["duration"]
        lags.append(lag)
        probes += n + 1
        if r["failed"]:
            failures.append(lag)
    return dict(count=len(lags), calls=probes, wait=sum(lags), max_wait=max(lags),
                failed=len(failures), failed_wait=sum(failures))


def wins(old, new):
    return (old["count"] == new["count"] and 0 < new["failed"] == old["failed"] < old["count"]
            and new["wait"] < old["wait"] and new["calls"] <= old["calls"]
            and new["failed_wait"] <= old["failed_wait"] and new["max_wait"] <= 37)


def fit(dev, base):
    """Minimize delay under the old policy's observed request and failure budgets."""
    validate(dev)
    old = replay(dev, base)
    feasible = []
    for first in range(1, 91):
        for repeat in range(10, 39):
            new = replay(dev, (first, repeat))
            if wins(old, new):
                feasible.append((new["wait"], new["calls"], first, repeat))
    return bytes(min(feasible)[-2:]) if feasible else bytes(base)


def paired(rows, base, candidate):
    old, new = replay(rows, base), replay(rows, candidate)
    return dict(old=old, new=new, passed=wins(old, new))


def evaluate(dev, held, base, candidate):
    validate(dev)
    validate(held)
    validate(dev + held)
    a, b = paired(dev, base, candidate), paired(held, base, candidate)
    return dict(dev=a, held=b, previous=list(base), candidate=list(candidate),
                promote=a["passed"] and b["passed"])


def fingerprint(policy):
    return sha256(bytes(policy)).hexdigest()


def observation(run):
    """Project a trusted single-attempt run. Never substitute mutable updatedAt."""
    from ci_trace import stamp, encode

    jobs = run["jobs"]
    if (run["status"] != "completed" or run["attempt"] != 1 or
            run["conclusion"] not in ("success", "failure") or not jobs or
            any(j["conclusion"] not in ("success", "failure") or
                stamp(j["completedAt"]) < stamp(j["startedAt"]) for j in jobs)):
        raise ValueError("unresolved run")
    if any(j["conclusion"] == "failure" for j in jobs) != (run["conclusion"] == "failure"):
        raise ValueError("inconsistent outcomes")
    created = stamp(run["createdAt"])
    if not run["headSha"] or min(stamp(j["startedAt"]) for j in jobs) < created:
        raise ValueError("ambiguous run")
    duration = max(stamp(j["completedAt"]) for j in jobs) - created
    return dict(group=sha256(run["headSha"].encode()).hexdigest(), receipt=sha256(encode(run)).hexdigest(),
                failed=run["conclusion"] == "failure", duration=(duration+999)//1000)
