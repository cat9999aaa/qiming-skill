import json
from pathlib import Path

from tests.portability.test_hosts import _ready


NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
START = b"<!-- qiming:entry:start -->"
END = b"<!-- qiming:entry:end -->"


def set_policy(manifest, policy):
    value = json.loads(manifest.read_text(encoding="utf-8"))
    value.setdefault("extensions", {})["entry_policy"] = policy
    manifest.write_text(json.dumps(value), encoding="utf-8")


def state_path(manifest):
    return manifest.parent / "project-entrypoints.json"


def snapshot(manifest):
    root = manifest.parent.parent
    return {root / name: (root / name).read_bytes() for name in NAMES} | {
        state_path(manifest): state_path(manifest).read_bytes()
    }


def add_user_context(manifest):
    """Keep exact surrounding bytes; use CRLF and Unicode to catch rewriting."""
    root = manifest.parent.parent
    outside = {}
    for name in NAMES:
        path = root / name
        block = path.read_bytes().rstrip(b"\r\n").replace(b"\n", b"\r\n")
        prefix = f"# 用户规则 {name}\r\n前置原文。\r\n".encode()
        suffix = "\r\n\r\n尾部原文。\r\n".encode()
        path.write_bytes(prefix + block + suffix)
        outside[name] = prefix + suffix
    return outside


def test_entry_policy_retires_only_owned_regions_and_can_reenable(tmp_path):
    from qiming_core.host_binding import ensure_project_entrypoints
    from qiming_core.startup import startup_status

    manifest = _ready(tmp_path)
    root = manifest.parent.parent
    outside = add_user_context(manifest)

    set_policy(manifest, "agents")
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "ok", result
    assert result["result"]["entrypoints"] == ["AGENTS.md"]
    assert START in (root / "AGENTS.md").read_bytes()
    for name, host in (("CLAUDE.md", "claude"), ("GEMINI.md", "gemini")):
        assert (root / name).read_bytes() == outside[name]
        assert startup_status(manifest, host, name)["status"] == "manual-entry"
    assert set(json.loads(state_path(manifest).read_text())["blocks"]) == {"AGENTS.md"}
    assert ensure_project_entrypoints(manifest)["changed"] == []

    set_policy(manifest, "none")
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "ok", result
    assert result["result"]["context_coverage"]["generated_context"] == "not_configured"
    assert json.loads(state_path(manifest).read_text())["blocks"] == {}
    for name in NAMES:
        assert (root / name).read_bytes() == outside[name]
    assert ensure_project_entrypoints(manifest)["changed"] == []

    (manifest.parent / "startup.md").write_text("新的项目摘要。\n", encoding="utf-8")
    set_policy(manifest, "all")
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "ok", result
    assert set(json.loads(state_path(manifest).read_text())["blocks"]) == set(NAMES)
    for name in NAMES:
        content = (root / name).read_bytes()
        assert content.startswith(outside[name])
        assert content.count(START) == content.count(END) == 1
    assert "新的项目摘要。".encode() in (root / "AGENTS.md").read_bytes()
    assert ensure_project_entrypoints(manifest)["changed"] == []


def test_edited_disabled_region_conflicts_atomically_and_keeps_ownership(tmp_path):
    from qiming_core.host_binding import ensure_project_entrypoints

    manifest = _ready(tmp_path)
    root = manifest.parent.parent
    target = root / "CLAUDE.md"
    original = target.read_bytes()
    target.write_bytes(original.replace(END, "用户在生成区内修改。\n".encode() + END))
    set_policy(manifest, "agents")
    (manifest.parent / "startup.md").write_text("也不要部分刷新AGENTS。\n", encoding="utf-8")
    before = snapshot(manifest)
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "conflict", result
    assert result["changed"] == []
    assert snapshot(manifest) == before
    assert "CLAUDE.md" in json.loads(state_path(manifest).read_text())["blocks"]

    target.write_bytes(original)
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "ok", result
    assert START not in target.read_bytes()
    assert "CLAUDE.md" not in json.loads(state_path(manifest).read_text())["blocks"]


def test_legacy_lost_ownership_reports_disabled_stale_entry_without_touching_it(tmp_path):
    from qiming_core.host_binding import ensure_project_entrypoints
    from qiming_core.startup import startup_status

    manifest = _ready(tmp_path)
    root = manifest.parent.parent
    # Reproduce a previous refresh which discarded a disabled block's hash.
    stored = json.loads(state_path(manifest).read_text())
    stored["blocks"] = {"AGENTS.md": stored["blocks"]["AGENTS.md"]}
    state_path(manifest).write_text(json.dumps(stored), encoding="utf-8")
    set_policy(manifest, "agents")
    before = snapshot(manifest)

    status = startup_status(manifest, "claude", "CLAUDE.md")
    assert status["status"] == "incomplete", status
    assert status["reason"] == "disabled-entry-still-present"
    from qiming_core.host_binding import binding_status
    assert binding_status(manifest, "claude")["reason"] == "disabled-entry-still-present"
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "conflict", result
    assert result["changed"] == []
    assert snapshot(manifest) == before
    # Unknown ownership must not be reconstructed by guessing or deleting.
    assert START in (root / "CLAUDE.md").read_bytes()


def test_retired_generated_bytes_are_reversible_via_existing_journal(tmp_path):
    from qiming_core.host_binding import ensure_project_entrypoints
    from qiming_core.transactions import reconcile

    manifest = _ready(tmp_path)
    add_user_context(manifest)
    before = snapshot(manifest)
    set_policy(manifest, "none")
    result = ensure_project_entrypoints(manifest)
    assert result["status"] == "ok", result
    for name in NAMES:
        assert START not in (manifest.parent.parent / name).read_bytes()
    journal = Path(result["result"]["journal_ref"])
    rolled = reconcile(manifest, journal, "rollback")
    assert rolled["status"] == "ok", rolled
    assert snapshot(manifest) == before


def test_policy_change_during_plan_cannot_cleanup_newly_enabled_entry(tmp_path, monkeypatch):
    from qiming_core import startup
    from qiming_core.transactions import apply_plan

    manifest = _ready(tmp_path)
    set_policy(manifest, "none")
    before = snapshot(manifest)

    def changed_before_apply(path, plan):
        set_policy(manifest, "all")
        return apply_plan(path, plan)

    monkeypatch.setattr(startup, "apply_plan", changed_before_apply)
    result = startup.ensure_startup(manifest)
    assert result["status"] == "conflict", result
    assert result["changed"] == []
    assert snapshot(manifest) == before


def test_binding_status_does_not_read_startup_twice(tmp_path, monkeypatch):
    from qiming_core import host_binding

    manifest = _ready(tmp_path)
    preview = host_binding.binding_preview(manifest, "codex", manifest.parent.parent)
    target = Path(preview["binding_path"])
    target.parent.mkdir(parents=True)
    target.symlink_to(preview["source_directory"], target_is_directory=True)
    real = host_binding.startup_status
    calls = []

    def observed(*args):
        calls.append(args)
        return real(*args)

    monkeypatch.setattr(host_binding, "startup_status", observed)
    assert host_binding.binding_status(manifest, "codex")["status"] == "bound"
    assert len(calls) == 1
