#!/usr/bin/env python3
"""Render a local, version-specific release record for the website and GitHub."""
import argparse
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/cat9999aaa/qiming-skill"
NUMBER = r"(?:0|[1-9][0-9]*)"
STABLE = rf"{NUMBER}\.{NUMBER}\.{NUMBER}"
FIELDS = ("added", "fixed", "compatibility", "migration", "upgrade", "rollback")
LABELS = {
    "zh-CN": ("新增", "修复", "兼容性", "迁移", "升级", "回退"),
    "zh-TW": ("新增", "修正", "相容性", "遷移", "升級", "回復舊版"),
    "en": ("Added", "Fixed", "Compatibility", "Migration", "Upgrade", "Rollback"),
    "ja": ("追加", "修正", "互換性", "移行", "更新", "旧版に戻す方法"),
}
CHECKS = ("host", "version", "index", "diagnostic", "update", "event", "trace", "release")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate release field")
    return obj


def record(version):
    if not re.fullmatch(rf"{STABLE}(?:-[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?", version):
        raise ValueError("invalid native version")
    path = ROOT / "releases" / f"{version}.json"
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def render(version, entries, commit, tag=None, checks=None, run_id=None):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("expected full source commit")
    if tag is not None and (not re.fullmatch(STABLE, version) or tag != "v" + version):
        raise ValueError("publishing requires an exact stable version tag")
    if set(entries) != set(LABELS):
        raise ValueError("four release locales required")
    channel = "stable" if tag else "preview"
    source = f"{REPO}/commit/{commit}"
    data = {"version": version, "channel": channel, "commit": commit,
            "url": f"{REPO}/releases/tag/{tag}" if tag else source, "locales": {}}
    lines = []
    for locale in LABELS:
        entry = entries[locale]
        if set(entry) != {*FIELDS, "summary"}:
            raise ValueError(f"incomplete release entry for {locale}")
        for value in entry.values():
            if not isinstance(value, str) or not value.strip() or value.strip() != value or value.splitlines() != [value]:
                raise ValueError(f"expected single-line text for {locale}")
        summary = entry["summary"]
        if len(summary) > 120 or re.search(r"[<>$|`]|--|https?://", summary):
            raise ValueError(f"expected a short, plain-language summary for {locale}")
        lines.append(f"[{locale}] {summary}")
        data["locales"][locale] = {key: entry[key] for key in FIELDS}
    lines += ["", f"## Qiming {version} · {channel}", "", f"[{commit}]({source})"]
    # Never report CI results from the version declaration. The job appends
    # each completed script to a new receipt only after its exit status is zero.
    if checks is not None or run_id is not None:
        if not run_id or not re.fullmatch(r"[1-9][0-9]*", run_id) or tuple(checks or ()) != CHECKS:
            raise ValueError("incomplete CI receipt")
        scripts = ", ".join(f"`{name}_contract.py`" for name in checks)
        lines += ["", f"[Linux x86_64 · Debian 12 · CI #{run_id}]({REPO}/actions/runs/{run_id})", "", scripts]
    for locale, labels in LABELS.items():
        lines += ["", f"### {locale}", ""]
        for label, field in zip(labels, FIELDS):
            lines.append(f"- **{label}**　{data['locales'][locale][field]}")
    return data, "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--tag", help="Only pass a stable tag in the verified publish job")
    parser.add_argument("--checks", type=Path)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    checks = args.checks.read_text(encoding="ascii").splitlines() if args.checks else None
    data, body = render(version, record(version), args.commit, args.tag, checks, args.run_id)
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "release-notes.json").write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())
    (args.out / "release-notes.md").write_bytes(body.encode())


if __name__ == "__main__":
    main()
