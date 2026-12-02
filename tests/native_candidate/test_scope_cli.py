"""Differential acceptance of the public scope command, using temporary projects only."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


SEED = Path(__file__).resolve().parents[2] / "skills/qiming/scripts"
MANIFEST = Path(".qiming/workspace.json")
READY = {"protocol": "qiming.workspace/1", "state": "ready", "workspace_id": "旧实例-夹具"}


def run(entry, cwd, *args, wire=None, env=None, pass_fds=()):
    return subprocess.run(
        [sys.executable, "-B", str(entry), *map(str, args)],
        input=json.dumps(wire).encode() if wire is not None else b"",
        capture_output=True, cwd=cwd, timeout=15, check=False, pass_fds=pass_fds,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})},
    )


def request(manifest, start):
    return {"protocol": "qiming.tool/1", "request_id": "scope", "op": "scope_check",
            "workspace_manifest": str(manifest), "args": {"start_dir": str(start)}}


def equal_response(actual, wanted):
    assert actual.returncode == wanted.returncode, (actual.stderr, wanted.stderr)
    # Compare JSON types as well as values (Python's True == 1 would hide a mismatch).
    decoded = json.loads(actual.stdout)
    assert json.dumps(decoded, sort_keys=True) == json.dumps(json.loads(wanted.stdout), sort_keys=True)
    return decoded


@pytest.fixture(scope="module")
def projects(tmp_path_factory):
    temp = tmp_path_factory.mktemp("scope-instances")
    if sys.platform != "linux" or not os.access(SEED / "native-bin/qiming-scope", os.X_OK):
        reason = "build the Linux reader with python3 native/build.py"
        if os.environ.get("QIMING_REQUIRE_NATIVE_TESTS") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    roots = [temp / "第一项目", temp / "第二项目"]
    for root in roots:
        root.mkdir()
        init = run(SEED / "qiming.py", root, "--stdin", wire={
            "protocol": "qiming.tool/1", "request_id": "scope-fixture", "op": "init",
            "workspace_manifest": str(root / MANIFEST),
            "args": {"root": str(root), "goal": "范围验收", "hosts": "codex", "entry": "agents"},
        })
        assert init.returncode == 0 and json.loads(init.stdout)["status"] == "ok", init.stderr
    assert len({json.loads((root / MANIFEST).read_bytes())["workspace_id"] for root in roots}) == 2
    scripts = roots[0] / ".qiming/qiming-user/scripts"
    # A second copy of the same public entry with no engine provides the Python oracle.
    reference = temp / "python-scripts"
    shutil.copytree(scripts, reference, ignore=shutil.ignore_patterns("native-bin", "__pycache__"))
    reader = scripts / "native-bin/qiming-scope"
    real = temp / "materialized-reader"
    reader.rename(real)
    reader.write_text(
        '#!/bin/sh\nset -eu\ncat > "$QIMING_CAPTURE"\n'
        'printf "%s\\n" "$@" >> "$QIMING_CAPTURE.argv"\n'
        'exec "$QIMING_REAL" "$@" < "$QIMING_CAPTURE"\n', encoding="utf-8",
    )
    reader.chmod(0o700)
    return roots, scripts / "qiming.py", reference / "qiming.py", real


CASES = (
    "primary-root", "primary-control", "second-root", "outside-primary", "outside-secondary",
    "absent", "malformed-json", "non-object", "non-string-id", "unready", "duplicate-nested-key",
    "empty-root", "absolute-root", "boolean-root", "worktree-file", "broken-nested", "same-id-nested",
    "other-id-nested", "symlink-nearest", "explicit-root", "legacy-root", "ambiguous-legacy-roots",
)


def scope_case(case, roots, temp):
    first, second = roots
    active = {"status": "active", "active": True}
    outside = {"status": "outside", "active": False}
    pairs = {
        "primary-root": (first / MANIFEST, first, active),
        "primary-control": (first / MANIFEST, (first / MANIFEST).parent, active),
        "second-root": (second / MANIFEST, second, active),
        "outside-primary": (first / MANIFEST, second, outside),
        "outside-secondary": (second / MANIFEST, first, outside),
    }
    if case in pairs:
        return pairs[case]
    manifest = temp / MANIFEST
    manifest.parent.mkdir()
    broken = {
        "absent": None, "malformed-json": "{", "non-object": "[]",
        "non-string-id": json.dumps({**READY, "workspace_id": 7}),
        "unready": json.dumps({**READY, "state": "initializing"}),
        "duplicate-nested-key": json.dumps(READY)[:-1] + ',"meta":{"a":0,"a":1}}',
    }
    if case in broken:
        if broken[case] is not None:
            manifest.write_text(broken[case], encoding="utf-8")
        return manifest, temp, {"status": "conflict", "reason": "instance-not-ready"}
    invalid = {"empty-root": "", "absolute-root": "/absolute", "boolean-root": False}
    if case in invalid:
        manifest.write_text(json.dumps({**READY, "project_root": invalid[case]}), encoding="utf-8")
        return manifest, temp, {"status": "conflict", "reason": "invalid-project-root"}
    custom = {
        "explicit-root": {"project_root": "../.."},
        "legacy-root": {"roots": {"project": {"location": "../.."}}},
        "ambiguous-legacy-roots": {"roots": {"a": {"location": "../.."}, "b": {"location": "."}}},
    }
    if case in custom:
        manifest = temp / "custom/control/instance.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({**READY, **custom[case]}), encoding="utf-8")
        expected = ({"status": "conflict", "reason": "invalid-project-root"} if case == "ambiguous-legacy-roots"
                    else {**active, "workspace_id": READY["workspace_id"]})
        return manifest, temp, expected
    manifest.write_text(json.dumps(READY), encoding="utf-8")
    git = temp / "git"
    inner = git / "child"
    start = inner / "work"
    start.mkdir(parents=True)
    (git / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    boundary = git
    if case != "worktree-file":
        marker = inner / MANIFEST
        marker.parent.mkdir()
        values = {"broken-nested": "[", "same-id-nested": json.dumps(READY),
                  "other-id-nested": json.dumps({**READY, "workspace_id": "另一实例"}),
                  "symlink-nearest": json.dumps(READY)}
        marker.write_text(values[case], encoding="utf-8")
        boundary = inner
    if case == "symlink-nearest":
        alias = temp / "别名"
        alias.symlink_to(start, target_is_directory=True)
        start = alias
    return manifest, start, {"status": "nested-project", "boundary": str(boundary), "active": False}


@pytest.mark.parametrize("case", CASES)
def test_scope_short_matches_full_python_protocol(case, projects, tmp_path):
    roots, entry, oracle, real = projects
    manifest, start, expected = scope_case(case, roots, tmp_path)
    # Use short relative paths even under a long pytest --basetemp.
    manifest_arg = os.path.relpath(manifest, roots[0])
    start_arg = os.path.relpath(start, roots[0])
    wire = request(manifest_arg, start_arg)
    capture = tmp_path / "native-request"
    actual = run(entry, roots[0], "scope", "--workspace-manifest", manifest_arg, "--start-dir", start_arg,
                 env={"QIMING_CAPTURE": str(capture), "QIMING_REAL": str(real)})
    wanted = run(oracle, roots[0], "--stdin", wire=wire)
    assert wanted.returncode == 0, wanted.stdout
    result = equal_response(actual, wanted)["result"]
    assert expected.items() <= result.items()
    assert json.loads(capture.read_bytes()) == wire
    assert capture.with_suffix(".argv").read_text().splitlines() == ["--stdin"]
    assert actual.stderr == b""


ARGUMENTS = {
    "default-cwd": ["--workspace-manifest", "{m}"],
    "relative-path": ["--workspace-manifest", ".qiming/workspace.json", "--start-dir", "."],
    "reversed": ["--start-dir", ".", "--workspace-manifest", "{m}"],
    "joined": ["--workspace-manifest={m}", "--start-dir=."],
    "abbreviated": ["--workspace-m", "{m}", "--start", "."],
    "repeated": ["--workspace-manifest", "first", "--workspace-manifest", "{m}"],
    "single-dash-value": ["--workspace-manifest", "{m}", "--start-dir", "-"],
    "empty-path": ["--workspace-manifest", ""],
    "help": ["--help"], "help-short": ["-h"],
    "no-options": [], "missing-manifest-value": ["--workspace-manifest"],
    "missing-start-value": ["--workspace-manifest", "{m}", "--start-dir"],
    "option-as-value": ["--workspace-manifest", "--start-dir", "."],
    "unexpected-option": ["--workspace-manifest", "{m}", "--unexpected"],
    "trailing-positional": ["--workspace-manifest", "{m}", "--", "extra"],
}


@pytest.mark.parametrize("case", ARGUMENTS)
def test_scope_argparse_contract(case, projects, tmp_path, capsys, monkeypatch):
    roots, entry, oracle, real = projects
    root = roots[0]
    argv = [arg.format(m=root / MANIFEST) for arg in ARGUMENTS[case]]
    capture = tmp_path / "native-request"
    env = {"QIMING_CAPTURE": str(capture), "QIMING_REAL": str(real)}
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("PYTHON_COLORS", "0")
    parser = argparse.ArgumentParser(prog="qiming.py scope")
    parser.add_argument("--workspace-manifest", required=True, metavar="PATH")
    parser.add_argument("--start-dir", default=".", metavar="DIR")
    try:
        parsed = parser.parse_args(argv)
    except SystemExit as stopped:
        captured = capsys.readouterr()
        actual = run(entry, root, "scope", *argv, env=env)
        assert (actual.returncode, actual.stdout.decode(), actual.stderr.decode()) == (
            stopped.code, captured.out, captured.err)
        assert not capture.exists()
        return
    actual = run(entry, root, "scope", *argv, env=env)
    wire = request(parsed.workspace_manifest, parsed.start_dir)
    equal_response(actual, run(oracle, root, "--stdin", wire=wire))
    assert actual.stderr == b""
    assert json.loads(capture.read_bytes()) == wire


def reply_script(data, code, marker):
    return (f"#!{sys.executable}\nimport sys\nsys.stdin.buffer.read()\n"
            f"with open({str(marker)!r}, 'w') as marker:\n marker.write('1')\n"
            f"sys.stdout.buffer.write({data!r})\nraise SystemExit({code})\n")


@pytest.mark.parametrize("case", [
    "missing", "not-executable", "cannot-execute", "symlink", "unparseable", "wrong-id",
    "wrong-protocol", "missing-fields", "wrong-exit", "unsupported-input", "unsupported-operation",
])
def test_scope_engine_fallback(case, projects, tmp_path):
    roots, _, oracle, _ = projects
    scripts = tmp_path / "scripts"
    shutil.copytree(oracle.parent, scripts)
    reader = scripts / "native-bin/qiming-scope"
    reader.parent.mkdir()
    root = roots[0]
    wire = request(root / MANIFEST, ".")
    wanted = run(oracle, root, "--stdin", wire=wire)
    reply = {**json.loads(wanted.stdout), "result": {"unexpected": "engine fixture"}}
    code = 0
    if case == "wrong-id":
        reply["request_id"] = "another-request"
    elif case == "wrong-protocol":
        reply["protocol"] = "unknown"
    elif case == "missing-fields":
        del reply["changed"]
    elif case == "wrong-exit":
        code = 4
    elif case in ("unsupported-input", "unsupported-operation"):
        reply.update(status="error", result=None, diagnostics=[{"code": case.upper().replace("-", "_")}])
        code = 2
    data = b"{" if case == "unparseable" else json.dumps(reply).encode()
    body = reply_script(data, code, tmp_path / "called")
    if case != "missing":
        target = tmp_path / "external-reader" if case == "symlink" else reader
        target.write_text("not an executable format" if case == "cannot-execute" else body, encoding="utf-8")
        target.chmod(0o600 if case == "not-executable" else 0o700)
        if case == "symlink":
            reader.symlink_to(target)
    actual = run(scripts / "qiming.py", root, "scope", "--workspace-manifest", root / MANIFEST)
    assert equal_response(actual, wanted)["result"]["active"] is True
    assert (tmp_path / "called").exists() == (case not in {"missing", "not-executable", "cannot-execute", "symlink"})


@pytest.mark.parametrize(("status", "code"), [("error", 2), ("conflict", 3), ("partial", 4)])
def test_valid_engine_receipt_retains_exit_code(status, code, projects, tmp_path):
    roots, _, oracle, _ = projects
    scripts = tmp_path / "scripts"
    shutil.copytree(oracle.parent, scripts)
    engine = scripts / "native-bin/qiming-scope"
    engine.parent.mkdir()
    wire = request(MANIFEST, ".")
    reply = {"protocol": "qiming.tool/1", "request_id": "scope", "status": status,
             "result": None, "changed": [], "run_id": None, "diagnostics": [
                 {"code": "IO_ERROR", "message": "fixture", "locator": None,
                  "retryable": False, "details": {}, "hint": "fixture"}]}
    marker = tmp_path / "called"
    engine.write_text(reply_script(json.dumps(reply).encode(), code, marker), encoding="utf-8")
    engine.chmod(0o700)
    for argv, data in [(["scope", "--workspace-manifest", MANIFEST], None), (["--stdin"], wire)]:
        actual = run(scripts / "qiming.py", roots[0], *argv, wire=data)
        assert marker.read_text() == "1"
        marker.unlink()
        assert actual.returncode == code and json.loads(actual.stdout) == reply
        assert actual.stderr == b""


def test_missing_start_retries_real_unsupported_result(projects, tmp_path):
    roots, entry, oracle, real = projects
    root = roots[0]
    missing = root / "absent-directory"
    manifest = root / MANIFEST
    wire = request(manifest, missing)
    raw = subprocess.run([real, "--stdin"], input=json.dumps(wire).encode(), capture_output=True,
                         cwd=root, timeout=10, check=False)
    assert raw.returncode == 2 and json.loads(raw.stdout)["diagnostics"][0]["code"] == "UNSUPPORTED_INPUT"
    capture = tmp_path / "native-request"
    public = run(entry, root, "scope", "--workspace-manifest", manifest, "--start-dir", missing,
                 env={"QIMING_CAPTURE": str(capture), "QIMING_REAL": str(real)})
    assert equal_response(public, run(oracle, root, "--stdin", wire=wire))["result"]["active"] is True
    assert json.loads(capture.read_bytes()) == wire and not missing.exists()


@pytest.mark.parametrize("length", [511, 512, 513, 4096])
def test_scope_transport_sizes(length, projects, tmp_path):
    roots, entry, oracle, real = projects
    # Redundant separators exercise the transport while resolving to the same project.
    base = request(MANIFEST, ".")
    start = "." + "/" * (length - len(json.dumps(base).encode()))
    wire = request(MANIFEST, start)
    assert len(json.dumps(wire).encode()) == length
    capture = tmp_path / "native-request"
    actual = run(entry, roots[0], "scope", "--workspace-manifest", MANIFEST, "--start-dir", start,
                 env={"QIMING_CAPTURE": str(capture), "QIMING_REAL": str(real)})
    assert equal_response(actual, run(oracle, roots[0], "--stdin", wire=wire))["result"]["active"] is True
    assert json.loads(capture.read_bytes()) == wire


@pytest.mark.parametrize("invocation", ["scope", "--stdin"])
def test_scope_engine_does_not_inherit_unrelated_fd(invocation, projects, tmp_path):
    roots, _, oracle, real = projects
    scripts = tmp_path / "scripts"
    shutil.copytree(oracle.parent, scripts)
    engine = scripts / "native-bin/qiming-scope"
    engine.parent.mkdir()
    observation = tmp_path / "fd-observation"
    # This empty test file has a known inode. No file contents are read.
    with (tmp_path / "inherited-test-descriptor").open("wb") as marker:
        fd = marker.fileno()
        ident = os.fstat(fd)
        engine.write_text(
            f"#!{sys.executable}\nimport os, sys\n"
            f"try:\n stat = os.fstat({fd})\n same = (stat.st_dev, stat.st_ino) == {(ident.st_dev, ident.st_ino)!r}\n"
            "except OSError:\n same = False\n"
            f"with open({str(observation)!r}, 'w') as result:\n result.write(str(same))\n"
            f"os.execv({str(real)!r}, [{str(real)!r}, *sys.argv[1:]])\n", encoding="utf-8")
        engine.chmod(0o700)
        wire = request(MANIFEST, ".")
        flags = ["scope", "--workspace-manifest", MANIFEST] if invocation == "scope" else ["--stdin"]
        actual = run(scripts / "qiming.py", roots[0], *flags,
                     wire=wire if invocation == "--stdin" else None, pass_fds=(fd,))
    equal_response(actual, run(oracle, roots[0], "--stdin", wire=wire))
    assert observation.read_text() == "False", "the engine inherited its parent CLI's unrelated descriptor"
