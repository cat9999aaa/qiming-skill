#!/usr/bin/env python3
"""Compare six read-only operations on an already-initialized project checkout.

Usage: python3 verify_existing_workspace.py /path/to/qiming /path/to/legacy/qiming.py /path/to/project
The runner emits no project names, filenames, contents, record IDs or answers.
It checks regular files below .qiming (not all files in the entire checkout).
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def verify(native: Path, legacy: Path, project: Path) -> None:
    project = project.resolve()
    ctl = project / ".qiming"
    manifest = ctl / "workspace.json"
    md = json.loads(manifest.read_text(encoding="utf-8"))
    profile = (ctl / md["profile"]).resolve()
    if not profile.is_relative_to(ctl):
        raise ValueError("Profile outside the control directory")
    collections = list(json.loads(profile.read_text(encoding="utf-8"))["collections"])
    def hashes():
        return {f.relative_to(ctl): hashlib.sha256(f.read_bytes()).digest()
                for f in ctl.rglob("*") if not f.is_symlink() and f.is_file()}

    env = {**os.environ, "PYTHONDONTWRITEBYTECODE":"1", "PATH":"/no-other-executables"}
    def run(command, data):
        p = subprocess.run([*command, "--stdin"], cwd=project, input=json.dumps(data), env=env,
                           text=True, capture_output=True, check=False, timeout=60)
        if not p.stdout:
            raise RuntimeError("No protocol response")
        return p.returncode, json.loads(p.stdout)

    before = hashes()
    passed = 0
    cases = [("inspect", {"start_dir": str(project)}), ("validate", {}),
             ("validate", {"include_references": True}), ("search", {"limit": 1}),
             ("search", {"collections": collections, "limit": 100, "query": "工作"}),
             ("audit_constraints", {"as_of": datetime.date.today().isoformat()})]
    try:
        for op, args in cases:
            data = {"protocol": "qiming.tool/1", "request_id":"on-device", "op":op,
                    "workspace_manifest":str(manifest), "args":args}
            expected = run([sys.executable, str(legacy.resolve())], data)
            actual = run([str(native.resolve())], data)
            if expected != actual:
                raise RuntimeError(f"{op}: exit code or protocol response differs")
            print(op, actual[1]["status"])
            passed += 1
    finally:
        if hashes() != before:
            raise RuntimeError("Project control files changed during read-only checks")
    print(f"{passed} semantic comparisons; {len(before)} control files unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("native", "legacy", "project"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.native, args.legacy, args.project)
