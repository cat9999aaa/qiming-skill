"""Compare native raw-registry results to the existing Python audit, without
normalizing values or computing lifecycle in Python before Blood receives them."""
import json
import math
import pathlib
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/qiming/scripts"))
from qiming_core.constraint_audit import audit_constraints

FIELDS = ("expired_temporary", "review_hard", "missing_evidence", "conflicting_keys", "redundant_keys")
TODAY = "2027-01-01"


def row(i, value=None, **kw):
    return dict(dict(id=str(i), kind="preference", scope="s", key="k", value=value), **kw)


def raw_value(v):
    return '[{"id":"0","kind":"preference","scope":"s","key":"k","value":' + v + '},'


def pair(a, b):
    return raw_value(a) + '{"id":"1","kind":"hard","scope":"s","key":"k","value":' + b + '}]'


def payloads():
    cases = [
        [], [row(0)], [row(0, 1), row(1, 1)], [row(0, 1), row(1, 1.0)],
        [row(0, True), row(1, 1)], [row(0, {"a": 1, "b": [False, None]}), row(1, {"b": [False, None], "a": 1})],
        [row(0, [1, 2]), row(1, [2, 1])],
        [row(0, 1, scope="a:b", key="c"), row(1, 1, scope="a", key="b:c"), row(2, 2, scope="a:b", key="c")],
        [row(0, 1, status="inactive"), row(1, 2, kind="temporary", expires_at="2026-12-31"),
         row(2, 3, kind="hard", expires_at="2026-12-31"), row(3, 3, evidence_ref=[]), row(4, 4, evidence_ref="ref")],
        [row(0), row(0, status="inactive")],
        [row(0, expires_at="invalid")],
        [row(0, kind="bad")],
        [row(0, scope="\u00a0")],
        [{"id":"0","kind":"hard","scope":"s","key":"k","status":"inactive"}],
        [None], {},
    ]
    choices = [None, True, False, 0, -1, 1, 0.0, -0.0, 1.0, 10**100, 1e-200, "1", "", "汉字", "\u0000",
               [], [1], [1, 2], [True, None], {}, {"a": 0, "b": 1}, {"b": 1, "a": 0},
               {"nested": [{"empty": {}, "float": -0.0}, []]}, {"a:": "\u0000", "": "b"}]
    # All pairwise comparisons distinguish Python's JSON canonical equivalence.
    for i, a in enumerate(choices):
        for b in choices[i:]:
            cases.append([row(0, a), row(1, b), row(2, a)])
    rng = random.Random(20270101)
    for i in range(40):
        cases.append([row(j, rng.choice(choices), scope=rng.choice(["a:b", "a", "人"]), key=rng.choice(["c", "b:c", "x"]),
                          kind=rng.choice(["hard", "preference", "hypothesis", "temporary"]),
                          status=rng.choice(["active", "active", "inactive"]),
                          expires_at=rng.choice([None, "2026-12-31", "2027-01-02"]),
                          evidence_ref=rng.choice([None, [], "ref"])) for j in range(rng.randint(3, 70))])
    raws = [
        pair('{"a":1,"a":2}', '{"a":2}'),
        pair('{"a":1,"\\u0061":2}', '{"a":2}'),
        pair('{"a":1,"b":2}', '{"b":2,"a":1}'),
        pair('"\\u0061"', '"a"'),
        pair('-0', '0'),
        pair('-0.0', '0.0'),
        pair('1e0', '1.0'),
        pair('1.00', '1.0'),
        pair('1e-999', '0.0'),
        pair('-1e-999', '-0.0'),
        pair('1e999', '1e9999'),
        pair('-1e999', '1e9999'),
        pair('5e-324','4.9406564584124654e-324'),
        pair('1.0000000000000001','1.0'),
        pair('9007199254740993','9007199254740992'),
        pair('1.0000000000000002','1.0'),
        pair('1.2345678901234567','1.2345678901234568'),
        pair('123456789012345678901234567890','123456789012345678901234567891'),
        pair('{"a":[["x","y"],"z"]}', '{"a":["x",["y","z"]]}'),
        pair('{"":{},"x":[]}', '{"":[],"x":{}}'),
    ]
    # Exercise decimal parsing at varying precision and exponent boundaries:
    # each original lexeme must be equivalent to Python's own binary64 spelling.
    number_rng = random.Random(20270101)
    for _ in range(500):
        sign = number_rng.choice(["", "-"])
        raw = (sign + str(number_rng.randint(1, 9)) + "." +
               str(number_rng.getrandbits(number_rng.randint(1, 180))) +
               "e" + str(number_rng.randint(-330, 330)))
        parsed = float(raw)
        canonical = repr(parsed) if math.isfinite(parsed) else sign + "1e999"
        raws.append(pair(raw, canonical))
    large = [row(j, {"key": [j % 4, j % 3]}, scope="s", key=str(j % 100)) for j in range(2000)]
    cases.append(large)
    return [json.dumps(p, ensure_ascii=False) for p in cases] + raws


def main(binary):
    failures = []
    payload = payloads()
    with tempfile.TemporaryDirectory() as tmp:
        manifest = pathlib.Path(tmp) / "manifest.json"
        manifest.write_text(json.dumps({"protocol": "qiming.workspace/1", "state": "ready"}))
        for i, p in enumerate(payload):
            records = json.loads(p)
            try:
                outcome = audit_constraints(manifest, records, TODAY)["result"]
                expected = {k: outcome[k] for k in FIELDS}
            except (ValueError, TypeError):
                expected = None
            result = subprocess.run([binary, "audit-registry", TODAY], input=p, capture_output=True, text=True)
            try:
                actual = json.loads(result.stdout) if result.returncode == 0 else None
            except ValueError:
                actual = "invalid result"
            if expected != actual:
                failures.append((i, expected, actual, result.returncode, p[:200]))
    malformed = ["{", "[", "[{}]", "[null]", "[1]", "[] trailing"]
    for p in malformed:
        result = subprocess.run([binary, "audit-registry", TODAY], input=p, capture_output=True, text=True)
        if result.returncode == 0:
            failures.append(("malformed", p, result.stdout))
    total = len(payload) + len(malformed)
    if failures:
        for f in failures[:8]:
            print(f)
        print(f"{len(failures)} failures / {total}")
        return 1
    print(f"{total}/{total} raw registry cases passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
