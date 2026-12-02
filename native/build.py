"""Build the optional Linux tools from this source checkout using their Cargo locks."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
TARGET = HERE / "target"
SEED_BIN = HERE.parent / "skills" / "qiming" / "scripts" / "native-bin"
PACKAGES = {"qiming-scope": "原型", "qiming-write": "写入原型"}


def build(name, offline, fault):
    target = TARGET / "fault-test" if fault else TARGET
    manifest = HERE / PACKAGES[name] / "Cargo.toml"
    command = [
        "cargo", "build", "--manifest-path", str(manifest), "--release", "--locked",
        "--no-default-features", "--bin", name, "--target-dir", str(target),
        "--message-format=json-render-diagnostics",
    ]
    if offline:
        command.append("--offline")
    if fault:
        command.extend(["--features", "fault-injection"])
    run = subprocess.run(command, cwd=HERE, check=True, stdout=subprocess.PIPE, text=True)
    for line in run.stdout.splitlines():
        artifact = json.loads(line)
        if (artifact.get("reason") == "compiler-artifact"
                and artifact["target"]["name"] == name
                and artifact.get("executable")):
            executable = Path(artifact["executable"]).resolve(strict=True)
            if ("fault-injection" in artifact["features"]) != fault or not executable.is_relative_to(target):
                raise RuntimeError(f"Unexpected Cargo artifact for {name}")
            return executable
    raise RuntimeError(f"Cargo returned no binary for {name}")


def install(source, dest):
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".qiming-", delete=False) as output:
        temporary = Path(output.name)
    try:
        shutil.copyfile(source, temporary)
        temporary.chmod(0o755)
        os.replace(temporary, dest)
    finally:
        temporary.unlink(missing_ok=True)


def report(path):
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    print(f"{checksum}  {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="use cached Cargo dependencies only")
    parser.add_argument("--fault-test", action="store_true",
                        help="build only the fault-injection test writer in a separate target directory")
    args = parser.parse_args()
    if not sys.platform.startswith("linux"):
        parser.error("the isolated writer requires Linux")
    if args.fault_test:
        report(build("qiming-write", args.offline, fault=True))
        return
    artifacts = {name: build(name, args.offline, fault=False) for name in PACKAGES}
    SEED_BIN.mkdir(parents=True, exist_ok=True)
    for name, artifact in artifacts.items():
        dest = SEED_BIN / name
        install(artifact, dest)
        report(dest)


if __name__ == "__main__":
    main()
