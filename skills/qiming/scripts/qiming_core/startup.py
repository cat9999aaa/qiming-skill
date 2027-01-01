"""Render project-owned startup context and refresh only known generated regions."""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path

from .codec import load_record
from .discovery import project_root
from .plan import plan_changes
from .transactions import apply_plan
from .validate import _control_path


START = "<!-- qiming:entry:start -->"
END = "<!-- qiming:entry:end -->"
STATE = "project-entrypoints.json"
ENTRYPOINTS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")


def _context_coverage(configured: bool) -> dict[str, str]:
    """Rendering user-authored text does not validate its business meaning."""
    return {"generated_context": "current" if configured else "not_configured",
            "short_entry": "not_checked",
            "linked_records": "not_checked", "summary_accuracy": "not_checked"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _regular(path: Path) -> bytes | None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular local file: {path}")
    return path.read_bytes() if path.exists() else None


def _region(text: str) -> tuple[int, int] | None:
    if START not in text and END not in text:
        return None
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError("Project instructions have incomplete Qiming markers")
    return text.index(START), text.index(END) + len(END)


def _inputs(manifest_path: Path) -> tuple[dict, Path, bytes, dict[str, str], bytes]:
    manifest, manifest_raw = load_record(manifest_path, "json")
    if manifest.get("state") != "ready":
        raise ValueError("User instance is not ready")
    control = manifest_path.parent
    root = project_root(manifest_path, manifest)
    source = _control_path(control, str(manifest.get("startup_context", "startup.md")))
    raw = _regular(source)
    if raw is None:
        name = root.name.replace("\n", " ").replace("\r", " ")
        raw = f"项目：{name}。职责、关键偏好和长期约束从本项目实际资料确认后写在这里；当前目标与进展见短入口。\n".encode()
    local = raw.decode("utf-8").replace("\r\n", "\n")
    if START in local or END in local:
        raise ValueError("Startup source cannot contain generated-region markers")
    # Leave space for the governing rules and other project instructions.
    if len(raw) > 12000:
        raise ValueError("Startup summary exceeds 12000 bytes; keep detail in linked local records")
    relative = lambda p: (control.relative_to(root) / str(p)).as_posix()
    short = relative(manifest.get("workspace_entry", "START.md"))
    conventions = relative(manifest.get("conventions", "conventions.md"))
    skill = relative(manifest["instance"]["entry"])
    for item in (manifest.get("workspace_entry", "START.md"), manifest.get("conventions", "conventions.md"), manifest["instance"]["entry"]):
        _control_path(control, str(item))
    block = f"""{START}
## 启明项目入口

工作区 `{manifest['workspace_id']}`；权威清单 `{relative(manifest_path.name)}`。当前任务与状态见 `{short}`；需要约定或管理工具时按需读取 `{conventions}`、`{skill}`。普通问答直接回答，不扫描全库。项目及独立子项目的资料、身份和授权各自独立。

“会员”是持续维护的独立对象，不是付费订阅。工作状态、决策、实际验收和可复用成果留在对应记录；临时偏好不自动升级为永久约束。用项目原则、可测目标和最小实证决定取舍。未验证保持未验证，凭据只保存引用。

### 本项目关键上下文

来源：`{source.relative_to(root).as_posix()}`。在来源文件维护此摘要，再运行本实例的 `refresh_context` 刷新本区块；本区块之外的项目指令原样保留。

{local.rstrip()}
{END}"""
    blocks = {"AGENTS.md": block, "CLAUDE.md": f"{START}\n@AGENTS.md\n{END}", "GEMINI.md": f"{START}\n@./AGENTS.md\n{END}"}
    policy = manifest.get('extensions',{}).get('entry_policy','all')
    if policy not in {'all','agents','none'}:
        raise ValueError('entry_policy must be all, agents or none')
    blocks = blocks if policy=='all' else {'AGENTS.md':block} if policy=='agents' else {}
    return manifest, source, raw, blocks, manifest_raw


def _legacy_blocks(control: str) -> dict[str, str]:
    return {
        "AGENTS.md": f"""{START}
## 启明工作区入口

这里的“会员”指已接管并持续维护的项目、工具、账户等对象，不是付费订阅。遇到入会、项目或系统管理、工作接续、知识沉淀、恢复等请求，先读 `{control}/workspace.json` 和 `{control}/START.md`，再按任务需要读 `{control}/qiming-user/SKILL.md`、本地约定和目标记录。工作中形成并保留独立脚本、Skill、MCP 或自动化时，按本地规则登记其身份与验证状态。保留本文件原有规则；普通小任务无需加载全库。
{END}""",
        "CLAUDE.md": f"{START}\n@AGENTS.md\n{END}",
        "GEMINI.md": f"{START}\n@./AGENTS.md\n{END}",
    }


def _state(control: Path, workspace_id: str) -> dict:
    data = _regular(control / STATE)
    if data is None:
        return {}
    state = json.loads(data)
    if not isinstance(state, dict) or state.get("workspace_id") != workspace_id or not isinstance(state.get("blocks"), dict):
        raise ValueError("Project instruction ownership record is invalid")
    return state


def _has_entry_markers(path: Path) -> bool:
    # Disabled, unowned files are never followed through a symlink, changed or
    # parsed as instructions. Detect only residual Qiming markers in regular files.
    if path.is_symlink() or not path.is_file():
        return False
    raw = _regular(path)
    return raw is not None and (START.encode() in raw or END.encode() in raw)


def ensure_startup(manifest_path: Path) -> dict[str, object]:
    manifest_path = manifest_path.resolve()
    try:
        manifest, source, raw, blocks, manifest_raw = _inputs(manifest_path)
        control, root = manifest_path.parent, project_root(manifest_path, manifest)
        old_state = _state(control, manifest["workspace_id"])
        payloads: list[tuple[Path, bytes, bytes | None]] = []
        if not source.exists():
            payloads.append((source, raw, None))
        legacy = _legacy_blocks(control.relative_to(root).as_posix())
        for name, block in blocks.items():
            path = root / name
            original = _regular(path)
            existing = (original or b"").decode("utf-8")
            region = _region(existing)
            if region:
                before = existing[region[0]:region[1]].replace("\r\n", "\n")
                saved = old_state.get("blocks", {}).get(name)
                if before != block and _sha(before.encode()) != saved and before != legacy.get(name):
                    raise ValueError(f"Generated instructions were locally edited: {path}; preserve and reconcile them")
                desired = existing[:region[0]] + block + existing[region[1]:]
            else:
                desired = existing + ("\n\n" if existing else "") + block + "\n"
            if original != desired.encode():
                payloads.append((path, desired.encode(), original))
        # Retire only known root entrypoints whose previous generated region
        # is still owned by this workspace. Keep surrounding bytes and never
        # remove a user-owned instruction file. A lost ownership record (from
        # a previous version) or edit inside markers needs reconciliation.
        old_blocks = old_state.get("blocks", {})
        for name in ENTRYPOINTS:
            if name in blocks:
                continue
            path = root / name
            if name not in old_blocks:
                if _has_entry_markers(path):
                    raise ValueError(f"Disabled entry still contains an untracked Qiming region: {path}; preserve and reconcile it")
                continue
            original = _regular(path)
            if original is None:
                continue
            existing = original.decode("utf-8")
            region = _region(existing)
            if region is None:
                continue
            before = existing[region[0]:region[1]].replace("\r\n", "\n")
            if _sha(before.encode()) != old_blocks[name]:
                raise ValueError(f"Disabled generated instructions were locally edited: {path}; preserve and reconcile them")
            desired = existing[:region[0]] + existing[region[1]:]
            payloads.append((path, desired.encode(), original))
        state = {"protocol": "qiming.project-entrypoints/1", "workspace_id": manifest["workspace_id"], "source": str(source.relative_to(control)), "source_sha256": _sha(raw), "blocks": {name: _sha(block.encode()) for name, block in blocks.items()}}
        previous = _regular(control / STATE)
        if previous != _json(state):
            payloads.append((control / STATE, _json(state), previous))
        roots = []
        for alias, config in manifest.get("roots", {}).items():
            if isinstance(config, dict) and config.get("access") == "read-write":
                location = (control / str(config.get("location", ""))).resolve()
                if root.is_relative_to(location):
                    roots.append((len(location.parts), alias, location))
        if not roots:
            raise ValueError("Project instruction root is not writable")
        _, alias, registered_root = max(roots)
    except (OSError, ValueError, KeyError, UnicodeError) as error:
        return {"status": "conflict", "result": None, "diagnostics": [{"code": "WRITE_CONFLICT", "message": str(error), "locator": str(manifest_path)}], "changed": []}
    warnings = ([{'code':'STARTUP_BUDGET','message':'Startup summary exceeds the 3000-byte soft budget','hint':'Keep decisions and 3–5 current task links; move details into referenced records.'}] if len(raw)>3000 else [])
    if not payloads:
        return {"status": "ok_with_warnings" if warnings else "ok", "result": {"entrypoints": sorted(blocks), "context_coverage": _context_coverage(bool(blocks))}, "diagnostics": warnings, "changed": []}
    stage = control / ".host-entry-staging" / str(uuid.uuid4())
    stage.mkdir(parents=True, exist_ok=True)
    changes = []
    for path, data, previous in payloads:
        staged = stage / (_sha(data) + ".stage")
        staged.write_bytes(data)
        changes.append({"action": "create" if previous is None else "replace", "target": {"kind": "file", "root": alias, "path": str(path.relative_to(registered_root))}, "expected_sha256": None if previous is None else _sha(previous), "content_ref": str(staged.relative_to(control)), "desired_sha256": _sha(data)})
    profile = _control_path(control, str(manifest["profile"]))
    planned = plan_changes(manifest_path, changes, "refresh-project-startup", _sha(profile.read_bytes()))
    if planned["status"] != "ok":
        return planned
    # The selection of enabled/retired blocks came from this manifest.
    # Do not apply the plan if the user changed the policy after reading it.
    planned["result"]["guards"] = [{
        "target": {"kind": "file", "root": alias, "path": str(manifest_path.relative_to(registered_root))},
        "expected_sha256": _sha(manifest_raw),
    }]
    applied = apply_plan(manifest_path, planned["result"])
    if applied["status"] == "ok":
        applied["result"]["entrypoints"] = sorted(blocks)
        applied["result"]["context_coverage"] = _context_coverage(bool(blocks))
        if warnings:
            applied["status"] = "ok_with_warnings"
            applied["diagnostics"] = warnings
    from .staging import finish_stage
    return finish_stage(stage, applied)


def startup_status(manifest_path: Path, host: str, instruction_name: str) -> dict:
    try:
        manifest, source, raw, blocks, _ = _inputs(manifest_path)
        root = project_root(manifest_path, manifest)
        if instruction_name not in blocks:
            disabled = root / instruction_name
            if instruction_name in ENTRYPOINTS and _has_entry_markers(disabled):
                return {"status": "incomplete", "reason": "disabled-entry-still-present", "locator": str(disabled),
                        "hint": "Run refresh_context for an owned generated region; reconcile an edited or untracked region without removing user rules."}
            return {'status':'manual-entry','reason':'entry-file-disabled','hint':'Read the project START.md and instance SKILL.md explicitly; automatic startup is not configured for this host.'}
        override = root / "AGENTS.override.md"
        if host == "codex" and override.exists() and override.stat().st_size:
            return {"status": "incomplete", "reason": "project-instruction-shadowed", "locator": str(override)}
        state = _state(manifest_path.parent, manifest["workspace_id"])
        for name in {"AGENTS.md", instruction_name}:
            data = _regular(root / name)
            region = _region(data.decode()) if data is not None else None
            if region is None:
                return {"status": "incomplete", "reason": "project-instruction-missing"}
            current = data.decode()[region[0]:region[1]].replace("\r\n", "\n")
            if _sha(current.encode()) != state.get("blocks", {}).get(name):
                return {"status": "incomplete", "reason": "project-instruction-edited-or-untracked"}
            if current != blocks[name]:
                return {"status": "stale-context", "reason": "startup-context-changed"}
        if not source.is_file() or state.get("source_sha256") != _sha(raw):
            return {"status": "stale-context", "reason": "startup-context-changed"}
        return {"status": "ok", "context_coverage": _context_coverage(bool(blocks))}
    except (OSError, ValueError, KeyError, UnicodeError) as error:
        return {"status": "incomplete", "reason": "invalid-startup-context", "detail": str(error)}
