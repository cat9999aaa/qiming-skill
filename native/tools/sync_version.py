#!/usr/bin/env python3
"""Maintainer utility. Edit native/VERSION, run this once, or use --check for a read-only audit."""
import argparse
from pathlib import Path
import re

NATIVE = Path(__file__).resolve().parents[1]
NUMBER = r"(?:0|[1-9][0-9]*)"
IDENT = r"[0-9A-Za-z-]+"
VERSION = rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-({IDENT}(?:\.{IDENT})*))?(?:\+{IDENT}(?:\.{IDENT})*)?"
SITES = {
    "package.blood": ('    version: "', '"'),
    "src/main.blood": ('pub fn native_version() -> str { "', '" }'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report drift without writing")
    args = parser.parse_args()
    value = (NATIVE / "VERSION").read_text(encoding="ascii").removesuffix("\n")
    match = re.fullmatch(VERSION, value)
    if not match or any(re.fullmatch("0[0-9]+", item) for item in (match[1] or "").split(".")):
        parser.error("native/VERSION must contain exactly one valid SemVer without a v prefix")
    changes = {}
    for name, (prefix, suffix) in SITES.items():
        path = NATIVE / name
        # Preserve encoding and the checkout's existing line endings.
        text = path.read_bytes().decode("utf-8")
        pattern = re.escape(prefix) + r'[^"\r\n]*' + re.escape(suffix)
        updated, count = re.subn(r"^" + pattern + r"(?=\r?$)", prefix + value + suffix, text, flags=re.M)
        if count != 1:
            parser.error(f"expected exactly one version declaration in {name}")
        if updated != text:
            changes[path] = updated.encode("utf-8")
    if args.check and changes:
        parser.error("version drift in " + ", ".join(str(p.relative_to(NATIVE)) for p in changes))
    for path, data in changes.items():
        path.write_bytes(data)
    print(f"native {value} verified ({len(changes)} files updated)")


if __name__ == "__main__":
    main()
