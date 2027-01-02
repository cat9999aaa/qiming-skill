"""Exercise workspace bindings and journal invariants using disposable local projects."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HOSTS = ("codex", "claude", "gemini", "cursor", "opencode")


def exercise(binary, project):
    manifest = project / ".qiming/workspace.json"
    entry = project / "AGENTS.md"
    original = b"Keep this local note.\n"
    entry.write_bytes(original)

    def run(*args, payload=None, conflict=False):
        p = subprocess.run([binary, *args], cwd=project, capture_output=True, timeout=30,
                           input=None if payload is None else json.dumps(payload).encode(),
                           env={**os.environ, "PATH": ""})
        assert p.returncode == (3 if conflict else 0), (args, p.returncode, p.stdout, p.stderr)
        reply = json.loads(p.stdout)
        assert reply["status"] == ("conflict" if conflict else "ok"), reply
        if conflict:
            assert not reply["changed"] and reply["diagnostics"], reply
        return reply

    def call(op, relative=False, conflict=False, **args):
        path = ".qiming/workspace.json" if relative else str(manifest)
        return run("--stdin", conflict=conflict, payload=dict(protocol="qiming.tool/1", request_id="test",
                   workspace_manifest=path, op=op, args=args))

    init = ("init", "--root", str(project), "--goal", "Draft a note", "--hosts", ",".join(HOSTS))
    run(*init, "--dry-run")
    assert entry.read_bytes() == original and not manifest.exists()
    first = run(*init)["result"]
    assert first["created"] and entry.read_bytes().startswith(original)
    before = entry.read_bytes()
    again = run(*init)["result"]
    assert again["already_initialized"] and first["instance_id"] == again["instance_id"]
    assert entry.read_bytes() == before

    def check_bindings():
        methods = []
        for host in HOSTS:
            r = call("binding_status", host=host)
            assert r["changed"] == []
            item = r["result"]
            assert item["status"] in ("bound", "bound-copy"), (host, item)
            assert item["instance_id"] == first["instance_id"]
            assert item["context_coverage"]["generated_context"] == "current"
            methods.append(item["method"])
        return methods

    methods = check_bindings()
    record = ".qiming/work/w-0001.json"
    opts = ("--event-id", "note-1", "--workspace-manifest", str(manifest))
    log = ("log", record, "Draft saved", *opts)
    assert run(*log)["result"]["event_id"] == "note-1"
    saved = (project / record).read_bytes()
    retry = run(*log)
    assert retry["result"]["already_recorded"] and retry["changed"] == []
    error = run("log", record, "Other content", *opts, conflict=True)
    assert error["diagnostics"][0]["code"] == "WRITE_CONFLICT"
    assert (project / record).read_bytes() == saved
    assert [e["id"] for e in json.loads(saved)["events"]].count("note-1") == 1

    note = b"Draft reviewed by the editor."
    (manifest.parent / "startup.md").write_bytes(note + b"\n")
    assert call("binding_status", host="codex", relative=True)["result"]["status"] == "stale-context"
    call("refresh_context")
    assert entry.read_bytes().startswith(original) and note in entry.read_bytes()
    assert check_bindings() == methods
    assert call("refresh_context", relative=True)["changed"] == []
    edited = entry.read_bytes().replace(note, b"Edited manually")
    entry.write_bytes(edited)
    call("refresh_context", conflict=True)
    assert entry.read_bytes() == edited and (project / record).read_bytes() == saved
    print("PASS workspace bindings", dict(zip(HOSTS, methods)), "log replay, conflict, refresh and local edit")


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    with TemporaryDirectory() as work:
        parent = Path(work)
        default = parent / "default"
        default.mkdir()
        for _ in range(2):
            p = subprocess.run([binary, "init", "--root", str(default)], cwd=default,
                               capture_output=True, timeout=30)
            assert p.returncode == 0, (p.stdout, p.stderr)
        project = parent / "sample project"
        project.mkdir()
        exercise(binary, project)
