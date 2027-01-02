"""Anonymous malformed inputs and executable examples for the CLI boundary."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory() as tmp:
    def invoke(args, text="", ok=True):
        result = subprocess.run([exe, *args], input=text.encode(), capture_output=True, cwd=tmp, timeout=15)
        assert result.returncode == (0 if ok else 2), (args, result)
        assert b"blood failure:" not in result.stderr + result.stdout
        if not ok:
            assert result.stderr.strip() and not result.stdout, (args, result)
            assert b"private-example" not in result.stderr
        return result.stdout.decode()

    bad = '{"private-example":'
    for args in [
        ["rules", "audit-registry", "2025-10-10"], ["reforge", "compare"],
        ["reforge", "learn", "absent.json"], ["reforge", "rsi", "invalid.json"],
        ["reforge", "audit", "-"], ["reforge", "route", "-", "small"],
        ["reforge", "refine"], ["reforge", "observe", "--strict"], ["--lang", "zz", "--help"],
        ["reforge", "--lang=zz", "--help"], ["reforge", "route", "-", "small", "--threshold", "bad"],
    ]:
        Path(tmp, "invalid.json").write_text("{}", encoding="utf8")
        invoke(args, bad, ok=False)
    invoke(["rules", "audit-registry", "2025-10-10"], "{}", ok=False)
    invoke(["reforge", "compare"], "[]", ok=False)
    assert not invoke(["reforge", "observe"], bad)
    commands = {
        "rules": ["rules", "audit-registry", "2025-10-10"],
        "audit": ["reforge", "audit", "-"],
        "route": ["reforge", "route", "-", "small"],
        "observe": ["reforge", "observe", "--strict"],
        "compare": ["reforge", "compare"],
        "refine": ["reforge", "refine"],
        "learn": ["reforge", "learn"],
    }
    for lang in ["en", "ja", "zh-TW", "zh-CN"]:
        for name, args in commands.items():
            usage = (["rules"] if name == "rules" else ["reforge", name]) + ["--help"]
            help_text = invoke(["--lang", lang, *usage])
            examples = [l for l in help_text.splitlines() if l.startswith(("[{", "{"))]
            assert len(examples) == 1, (name, help_text)
            row = json.loads(examples[0])
            if name == "learn":
                assert {"seed", "proposer", "runner", "judge", "timeout", "rounds"} <= row.keys()
            else:
                out = invoke(args, examples[0])
                if name == "compare":
                    assert out.strip() == "candidate"
                else:
                    json.loads(out)
print("PASS diagnostics, observer compatibility, example shapes and four help languages")
