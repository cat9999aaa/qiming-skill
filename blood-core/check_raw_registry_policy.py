"""Native input-policy challenge, using actual Python workspace registry loading."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/qiming/scripts"))
from qiming_core.constraint_audit import audit_constraints

FIELDS = ("expired_temporary", "review_hard", "missing_evidence", "conflicting_keys", "redundant_keys")
TODAY = "2027-01-01"


def pair(a, b=None):
    b = a if b is None else b
    return ('[{"id":"a","kind":"hard","scope":"s","key":"k","value":' + a +
            '},{"id":"b","kind":"hard","scope":"s","key":"k","value":' + b + '}]')


def main(binary):
    failures = []
    total = 0
    original_limit = sys.get_int_max_str_digits()
    with tempfile.TemporaryDirectory() as tmp:
        manifest = pathlib.Path(tmp) / "manifest.json"
        manifest.write_text(json.dumps({"protocol":"qiming.workspace/1","state":"ready"}))
        registry = manifest.parent / "constraints.json"

        def run(name, data, config=None, fallback=False, command="audit-registry"):
            nonlocal total
            total += 1
            env = os.environ.copy()
            env.pop("PYTHONINTMAXSTRDIGITS", None)
            if config is not None:
                env["PYTHONINTMAXSTRDIGITS"] = config
            probe = subprocess.run([sys.executable, "-c", "import sys;print(sys.get_int_max_str_digits())"],
                                   env=env, capture_output=True, text=True)
            expected = None
            if probe.returncode == 0:
                sys.set_int_max_str_digits(int(probe.stdout))
                registry.write_text(data)
                try:
                    result = audit_constraints(manifest, as_of=TODAY)["result"]
                    expected = {k: result[k] for k in FIELDS}
                    if command == "audit-lifecycle":
                        records = json.loads(data)
                        expected = {k: result[k] for k in FIELDS[:3]}
                        expected["included_ids"] = [r["id"] for r in records
                            if r.get("status", "active") == "active" and r["id"] not in result["expired_temporary"]]
                except (ValueError, TypeError, RecursionError):
                    pass
            if fallback:
                # Preserve Python's wider input capability, but do not allow
                # Blood to return lossy/unsupported decisions as final.
                assert expected is not None, name
                expected = None
            p = subprocess.run([binary, command, TODAY], input=data, text=True,
                               capture_output=True, timeout=10, env=env)
            actual = json.loads(p.stdout) if p.returncode == 0 else None
            okay = expected == actual
            if not okay:
                failures.append(name)
            print(f"{'PASS' if okay else 'FAIL'}: {name}")

        try:
            for n in (4299, 4300, 4301, 5000):
                for sign in ("", "-"):
                    raw = sign + "1" * n
                    run(f"integer {n} {sign!r}", pair(raw))
                    run(f"float {n} {sign!r}", pair(raw + ".0"))
            large = "1" * 4301
            for label, data in (
                ("overwritten value", '[{"id":"a","kind":"hard","scope":"s","key":"k","value":'+large+',"value":2}]'),
                ("ignored value", '[{"id":"a","kind":"hard","scope":"s","key":"k","value":2,"status":"inactive","ignored":'+large+'}]'),
                ("nested duplicate", '[{"id":"a","kind":"hard","scope":"s","key":"k","value":{"x":'+large+',"x":2}}]'),
            ):
                for command in ("audit-registry", "audit-lifecycle"):
                    run(label+" "+command, data, command=command)
            for config in ("640", "0", "+640", "00640", "", "-0", "\t640", "2147483647", "500", "abc", "2147483648", "640 "):
                for n in (640, 641, 4301):
                    run(f"Python config {config!r} digit count {n}", pair("1"*n), config=config)
            for a,b in ((r'"\uD800"', r'"\uD801"'), (r'"\uDFFF"',r'"\uFFFD"'),
                        (r'{"\uD800":1}',r'{"\uD801":1}')):
                run(f"lossless fallback {a}", pair(a,b), fallback=True)
                run(f"lifecycle lossless fallback {a}", pair(a,b), fallback=True, command="audit-lifecycle")
            run("paired surrogate remains valid", pair(r'"\uD83D\uDE00"', '"😀"'))
            for depth in (10, 64, 125, 126, 127, 128, 256, 512):
                node = "[" * depth + "1" + "]" * depth
                run(f"container depth {depth}", pair(node), fallback=depth>126)
            run("duplicate decoded value", r'[{"id":"a","kind":"hard","scope":"s","key":"k","value":1,"\u0076alue":2},{"id":"b","kind":"hard","scope":"s","key":"k","value":2}]')
        finally:
            sys.set_int_max_str_digits(original_limit)
    print(f"{total-len(failures)}/{total} cases passed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
