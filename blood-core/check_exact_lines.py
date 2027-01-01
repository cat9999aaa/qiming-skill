"""Compare native exact-line audit against actual Python audit_constraints."""
import json
import pathlib
import random
import subprocess
import sys
import tempfile
import unicodedata
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/qiming/scripts"))
from qiming_core.constraint_audit import audit_constraints

def main(binary):
    cases = [
        ("empty", "", ""),
        ("order and noncontiguous", "alpha\nbeta\nbeta\nalpha\n", "beta\nalpha"),
        ("trim and prefix", "  - one \n2) one\n* one\n+  one\n", "one\n1. one"),
        ("markers are literal ASCII space", "-\tone\n1.\tone\n-\u00a0one", "one\n- one\n1. one"),
        ("fences toggle any prefix", "~~~lang\nhide\n```lang\nvisible\n~~~", "hide\nvisible"),
        ("skip prefixes", " # heading\n <!-- comment\n | table\nnormal\n", "# heading\n<!-- comment\n| table\nnormal"),
        ("unicode whitespace", "a\u00a0b\na\u2003b\na\u001fb", "a b"),
        ("distinct normalization", "é\ne\u0301\n\u200ba\na\x00b", "é\ne\u0301\n\u200ba\na\x00b"),
        ("no markers after nonmatching digits", "². text\nⅢ. text\n0) text", "text\n². text\nⅢ. text"),
        ("wide decimal range", "١. text\n𝟘𝟙) text\n９. text", "text"),
    ]
    for sep in ("\n","\r","\r\n","\v","\f","\x1c","\x1d","\x1e","\x85","\u2028","\u2029"):
        cases.append((f"splitlines {sep!r}", sep.join(["a","","a","b",""]) + sep, "b\na"))
    # Test every decimal codepoint block in the active Python Unicode version.
    starts = [chr(i) for i in range(sys.maxunicode+1)
              if unicodedata.category(chr(i)) == "Nd" and (i == 0 or unicodedata.category(chr(i-1)) != "Nd")]
    for c in starts:
        cases.append((f"Nd {ord(c):X}", c + ". sample\n"+c+c+") sample", "sample"))
    rng = random.Random(20270102)
    pool = ["a", " a", "- a", "٢) a", "b", "b\t x", "b x", "~~~ f", "``` f", "# a", " | a", "<!--b", "  "]
    seps = ["\n","\r","\r\n","\u2029","\u0085","\x1e"]
    for i in range(40):
        docs = [ "".join(rng.choice(pool)+rng.choice(seps) for _ in range(30)) for _ in range(2)]
        cases.append((f"seeded composition {i}", *docs))
    failures=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp); man=root/"manifest.json"
        man.write_text(json.dumps({"protocol":"qiming.workspace/1","state":"ready"}))
        for label,a,b in cases:
            rows=[{"name":"startup.md","text":a},{"name":"conventions.md","text":b}]
            for row in rows:
                (root/row["name"]).write_bytes(row["text"].encode("utf-8"))
            expected={"exact_duplicates":audit_constraints(man,rules=[],as_of="2027-01-01")["result"]["exact_duplicates"]}
            p=subprocess.run([binary,"audit-lines",unicodedata.unidata_version],input=json.dumps(rows,ensure_ascii=False),text=True,capture_output=True,timeout=10)
            actual=json.loads(p.stdout) if p.returncode == 0 else None
            if actual != expected: failures.append((label, expected, actual))
    rejected = [
        ("unsupported Unicode version", "14.0.0", "[]"),
        ("malformed JSON", "15.0.0", "["),
        ("not an array", "15.0.0", "{}"),
        ("not a source object", "15.0.0", "[42]"),
        ("missing text", "15.0.0", '[{"name":"a"}]'),
        ("non-string text", "15.0.0", '[{"name":"a","text":12}]'),
        ("lone surrogate", "15.0.0", r'[{"name":"a","text":"\uD800"}]'),
    ]
    for label, version, raw in rejected:
        p=subprocess.run([binary,"audit-lines",version],input=raw,text=True,capture_output=True,timeout=10)
        if p.returncode == 0: failures.append((label,"nonzero exit",p.stdout))
    count = len(cases) + len(rejected)
    print(f"Exact-line native oracle: {count-len(failures)}/{count}; Unicode {unicodedata.unidata_version}")
    for f in failures[:4]: print(repr(f))
    return bool(failures)
if __name__=="__main__": raise SystemExit(main(sys.argv[1]))
