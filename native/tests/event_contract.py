"""Synthetic stdio interoperability and feedback. No hosted agent needed."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def exercise(binary, home):
    base = [str(Path(binary).resolve()), "reforge", "loop"]

    def call(command, *rows, client="sample", ok=True, scope="writing.edit"):
        args = base + [command, "--home", home, "--client", client, "--scope", scope]
        proc = subprocess.run(args, input="".join(json.dumps(row) + "\n" for row in rows),
                              capture_output=True, text=True, timeout=25)
        if not ok:
            assert proc.returncode and proc.stderr and not proc.stdout, proc
            return
        assert not proc.returncode and not proc.stderr, proc
        data = [json.loads(line) for line in proc.stdout.splitlines()]
        assert len(data) == (len(rows) or 1)
        return data[0] if len(data) == 1 else data

    info = json.loads(subprocess.check_output(base + ["info"]))
    assert "qiming.event/1" in info["protocols"] and info["policy_abi"] == "match_root/1"
    initial = dict(protocol="qiming.event/1", task_id="one", event_id="first",
                   host_version="3", model="m", plan="p", skill="compose", skill_version="2",
                   domain="writing", stage="edit", kind="input", text="Review the draft")
    tool = dict(initial, event_id="a", kind="tool", tool="render", step="compile", exitCode=1)
    first, attempt = call("run", initial, tool)
    assert first["load"] == "loaded" and attempt["load"] == "pinned"
    assert first["meta"]["protocol"] == initial["protocol"]
    assert call("run", initial) == {"duplicate": True, "original": first}
    for bad in (dict(initial, text="conflict"), dict(initial, protocol="qiming.event/2"),
                dict(initial, protocol=""), dict(initial, event_id="")):
        call("run", bad, ok=False)
    call("run", dict(tool, event_id="retry"))
    assert not call("insights")["patterns"]
    call("run", dict(tool, task_id="two"), dict(tool, task_id="three", exitCode=0),
         dict(tool, task_id="four", exitCode=None), dict(tool, task_id="five", skill_version="3"))
    fb = dict(initial, kind="feedback", event_id="response", target="a", feedback="reject")
    call("run", dict(fb, target="absent"), ok=False)
    call("run", fb)
    call("run", dict(fb, event_id="amend", feedback="edit", evidence="revision-2"))
    stats = call("insights")
    assert stats["unknown_exit"] == 1 and len(stats["patterns"]) == 1, stats
    group, = stats["patterns"]
    assert (group["tasks"], group["tasks_with_error"]) == (3, 2)
    assert group["group"]["model"] == "m" and group["group"]["skill_version"] == "2"
    assert group["confidence"] == "descriptive_only"
    assert [row["response"] for row in stats["feedback"]] == ["reject", "edit"]
    assert not call("insights", client="other")["patterns"]
    assert not call("insights", scope="writing.check")["patterns"]
    ref = dict(task="one", uid="a")
    assert call("evidence", ref) == attempt
    call("evidence", ref, client="other", ok=False)
    assert call("status")["eligible"] == 0
    # Host registration is outside JSON. A second process owns a separate ID space.
    assert call("run", initial, client="other")["load"] == "loaded"
    print("event/1: handshake, idempotence, conflicts, evidence, host isolation and feedback passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(sys.argv[1], directory)
