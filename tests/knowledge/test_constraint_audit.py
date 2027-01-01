"""Rules audit must surface evidence without changing project state."""
import json
from pathlib import Path
from tests.foundation.test_init_flow import request


def test_lean_context_preserves_custom_text_and_navigation(tmp_path):
    user_text = "# User material\nKeep the evidence.\n"
    (tmp_path / "AGENTS.md").write_text(user_text, encoding="utf-8")
    assert request(tmp_path, "init", {"root": str(tmp_path), "hosts": "codex"})["status"] == "ok"
    entry = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    local = (tmp_path / ".qiming/qiming-user/SKILL.md").read_text(encoding="utf-8")
    assert entry.startswith(user_text)
    assert ".qiming/START.md" in entry and ".qiming/conventions.md" in entry
    # On a fresh project, reduce the duplicated generated startup text.
    assert len(entry.encode()) + len(local.encode()) < 3600
    assert "每次新会话开始实际工作前" not in entry
    assert "不是付费订阅" in local


def test_constraint_audit_is_read_only_and_detects_redundant_lines(tmp_path):
    assert request(tmp_path, "init", {"root": str(tmp_path), "hosts": "codex"})["status"] == "ok"
    startup = tmp_path / ".qiming/startup.md"
    conventions = tmp_path / ".qiming/conventions.md"
    startup.write_text("用人民币元。\n", encoding="utf-8")
    conventions.write_text("# 约定\n- 用人民币元。\n- 先复用代码。\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in (startup, conventions)}
    rules = [
        {"id":"temp","kind":"temporary","scope":"task-1","key":"color","value":"blue","expires_at":"2026-12-30"},
        {"id":"a","kind":"preference","scope":"project","key":"color","value":"blue"},
        {"id":"b","kind":"preference","scope":"project","key":"color","value":"red"},
        {"id":"hard","kind":"hard","scope":"project","key":"permission","value":"read-only","expires_at":"2026-12-30"},
    ]
    out = request(tmp_path, "audit_constraints", {"rules":rules,"as_of":"2026-12-31"})
    assert out["status"] == "ok", out
    result = out["result"]
    assert result["exact_duplicates"][0]["locations"] == ["startup.md:1", "conventions.md:2"]
    assert result["expired_temporary"] == ["temp"]
    assert result["conflicting_keys"] == [{"scope":"project","key":"color","ids":["a","b"]}]
    assert result["review_hard"] == ["hard"]
    assert out["changed"] == []
    assert all(p.read_bytes() == raw for p,raw in before.items())
