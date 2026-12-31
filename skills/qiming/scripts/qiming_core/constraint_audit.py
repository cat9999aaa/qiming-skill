"""Inspect explicit constraints and exact text duplication, without modifying rules."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import json
import re

from .codec import load_record
from .validate import _control_path
from .startup import _regular


def audit_constraints(manifest_path: Path, rules: list | None = None, as_of: str | None = None) -> dict:
    manifest, _ = load_record(manifest_path, "json")
    if manifest.get("protocol") != "qiming.workspace/1" or manifest.get("state") != "ready":
        raise ValueError("A ready Qiming workspace is required")
    control = manifest_path.parent
    today = date.fromisoformat(as_of) if as_of else datetime.now(timezone.utc).date()
    sources, lines = [], defaultdict(list)
    for name in (manifest.get("startup_context", "startup.md"), manifest.get("conventions", "conventions.md")):
        path = _control_path(control, name)
        raw = _regular(path)
        if raw is None:
            continue
        sources.append({"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
        fence = False
        for n, line in enumerate(raw.decode("utf-8").splitlines(), 1):
            line = line.strip()
            if line.startswith(("\x60\x60\x60", "~~~")):
                fence = not fence
                continue
            if fence or not line or line.startswith(("#", "<!--", "|")):
                continue
            normalized = re.sub(r"^(?:[-*+] |\d+[.)] )", "", line)
            normalized = " ".join(normalized.split())
            if normalized:
                lines[normalized].append(f"{name}:{n}")
    if rules is None:
        registry = _control_path(control, "constraints.json")
        raw = _regular(registry)
        rules = json.loads(raw) if raw is not None else []
    if not isinstance(rules, list):
        raise ValueError("constraints must be a list")
    ids, groups, expired, hard_review, missing_evidence = set(), defaultdict(list), [], [], []
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("constraint must be an object")
        rid, kind, scope, key = (rule.get(k) for k in ("id", "kind", "scope", "key"))
        if not all(isinstance(x, str) and x.strip() for x in (rid, kind, scope, key)) or rid in ids:
            raise ValueError("each constraint needs a unique ID, kind, scope and key")
        ids.add(rid)
        if kind not in ("hard", "preference", "temporary", "hypothesis") or "value" not in rule:
            raise ValueError("unknown constraint kind or missing value")
        if rule.get("status", "active") != "active":
            continue
        expiry = rule.get("expires_at")
        if expiry is not None and date.fromisoformat(expiry) < today:
            if kind == "temporary":
                expired.append(rid)
                continue
            if kind == "hard":
                hard_review.append(rid)
        if kind != "hard" and not rule.get("evidence_ref"):
            missing_evidence.append(rid)
        groups[(scope, key)].append((rid, json.dumps(rule["value"], ensure_ascii=False, sort_keys=True)))
    conflicts, redundant = [], []
    for (scope, key), group in groups.items():
        if len({value for _, value in group}) > 1:
            conflicts.append({"scope":scope, "key":key, "ids":[rid for rid,_ in group]})
        if len(group) > len({value for _,value in group}):
            redundant.append({"scope":scope, "key":key, "ids":[rid for rid,_ in group]})
    result = {
        "as_of": today.isoformat(), "sources": sources,
        "exact_duplicates": [{"locations": locs} for locs in lines.values() if len(locs)>1],
        "expired_temporary": expired, "review_hard": hard_review,
        "conflicting_keys": conflicts, "redundant_keys": redundant, "missing_evidence": missing_evidence,
        "coverage": "exact-line and structured-key checks only; semantic conflicts and utility require empirical assessment",
    }
    return {"status":"ok", "result":result, "diagnostics":[], "changed":[]}
