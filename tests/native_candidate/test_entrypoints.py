"""Black-box candidate acceptance through the public seed and materialized qiming.py."""

import hashlib
import io
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SEED = REPO / "skills/qiming"
BIN = Path("scripts/native-bin")
NAMES = ("qiming-scope", "qiming-write")
PY_ENTRY = Path("scripts/qiming.py")
WORK = ".qiming/work/w-0001.json"
REF = {"kind": "file", "root": "project", "path": WORK}
BASELINE = "6c5c5a1b6f3a23b8b6534fa40e81d91f4ad8c47e"
EXIT_CODES = {"ok": 0, "ok_with_warnings": 0, "error": 2, "conflict": 3, "partial": 4}


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def message(root, operation, args):
    return json.dumps(
        {
            "protocol": "qiming.tool/1",
            "request_id": "candidate-test",
            "workspace_manifest": str(root / ".qiming/workspace.json"),
            "op": operation,
            "args": args,
        },
        ensure_ascii=False,
    ).encode()


def log_args(key="shift-1"):
    return {
        "work_ref": REF,
        "event": {
            "id": key,
            "kind": "handoff",
            "summary": "交班已核对",
            "observed_at": "2026-12-02T07:00:00Z",
        },
        "intent_ref": "w-0001",
    }


class Tools(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="qiming-candidate-")
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name).resolve()
        self.root = self.tmp / "临时项目"
        self.root.mkdir()
        self.seed = SEED
        self.cli = SEED / PY_ENTRY
        self.env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        self.env.pop("QIMING_TEST_PAUSE", None)
        self.env.pop("ORCA_CLI_COMMAND", None)

    def invoke(
        self, op, args, *, root=None, cli=None, cwd=None, flags=(), status="ok", env=None, request_file=False
    ):
        root = root or self.root
        data = message(root, op, args)
        command = [sys.executable, "-B", str(cli or self.cli), *flags]
        if request_file:
            where = self.tmp / "request.json"
            where.write_bytes(data)
            command.extend(["--request", str(where)])
        else:
            command.append("--stdin")
        proc = subprocess.run(
            command,
            check=False,
            input=None if request_file else data,
            capture_output=True,
            cwd=cwd or root,
            env={**self.env, **(env or {})},
            timeout=30,
        )
        self.assertEqual(proc.returncode, EXIT_CODES[status], (op, proc.stdout, proc.stderr))
        response = json.loads(proc.stdout)
        self.assertEqual(response["request_id"], "candidate-test")
        self.assertEqual(response["status"], status, response)
        return response

    def initialize(self, *, seed=None):
        seed = seed or self.seed
        self.invoke(
            "init",
            {"root": str(self.root), "goal": "核对中文交班材料", "hosts": "codex", "entry": "agents"},
            cli=seed / PY_ENTRY,
        )
        self.instance = self.root / ".qiming/qiming-user"
        self.cli = self.instance / PY_ENTRY
        self.manifest = self.root / ".qiming/workspace.json"
        self.work = self.root / WORK
        self.assertTrue(self.cli.is_file())
        self.workspace = load(self.manifest)["workspace_id"]

    def check_short(self, command, *args, expected, cwd=None):
        short = subprocess.run(
            [sys.executable, "-B", str(self.cli), command, "--workspace-manifest", str(self.manifest), *args],
            cwd=cwd or self.root,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=15,
        )
        self.assertEqual(short.returncode, EXIT_CODES[expected["status"]], short.stderr)
        self.assertEqual(json.loads(short.stdout), {**expected, "request_id": command})

    def need(self, condition, explanation):
        if condition:
            return
        if os.environ.get("QIMING_REQUIRE_NATIVE_TESTS") == "1":
            self.fail(explanation)
        self.skipTest(explanation)


class PythonProduct(Tools):
    def test_binary_free_instance_uses_its_python(self):
        seed = self.tmp / "binary-free-seed"
        shutil.copytree(SEED, seed, ignore=shutil.ignore_patterns("native-bin", "__pycache__", "*.pyc"))
        self.initialize(seed=seed)
        self.assertFalse((self.instance / BIN / NAMES[0]).exists())
        scope = self.invoke("scope_check", {"start_dir": str(self.root)})
        self.assertEqual(scope["result"]["workspace_id"], self.workspace)
        self.check_short("scope", expected=scope)
        hits = self.invoke("search", {"query": "中文交班"})
        self.assertEqual(hits["result"]["items"][0]["id"], "w-0001")
        self.check_short("search", "中文交班", expected=hits)
        self.assertEqual(self.invoke("version", {})["result"]["installed"]["workspace_id"], self.workspace)
        self.invoke("log_event", log_args())
        self.assertEqual([e["id"] for e in load(self.work)["events"]], ["shift-1"])
        unavailable = self.invoke("handoff_summary", {"member_id": "demo"}, status="error")
        self.assertEqual(unavailable["diagnostics"][0]["code"], "CAPABILITY_MISSING")
        self.check_short("handoff-summary", "demo", expected=unavailable)
        prior = (self.root / WORK).read_bytes()
        no_writer = self.invoke(
            "log_event", log_args("new"), flags=["--isolated-root", str(self.root)], status="error"
        )
        self.assertEqual(no_writer["diagnostics"][0]["code"], "CAPABILITY_MISSING")
        self.assertEqual((self.root / WORK).read_bytes(), prior)


# Private stand-in for the *launcher*, not the engine. It forwards identical input and
# argv to the real materialized executable. The fault case records only the child PID
# and exact durable-stage notification so the test kills only its own Rust child.
TRACER = """
import json, os, sys, tempfile
from pathlib import Path
data = sys.stdin.buffer.read()
operation = json.loads(data)['op']
row = {'name': Path(sys.argv[0]).name, 'op': operation, 'pid': os.getpid(), 'cwd': os.getcwd()}
with open(os.environ['QIMING_ACCEPT_TRACE'], 'a', encoding='utf-8') as trace:
    trace.write(json.dumps(row) + '\\n')
if os.environ.get('QIMING_ACCEPT_CHECKPOINT'):
    fd = os.open(os.environ['QIMING_ACCEPT_CHECKPOINT'], os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    os.dup2(fd, 2)
    os.close(fd)
with tempfile.TemporaryFile() as replay:
    replay.write(data)
    replay.seek(0)
    os.dup2(replay.fileno(), 0)
    real = Path(os.environ['QIMING_ACCEPT_REAL']) / Path(sys.argv[0]).name
    os.execv(str(real), [str(real), *sys.argv[1:]])
"""


class NativeProduct(Tools):
    def setUp(self):
        super().setUp()
        self.need(
            platform.system() == "Linux"
            and sys.implementation.name == "cpython"
            and (3, 11) <= sys.version_info[:2] <= (3, 14),
            "native parity suite requires Linux CPython 3.11–3.14",
        )
        self.need(
            all(os.access(SEED / BIN / name, os.X_OK) for name in NAMES),
            "build the native seed with python3 native/build.py",
        )
        self.initialize()
        resources = {row["path"]: row for row in load(self.instance / "instance.json")["resources"]}
        self.trace = self.tmp / "observed.jsonl"
        self.real = self.tmp / "real-bin"
        self.real.mkdir()
        for name in NAMES:
            binary = self.instance / BIN / name
            self.assertEqual(sha(binary), sha(SEED / BIN / name))
            self.assertEqual(resources[(BIN / name).as_posix()]["sha256"], sha(binary))
            self.assertTrue(os.access(binary, os.X_OK))
            shutil.copy2(binary, self.real / name)
        self.env.update(QIMING_ACCEPT_TRACE=str(self.trace), QIMING_ACCEPT_REAL=str(self.real))

    def trace_launches(self):
        for name in NAMES:
            executable = self.instance / BIN / name
            executable.write_text("#!" + sys.executable + "\n" + TRACER, encoding="utf-8")
            executable.chmod(0o700)

    def launches(self):
        if not self.trace.exists():
            return []
        return [json.loads(row) for row in self.trace.read_text(encoding="utf-8").splitlines()]

    def check_site(self, site=None):
        site = site or self.root / "site"
        site.mkdir(exist_ok=True)
        evidence = site / "验收.txt"
        evidence.write_text("已核对交付内容", encoding="utf-8")
        member = {
            "id": "demo",
            "name": "示例站",
            "type": "member",
            "scope": "workspace",
            "extensions": {
                "site_handoff": {
                    "source_root": str(site),
                    "orca_project_id": "site-project",
                    "orca_selector": "site-worktree",
                    "history_manifest": str(self.manifest),
                    "history_work": None,
                    "baseline": {"done": "核对报告", "next": "复核页面"},
                    "evidence": ["验收.txt"],
                    "evidence_sha256": {"验收.txt": sha(evidence)},
                }
            },
        }
        dump(self.root / ".qiming/members/demo.json", member)
        fake = self.tmp / "orca-fixture"
        fake.write_text(
            "#!" + sys.executable + "\n" + "import json, os, sys\n"
            "assert sys.argv[1:] == ['worktree','current','--environment','local','--json']\n"
            "print(json.dumps({'ok':True, 'result':{'worktree':{'path':os.getcwd(),'projectId':'site-project',"
            "'address':{'worktree':'site-worktree','environment':'local'}}}}))\n",
            encoding="utf-8",
        )
        fake.chmod(0o700)
        self.env["ORCA_CLI_COMMAND"] = str(fake)
        return site, evidence

    def test_public_read_operations_from_initialized_instance(self):
        self.trace_launches()
        scope = self.invoke("scope_check", {"start_dir": str(self.root)})
        self.assertTrue(scope["result"]["active"])
        self.assertEqual(scope["result"]["workspace_id"], self.workspace)
        self.check_short("scope", "--start-dir", str(self.root), expected=scope)
        hits = self.invoke("search", {"query": "中文交班"}, request_file=True)
        self.assertEqual([hit["id"] for hit in hits["result"]["items"]], ["w-0001"])
        self.check_short("search", "中文交班", expected=hits)
        envelope = self.invoke("version", {})
        version = envelope["result"]
        installed = load(self.instance / "instance.json")
        self.assertEqual(version["installed"]["version"], installed["seed_version"])
        self.assertEqual(version["installed"]["instance_id"], installed["instance_id"])
        self.check_short("version", expected=envelope)
        site, evidence = self.check_site()
        args = {"member_id": "demo"}
        envelope = self.invoke("handoff_summary", args, cwd=site)
        self.check_short("handoff-summary", "demo", expected=envelope, cwd=site)
        handoff = envelope["result"]
        self.assertEqual((handoff["done"], handoff["next"]), ("核对报告", "复核页面"))
        self.assertEqual(handoff["evidence"][0]["state"], "verified")
        evidence.write_bytes(b"edited")
        partial = self.invoke("handoff_summary", args, cwd=site, status="partial")
        self.assertEqual(partial["result"]["evidence"][0]["state"], "changed")
        mismatch = self.invoke("handoff_summary", args, status="conflict")
        self.assertEqual(mismatch["diagnostics"][0]["code"], "SCOPE_MISMATCH")
        for op in ("scope_check", "search", "handoff_summary"):
            self.assertIn(("qiming-scope", op), [(r["name"], r["op"]) for r in self.launches()])

    def test_scope_boundary_and_documented_python_fallback(self):
        self.trace_launches()
        nested = self.root / "separate"
        (nested / ".git").mkdir(parents=True)
        for start, state in [(self.tmp, "outside"), (nested, "nested-project")]:
            result = self.invoke("scope_check", {"start_dir": str(start)})["result"]
            self.assertEqual((result["active"], result["status"]), (False, state))
        missing = self.root / "not-created"
        args = {"start_dir": str(missing)}
        native = subprocess.run(
            [str(self.real / NAMES[0]), "--stdin"],
            input=message(self.root, "scope_check", args),
            cwd=self.root,
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(json.loads(native.stdout)["diagnostics"][0]["code"], "UNSUPPORTED_INPUT")
        result = self.invoke("scope_check", args)["result"]
        self.assertEqual((result["active"], result["workspace_id"]), (True, self.workspace))
        self.assertEqual(len(self.launches()), 3)
        self.assertFalse(missing.exists())

    def test_search_respects_the_running_python_unicode_version(self):
        self.trace_launches()
        # Unicode 16 introduced A7CB as the uppercase counterpart of 0264.
        # Earlier runtimes leave A7CB unchanged; the result must follow the host.
        capital, lower = "\ua7cb", "\u0264"
        member = {"id": "unicode-case", "name": capital, "type": "member", "scope": "workspace"}
        dump(self.root / ".qiming/members/unicode.json", member)
        reply = self.invoke("search", {"query": lower})
        self.check_short("search", lower, expected=reply)
        expected_ids = ["unicode-case"] if capital.casefold() == lower else []
        self.assertEqual([item["id"] for item in reply["result"]["items"]], expected_ids)
        native_calls = [r for r in self.launches() if r["name"] == NAMES[0] and r["op"] == "search"]
        self.assertEqual(len(native_calls), 2 if sys.version_info.minor == 14 else 0)

    def test_isolated_writer_readback_conflict_and_retry(self):
        self.trace_launches()
        args = log_args()
        initial = self.work.read_bytes()
        flags = ["--isolated-root", str(self.root)]
        denied = self.invoke("log_event", args, flags=flags, status="conflict")
        self.assertEqual(denied["diagnostics"][0]["code"], "SCOPE_MISMATCH")
        self.assertEqual(self.work.read_bytes(), initial)
        dump(
            self.root / ".qiming-write-fixture.json",
            {"protocol": "qiming.write-fixture/1", "workspace_id": self.workspace},
        )
        first = self.invoke("log_event", args, flags=flags)
        self.assertTrue(Path(first["result"]["journal_ref"]).is_file())
        changed = self.work.read_bytes()
        self.assertNotEqual(initial, changed)
        repeat = self.invoke("log_event", args, flags=flags)
        self.assertTrue(repeat["result"]["already_recorded"])
        wrong = self.invoke(
            "log_event",
            {**args, "event": {**args["event"], "summary": "不同交班"}},
            flags=flags,
            status="conflict",
        )
        self.assertEqual(wrong["diagnostics"][0]["code"], "WRITE_CONFLICT")
        self.assertEqual(self.work.read_bytes(), changed)
        self.assertEqual(load(self.work)["events"], [args["event"]])
        self.assertEqual([r["name"] for r in self.launches()], [NAMES[1]] * 4)

    def test_structured_handoff_save_and_readback(self):
        self.trace_launches()
        site, evidence = self.check_site(self.root)
        dump(
            site / ".qiming-write-fixture.json",
            {"protocol": "qiming.write-fixture/1", "workspace_id": self.workspace},
        )
        work_ref = {**REF, "path": ".qiming/work/handoff-demo.json"}
        work = site / work_ref["path"]
        dump(work, {"id": "handoff-demo", "type": "work", "members": ["demo"], "handoffs": []})
        args = {
            "work_ref": work_ref,
            "member_id": "demo",
            "id": "handoff-1",
            "done": "核对原件",
            "next": "复检样例",
            "evidence": [evidence.name],
        }
        before = work.read_bytes()
        refused = self.invoke("handoff_save", args, status="error")
        self.assertEqual(refused["diagnostics"][0]["code"], "INVALID_INPUT")
        self.assertEqual(work.read_bytes(), before)
        flags = ["--isolated-root", str(site)]
        self.invoke("handoff_save", args, flags=flags)
        self.assertTrue(self.invoke("handoff_save", args, flags=flags)["result"]["already_recorded"])
        recovered = self.invoke("handoff_summary", {"member_id": "demo"})["result"]
        self.assertEqual(
            (recovered["basis"], recovered["handoff_id"], recovered["done"], recovered["next"]),
            ("handoff", "handoff-1", "核对原件", "复检样例"),
        )
        self.assertEqual(recovered["evidence"][0]["actual_sha256"], sha(evidence))
        self.assertEqual(recovered["evidence"][0]["state"], "verified")
        self.assertEqual(
            [(r["name"], r["op"]) for r in self.launches()],
            [(NAMES[1], "handoff_save"), (NAMES[1], "handoff_save"), (NAMES[0], "handoff_summary")],
        )

    def test_killed_native_writer_recovers_via_the_instance_entry(self):
        fault = REPO / "native/target/fault-test/release/qiming-write"
        self.need(fault.is_file(), "build test-only writer with python3 native/build.py --fault-test")
        normal = self.tmp / "ordinary-writer"
        shutil.copy2(self.real / NAMES[1], normal)
        self.assertNotEqual(sha(normal), sha(fault))
        self.trace_launches()
        dump(
            self.root / ".qiming-write-fixture.json",
            {"protocol": "qiming.write-fixture/1", "workspace_id": self.workspace},
        )
        flags = ["--isolated-root", str(self.root)]
        for phase in ("prepared", "replaced"):
            with self.subTest(phase=phase):
                key = "crash-" + phase
                args = log_args(key)
                checkpoint = self.tmp / phase
                shutil.copy2(fault, self.real / NAMES[1])
                prior = self.work.read_bytes()
                with subprocess.Popen(
                    [sys.executable, "-B", str(self.cli), *flags, "--stdin"],
                    cwd=self.root,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env={**self.env, "QIMING_TEST_PAUSE": phase, "QIMING_ACCEPT_CHECKPOINT": str(checkpoint)},
                    start_new_session=True,
                ) as driver:
                    try:
                        driver.stdin.write(message(self.root, "log_event", args))
                        driver.stdin.close()
                        driver.stdin = None
                        deadline = time.monotonic() + 12
                        while not (
                            checkpoint.exists()
                            and checkpoint.read_bytes() == f"QIMING_TEST_PAUSE={phase}\n".encode()
                        ):
                            if driver.poll() is not None or time.monotonic() >= deadline:
                                self.fail(f"no {phase} checkpoint through ordinary CLI")
                            time.sleep(0.02)
                        target = self.launches()[-1]
                        self.assertEqual((target["name"], target["op"]), ("qiming-write", "log_event"))
                        self.assertEqual(os.getpgid(target["pid"]), driver.pid)
                        self.assertEqual(self.work.read_bytes() == prior, phase == "prepared")
                        os.kill(target["pid"], signal.SIGKILL)
                        stdout, _ = driver.communicate(timeout=15)
                        response = json.loads(stdout)
                        self.assertEqual(driver.returncode, EXIT_CODES["partial"])
                        self.assertEqual(response["diagnostics"][0]["code"], "RECOVERY_REQUIRED")
                        # A Python write fallback here would hide the interrupted commit.
                        if phase == "prepared":
                            self.assertEqual(self.work.read_bytes(), prior)
                    finally:
                        if driver.poll() is None:
                            os.killpg(driver.pid, signal.SIGKILL)
                            driver.wait()
                shutil.copy2(normal, self.real / NAMES[1])
                locator = {"mode": "inspect", "event_id": key, "work_ref": REF}
                checked = self.invoke("reconcile", locator, flags=flags)["result"]
                self.assertEqual(checked["targets"], ["old" if phase == "prepared" else "desired"])
                locator = {"mode": "resume", "journal_ref": checked["journal_ref"], "work_ref": REF}
                self.invoke("reconcile", locator, flags=flags)
                self.assertTrue(self.invoke("reconcile", locator, flags=flags)["result"]["already_completed"])
                self.assertTrue(self.invoke("log_event", args, flags=flags)["result"]["already_recorded"])
                events = [e["id"] for e in load(self.work)["events"]]
                self.assertEqual(events.count(key), 1)
        self.assertEqual(events, ["crash-prepared", "crash-replaced"])

    def test_upgrade_from_actual_previous_product_keeps_identity_and_history(self):
        # Read the historical public seed from local Git objects, never from the network.
        supplied = os.environ.get("QIMING_PREVIOUS_SEED")
        if supplied:
            old_seed = Path(supplied).resolve(strict=True)
        else:
            self.need(shutil.which("git"), "supply QIMING_PREVIOUS_SEED for an export without Git")
            archive = subprocess.run(
                ["git", "archive", BASELINE, "skills/qiming"], cwd=REPO, capture_output=True, check=False
            )
            self.need(archive.returncode == 0, f"provide Git object {BASELINE} or QIMING_PREVIOUS_SEED")
            historical = self.tmp / "history-source"
            historical.mkdir()
            with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as old:
                for entry in old.getmembers():
                    if entry.isfile():
                        dest = historical / entry.name
                        self.assertTrue(dest.resolve().is_relative_to(historical))
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(old.extractfile(entry).read())
            old_seed = historical / "skills/qiming"
        self.assertEqual(
            sha(old_seed / PY_ENTRY), "9ea59e72f124c095f8f6445e97ea3e65901913435ae7587c4b26a69e34b18c6b"
        )
        self.root = self.tmp / "previous-project"
        self.root.mkdir()
        self.initialize(seed=old_seed)
        instance_id = load(self.instance / "instance.json")["instance_id"]
        self.assertFalse((self.instance / BIN / NAMES[0]).exists())
        self.invoke("log_event", log_args("old-event"))
        local_rule = self.instance / "references/manage.md"
        local_rule.write_bytes(local_rule.read_bytes() + b"\nlocal rule from previous installation\n")
        kept = {
            path: path.read_bytes() for path in (self.work, local_rule, self.root / ".qiming/profile.json")
        }
        candidate = SEED / PY_ENTRY
        # A candidate can read the old site's identity before its instance files change.
        old_scope = self.invoke("scope_check", {"start_dir": "."}, cli=self.cli)
        self.assertEqual(old_scope["result"]["workspace_id"], self.workspace)
        self.cli = candidate
        self.check_short("scope", expected=old_scope)
        preview = self.invoke("upgrade_preview", {"seed_dir": str(SEED)}, cli=candidate)["result"]
        upgraded = self.invoke(
            "upgrade",
            {"preview": preview, "plan_id": preview["plan_id"]},
            cli=candidate,
            status="ok_with_warnings",
        )
        self.assertIn(
            {"path": "references/manage.md", "state": "local_modified"}, upgraded["result"]["preserved"]
        )
        self.assertEqual(self.workspace, load(self.manifest)["workspace_id"])
        self.assertEqual(instance_id, load(self.instance / "instance.json")["instance_id"])
        self.cli = self.instance / PY_ENTRY
        self.check_short("scope", expected=old_scope)
        for path, original in kept.items():
            self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.invoke("search", {"query": "交班已核对"})["result"]["items"][0]["id"], "w-0001")
        for name in NAMES:
            self.assertEqual(sha(self.instance / BIN / name), sha(SEED / BIN / name))
            self.assertTrue(os.access(self.instance / BIN / name, os.X_OK))


if __name__ == "__main__":
    unittest.main()
