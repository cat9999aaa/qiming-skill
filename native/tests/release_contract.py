#!/usr/bin/env python3
"""Offline release metadata contract. Uses a throwaway site and never publishes."""
import copy
import html
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

NATIVE = Path(__file__).resolve().parents[1]
GENERATOR = NATIVE / "scripts" / "release_notes.py"
SITE = NATIVE.parent / "site" / "build.py"
COMMIT = "0123456789abcdef" * 2 + "01234567"  # local fixture only


def rejected(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except (ValueError, FileNotFoundError):
        return
    raise AssertionError("invalid metadata was accepted")


def main(binary):
    version = (NATIVE / "VERSION").read_text(encoding="utf-8").strip()
    assert subprocess.check_output([binary, "--version"]).decode().strip() == f"qiming-native {version}"
    api = runpy.run_path(str(GENERATOR))
    render = api["render"]
    record = api["record"](version)
    checks = api["CHECKS"]
    rejected(render, version, record, "short")
    rejected(render, version, record, COMMIT, "v9.9.9")
    rejected(render, "1.0.0-rc.1", record, COMMIT, "v1.0.0-rc.1")
    rejected(render, version, record, COMMIT, checks=checks[:-1], run_id="700")
    rejected(render, version, record, COMMIT, run_id="700")
    rejected(api["record"], "../VERSION")
    rejected(api["record"], "999999.0.0")
    for key in ("summary", *api["FIELDS"]):
        incomplete = copy.deepcopy(record)
        del incomplete["ja"][key]
        rejected(render, version, incomplete, COMMIT)
    invalid = copy.deepcopy(record)
    invalid["en"]["summary"] = "line one\nsecond line"
    rejected(render, version, invalid, COMMIT)
    approved, verified = render("1.0.0", record, COMMIT, "v1.0.0", checks, "700")
    assert approved["channel"] == "stable" and approved["url"].endswith("/releases/tag/v1.0.0")
    assert "/actions/runs/700" in verified and all(name + "_contract.py" in verified for name in checks)
    assert render("1.0.0", record, COMMIT)[0]["channel"] == "preview"

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        subprocess.run([sys.executable, GENERATOR, "--commit", COMMIT, "--out", out], check=True)
        notes = out / "release-notes.json"
        data = json.loads(notes.read_bytes())
        body = (out / "release-notes.md").read_text(encoding="utf-8")
        assert data["version"] == version and data["channel"] == "preview"
        assert data["url"] == api["REPO"] + "/commit/" + COMMIT and data["commit"] == COMMIT
        assert "/actions/runs/" not in body and "/releases/tag/" not in body
        locales = ("zh-CN", "zh-TW", "en", "ja")
        assert body.splitlines()[:4] == [f"[{lang}] {record[lang]['summary']}" for lang in locales]
        site = out / "site"
        subprocess.run([sys.executable, SITE, "--out", site, "--release-notes", notes], check=True)
        for lang in locales:
            page = site / ("" if lang == "zh-CN" else lang) / "updates" / "index.html"
            rendered = page.read_text(encoding="utf-8")
            assert data["url"] in rendered and 'data-channel="preview"' in rendered
            assert set(data["locales"][lang]) == set(api["FIELDS"])
            for text in data["locales"][lang].values():
                assert text in body and html.escape(text) in rendered
    print("PASS release gate, local receipts, four-language GitHub and site notes")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
