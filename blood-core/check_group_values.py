"""Compare native canonical-value classification against Python's actual audit.

This does not port registry parsing, grouping by scope/key, or ID validation.
"""
import json
import pathlib
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/qiming/scripts"))
from qiming_core.constraint_audit import audit_constraints


def oracle(manifest, values):
    rules = [
        {"id": str(i), "kind": "preference", "scope": "project",
         "key": "setting", "value": value}
        for i, value in enumerate(values)
    ]
    audit = audit_constraints(manifest, rules, "2026-12-31")["result"]
    conflict = bool(audit["conflicting_keys"])
    redundant = bool(audit["redundant_keys"])
    return {
        (False, False): "none", (True, False): "conflict",
        (False, True): "redundant", (True, True): "both",
    }[conflict, redundant]


def main(binary):
    cases = [
        [], [1], [1, 1], [1, 2], [1, 2, 1], [1, True],
        [1, 1.0], [None, None], ["", ""], ["a", "A"],
        [{"a": 1, "b": 2}, {"b": 2, "a": 1}],
        [["x", "y"], ["y", "x"]],
        ["中文", "中文", "日本語"], ["a\nb", "a\\nb"],
        ["\\", "\\"], [False, 0, False],
    ]
    rng = random.Random(20261231)
    for _ in range(32):
        cases.append([rng.choice([1, 2, "1", True, None, "甲", "乙"])
                      for _ in range(rng.randrange(0, 24))])
    failures = []
    with tempfile.TemporaryDirectory() as directory:
        manifest = pathlib.Path(directory) / "manifest.json"
        manifest.write_text(json.dumps({"protocol": "qiming.workspace/1", "state": "ready"}))
        for i, values in enumerate(cases):
            encoded = [json.dumps(v, ensure_ascii=False, sort_keys=True) for v in values]
            want = oracle(manifest, values)
            result = subprocess.run([binary, "classify-values", *encoded],
                                    capture_output=True, text=True, check=False)
            if result.returncode != 0 or result.stdout.strip() != want:
                failures.append((i, want, result.returncode, result.stdout.strip()))
    if failures:
        for failure in failures[:6]:
            print(failure)
        print(f"{len(failures)} failures / {len(cases)}")
        return 1
    print(f"{len(cases)}/{len(cases)} canonical-value classification cases passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
