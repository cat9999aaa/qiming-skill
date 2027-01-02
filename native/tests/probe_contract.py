"""Synthetic two-tool receipts. Exercise the shipped executable, not a simulator."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def sample(i, signal, winner):
    return dict(task=f"{i + 1:040x}", signal=signal, winner=winner, evidence=digest(f"proof:{i}"))


def request(row):
    return dict(task=row["task"], signal=row["signal"])


def exercise(binary, home):
    def call(command, *rows, scope="test", client="one", ok=True):
        args = [binary, "reforge", "loop", command, "--scope", scope, "--home", home, "--client", client]
        data = "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in rows)
        proc = subprocess.run(args, input=data, text=True, capture_output=True, timeout=30)
        if not ok:
            assert proc.returncode and proc.stderr and not proc.stdout, proc
            return
        assert proc.returncode == 0 and not proc.stderr, proc
        answers = [json.loads(x) for x in proc.stdout.splitlines()]
        assert len(answers) == (len(rows) or 1)
        return answers[0] if len(answers) == 1 else answers

    def trial(scope, pairs, start=0):
        rows = [sample(start + i, signal, winner) for i, (signal, winner) in enumerate(pairs)]
        call("probe", *map(request, rows), scope=scope)
        return call("probe-verify", *rows, scope=scope)[-1]

    initial = call("probe-status")
    assert initial == dict(mask=0, policy=digest("probe_order/1:0"), eligible=0, rounds=0)
    rows = [sample(i, i % 2, i % 2) for i in range(16)]
    p = request(rows[1])
    call("probe-verify", rows[1], ok=False)
    call("probe-rollback", ok=False)
    for invalid in (dict(p, signal=-1), dict(p, signal=2), dict(p, signal=True), dict(p, signal="0"),
                    dict(p, task="z" * 40), dict(p, task="0" * 39), rows[1],
                    '{"task":"' + p["task"] + '","signal":0,"signal":1}'):
        call("probe", invalid, ok=False)
    pins = call("probe", *map(request, reversed(rows)))
    assert all(pin == dict(policy=initial["policy"], mask=0, first=0, load="loaded") for pin in pins)
    call("probe", dict(p, signal=0), ok=False)
    call("probe-verify", dict(rows[1], signal=0), ok=False)
    call("probe-verify", dict(rows[1], evidence="z" * 64), ok=False)
    call("probe-verify", dict(rows[1], winner=2), ok=False)
    assert call("probe-status") == initial
    first = call("probe-verify", *rows[:8])
    assert [r["eligible"] for r in first] == list(range(1, 9))
    assert all(not r["promoted"] and not r["rounds"] and not r["mask"] for r in first)
    assert call("probe-verify", rows[0])["duplicate"]
    call("probe-verify", dict(rows[0], winner=1), ok=False)
    call("probe-verify", dict(rows[0], evidence=rows[8]["evidence"]), ok=False)
    call("probe-verify", dict(rows[8], evidence=rows[0]["evidence"].upper()), ok=False)
    assert call("probe-status")["eligible"] == 8
    report = call("probe-verify", *rows[8:])[-1]
    assert report["promoted"] and report["mask"] == report["candidate"] == 2
    assert report["dev_before"] == report["held_before"] == 4
    assert report["dev_after"] == report["held_after"] == report["regressions"] == 0
    assert report["rounds"] == 1 and report["eligible"] == 0
    assert call("probe-verify", rows[-1])["duplicate"]
    assert call("probe", p, client="two") == dict(pins[0], load="pinned")
    next_task = request(sample(99, 1, 1))
    current = call("probe", next_task, client="two")
    assert current == dict(policy=digest("probe_order/1:2"), mask=2, first=1, load="loaded")
    assert call("probe-status", scope="other") == initial
    assert call("probe", p, scope="other")["load"] == "loaded"
    assert call("status")["eligible"] == 0 and call("outcomes")["routing_rounds"] == 0
    assert call("probe-rollback") == dict(initial, rounds=1)
    assert call("probe", next_task) == dict(current, load="pinned")
    assert call("probe", request(sample(100, 1, 1)))["first"] == 0

    identity = [(0, 0), (1, 1)] * 4
    reverse = [(0, 1), (1, 0)] * 4
    # One newly wrong held case vetoes a strict aggregate improvement.
    bad = trial("regression", identity + identity[:-1] + [(1, 0)])
    assert bad["held_after"] < bad["held_before"] and bad["regressions"] == 1 and not bad["promoted"]
    # Fresh receipts cannot forget an old failure, and the search cannot see held labels.
    again = trial("regression", identity * 2, 16)
    assert again["rounds"] == 2 and again["regressions"] == 1 and not again["promoted"]
    rejected = trial("disagree", identity + reverse)
    assert rejected["candidate"] == 2 and rejected["held_after"] == 8 and not rejected["promoted"]
    rejected = trial("unbalanced", identity + [(1, 1)] * 8)
    assert not rejected["balanced"] and not rejected["promoted"]
    assert trial("reverse", reverse * 2)["mask"] == 1
    print("probe_order/1 synthetic: freeze, replay, scope, two clients, pin, rollback and vetoes passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(str(Path(sys.argv[1]).resolve()), directory)
