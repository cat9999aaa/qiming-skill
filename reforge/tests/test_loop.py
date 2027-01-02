"""Local host invariants with synthetic callbacks only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from unittest.mock import patch

import pytest

from reforge import loop
from reforge.callbacks import Client


A = Client("codex", "west", "model-x", "standard")
B = Client("opencode")
C = Client("orca")


@pytest.fixture
def host(tmp_path):
    exe = tmp_path / "test-bin"
    exe.write_bytes(b"test")
    with closing(loop.Host(exe, "one", tmp_path / "store")) as obj:
        yield obj


def tool(uid, **details):
    return dict(turn_id="t", call_id=uid, kind="tool", step="fetch", **details)


def upgrade(host):
    with host.db:
        host.db.execute("BEGIN IMMEDIATE")
        sha = host.store([0, 1], {"missed_reply": 1.0}, "test")
        host.switch(sha, "won")
        return sha


def test_scope_binding_and_integrity(host):
    a = host.event(A, tool("a"))
    sha = upgrade(host)
    assert host.event(A, tool("b"))["pack"] == a["pack"]
    b = host.event(B, dict(sessionID="t", messageID="a", kind="feedback", feedback="edit"))
    assert b["pack"] == sha != a["pack"]
    with closing(loop.Host(host.exe, "other", host.home)) as other:
        with pytest.raises(ValueError):
            other.load(sha)
    with host.db:
        host.db.execute("UPDATE packs SET body=? WHERE hash=?", (b"{}", sha))
    with pytest.raises(ValueError, match="damaged"):
        host.event(B, dict(sessionID="t", messageID="b", kind="feedback", feedback="edit"))
    fallback = host.event(C, dict(taskId="t", eventId="a", kind="feedback", feedback="edit"))
    assert fallback["load"] == "fallback" and fallback["pack"] == a["pack"]
    assert host.status()["load_failures"] == 1
    with pytest.raises(ValueError):
        host.rollback()
    host.exe.write_bytes(b"other")
    with pytest.raises(ValueError):
        host.event(A, tool("new"))


def test_concurrent_callbacks(host):
    def send(_):
        with closing(loop.Host(host.exe, "one", host.home)) as h:
            return h.event(A, tool("unique"))
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(send, range(8)))
    assert sum(not r.get("duplicate") for r in rows) == 1
    assert host.status()["events"] == 1
    with pytest.raises(ValueError, match="conflict"):
        host.event(A, tool("unique", status=410))


def test_delivery_is_not_an_http_code(host):
    row = dict(turn_id="t", kind="delivery", status=200, action="publish", received=True,
               accepted=True, evidence="receipt", artifact="build", linked=False, indexed=False)
    assert host.event(A, dict(row, call_id="a"))["answer"]["gaps"] == ["linked", "indexed"]
    assert host.event(A, dict(row, call_id="b", linked=True, indexed=True)
                      )["answer"]["action"] == "delivered"
    assert host.event(A, tool("c", missing="mapping"))["answer"]["action"] == "missing_input"
    assert host.event(A, tool("d", status=403, authenticated=True, app_json=False,
                              transient=True))["answer"]["action"] == "inspect_response_source"
    assert host.event(A, tool("e", status=403))["answer"]["action"] == "review_access"


def test_measured_checkpoint_and_backoff(host):
    with patch.object(loop.time, "time", return_value=100):
        host.measured(A, tool("a"), lambda _: dict(exitCode=1, transient=True, checkpoint="part"))
        with pytest.raises(ValueError):
            host.measured(A, tool("b"), lambda _: pytest.fail())
        state = host.resume(A, "t", "fetch")
        assert state == dict(action="backoff", attempts=1, retry_at=102, checkpoint="part")
    with closing(loop.Host(host.exe, "one", host.home)) as resumed:
        with patch.object(loop.time, "time", return_value=102):
            def complete(checkpoint):
                assert checkpoint == "part"
                return dict(exitCode=0, evidence="output")
            resumed.measured(A, tool("b"), complete)
        with pytest.raises(ValueError):
            resumed.measured(A, tool("c"), lambda _: pytest.fail())
        assert resumed.resume(A, "t", "fetch")["action"] == "deduplicate"


def test_outbox_and_metadata(host):
    with patch.object(loop.forum, "record", side_effect=OSError):
        result = host.event(A, tool("x", status=500, headers="dropped", expected="dropped"))
        assert result["mirror_pending"]
    host.mirror()
    payload, = host.db.execute("SELECT payload FROM events").fetchone()
    assert b"dropped" not in payload
    assert json.loads(payload)["client"]["plan"] == "standard"
    assert all(b"standard" not in p.read_bytes() and b"model-x" not in p.read_bytes()
               for p in (host.home / "forum").glob("*/*.json"))
    assert len(list((host.home / "forum/failures").glob("*.json"))) == 1


def test_untrusted_labels_and_reserved_groups(host):
    def runner(exe, events, w):
        return [dict(id=e["id"], link="", action="record") for e in events], 1
    with patch("reforge.inbox.invoke", runner), patch("reforge.distill.invoke", runner):
        for i in range(loop.BATCH):
            ident = f"group{i}"
            host.event(A, dict(kind="input", turn_id=ident, call_id="input", subject=ident,
                               context=[], text=ident, source="judge", expected="", accepted=True))
            assert host.db.execute("SELECT count(*) FROM samples").fetchone()[0] == i
            result = host.verify(A, ident, "input", group=ident, expected="", evidence=ident)
        assert not result["promoted"]
        assert host.status()["rounds"] == {"rejected": 1}
        assert host.learn() is None
        with pytest.raises(ValueError):
            host.verify(A, ident, "input", group="wrong", expected="", evidence=ident)
        with pytest.raises(sqlite3.IntegrityError):
            host.event(A, dict(kind="input", turn_id="extra", call_id="input",
                               subject="extra", context=[], text="extra"))
            host.verify(A, "extra", "input", group="extra", expected="", evidence=ident)


def test_regression_pool_excludes_held_groups(host):
    def runner(exe, events, w):
        return [dict(id=e["id"], link="", action="record") for e in events], 1
    with patch("reforge.inbox.invoke", runner), patch("reforge.distill.invoke", runner):
        for i in range(loop.BATCH):
            name = f"case{i}"
            host.event(A, dict(kind="input", turn_id=name, call_id="m", subject=name,
                               context=[], text=name))
            host.verify(A, name, "m", group=name, expected="", evidence=name)
        dev = list(host.sql("SELECT sample FROM regression WHERE scope=?"))
        assert {json.loads(r[0])["group"] for r in dev} == {f"case{i}" for i in range(loop.BATCH//2)}
        assert host.regressions([1, 1, 1], [1, 1, 0, 1])["total"] == len(dev) + 2
