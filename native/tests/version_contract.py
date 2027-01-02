"""Offline CLI identity and disposable installer transactions. Pass the native executable."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def native(binary, folder):
    version = (ROOT / "VERSION").read_text().strip()

    def read(*args, request=None):
        result = subprocess.run([binary, *args], cwd=folder, capture_output=True, check=True,
                                input=None if request is None else json.dumps(request).encode())
        return result.stdout

    assert read("--version").decode().strip() == "qiming-native " + version
    local = json.loads(read("version"))["result"]
    assert local["native_version"] == local["package"]["version"] == version
    assert local["installed"] is None and local["workspace_status"] == "not_selected"
    assert local["package"]["release_channel"] == ("preview" if "-" in version.split("+")[0] else "stable")
    read("init", "--root", str(folder), "--entry", "none")
    manifest = folder / ".qiming/workspace.json"
    seed = manifest.parent / "qiming-user"
    instance = seed / "instance.json"
    meta = json.loads(instance.read_bytes())
    assert meta["seed_origin"]["version"] == meta["seed_version"] == version
    assert json.loads((seed / "assets/contracts/version.json").read_bytes()) == local["package"]
    files = {row["path"]: (seed / row["path"]).read_bytes().decode()
             for row in meta["resources"] if row["path"].startswith(("references/", "assets/"))}
    digest = sha256(json.dumps(files, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())
    assert digest.hexdigest() == meta["seed_package_sha256"]
    for value, status in [(version, "matched"), ("0.1.0-dev", "workspace_older_than_binary"),
                          ("9999.0.0", "workspace_newer_than_binary"), ("legacy", "unknown")]:
        meta["seed_version"] = value
        instance.write_bytes(json.dumps(meta).encode())
        snapshot = instance.read_bytes()
        for args, request in [(("version", "--workspace-manifest", str(manifest)), None),
                              (("--stdin",), dict(protocol="qiming.tool/1", request_id="v", op="version",
                                                  args={}, workspace_manifest=str(manifest)))]:
            result = json.loads(read(*args, request=request))["result"]
            assert result["native_version"] == result["package"]["version"] == version
            assert result["installed"]["version"] == value and result["workspace_status"] == status
            assert instance.read_bytes() == snapshot
    print("PASS native version, seed identity, digest, manifest drift and read-only protocol")


def installers(folder):
    shell = shutil.which("sh")
    if os.name == "nt":
        bundled = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/sh.exe"
        shell = str(bundled) if bundled.is_file() else None
    if shell is None:
        if os.name != "nt":
            raise RuntimeError("sh required")
        print("SKIP installer checks on Windows without Git Bash")
        return
    for name in ("install.sh", "install-release.sh"):
        (folder / name).write_bytes((ROOT / "scripts" / name).read_bytes().replace(b"\r\n", b"\n"))
    tools, assets, prefix = folder / "tools", folder / "assets", folder / "local prefix"
    for path in (tools, assets):
        path.mkdir()
    binary, docs = prefix / "bin/qiming", prefix / "share/qiming/NOTICES.txt"
    saved = prefix / "bin/.qiming-rollback"
    updater = prefix / "share/qiming/install.sh"
    helper = assets / "install.sh"
    src = assets / "qiming-linux-x86_64"
    notices = assets / "qiming-NOTICES.txt"

    def script(path, body):
        path.write_bytes(("#!/bin/sh\nset -eu\n" + body + "\n").encode())
        path.chmod(0o755)

    # Deterministic platform and release transport, including in Git Bash.
    script(tools / "uname", 'if test "$1" = -s; then echo Linux; else echo x86_64; fi')
    script(tools / "getconf", "echo 'glibc 2.36'")
    script(tools / "curl", 'while test "$#" -gt 3; do shift; done\n'
           'echo "$1" >> requests\ncp "assets/$(basename "$3")" "$3"')

    def fixture(version, broken=False):
        code = 'case "$0" in */bin/qiming) exit 9;; esac\n' if broken else ""
        script(src, code + f"echo 'qiming-native {version}'")
        notices.write_bytes(f"notice {version}\n".encode())
        helper.write_bytes((folder / "install-release.sh").read_bytes() + f"# {version}\n".encode())
        for item in (src, notices, helper):
            digest = sha256(item.read_bytes()).hexdigest()
            Path(str(item) + ".sha256").write_bytes(f"{digest}  {item.name}\n".encode())

    def snapshot():
        return tuple(x.read_bytes() if x.is_file() else None for x in (binary, docs, updater))

    def run(*args, ok=True, tag="", local=False, installed=False):
        before = snapshot()
        env = dict(os.environ, QIMING_RELEASE_TAG=tag)
        wrapper = 'PATH="$PWD/tools:$PATH"; export PATH; QIMING_PREFIX="$PWD/local prefix"; export QIMING_PREFIX; '
        if installed:
            wrapper += 'exec sh "$QIMING_PREFIX/share/qiming/install.sh" --prefix "$QIMING_PREFIX" "$@"'
        elif local:
            wrapper += 'exec sh install.sh "$@" "$QIMING_PREFIX"'
        else:
            wrapper += 'exec sh install-release.sh "$@"'
        r = subprocess.run([shell, "-c", wrapper, "test", *args], cwd=folder, capture_output=True,
                           env=env, timeout=30)
        assert (r.returncode == 0) == ok, (args, r.stdout, r.stderr)
        if not ok:
            assert snapshot() == before, (args, r.stderr)
        assert not (prefix / "bin/.qiming-install").exists()
        return snapshot()

    fixture("1.9.0")
    first = run()
    assert first == (src.read_bytes(), notices.read_bytes(), helper.read_bytes())
    run("--rollback", ok=False)
    fixture("1.10.0-rc.2")
    run(ok=False)  # default stable channel must reject a prerelease
    run(ok=False, tag="v1.10.0")
    second = run(tag="v1.10.0-rc.2")
    assert second == (src.read_bytes(), notices.read_bytes(), helper.read_bytes())
    fixture("1.10.0-rc.10")
    third = run("--local-assets", "assets")
    assert third == (src.read_bytes(), notices.read_bytes(), helper.read_bytes())
    assert run("--local-assets", "assets") == third
    for bad in ("1.9.9", "1.10.0-rc.3", "1.10.0-rc.10+other", "1.10.0-rc.01",
                "01.11.0", "2.0", "2.0.0-", "2.0.0+", "unknown"):
        fixture(bad)
        run("--local-assets", "assets", ok=False)
    fixture("1.10.0", broken=True)
    run("--local-assets", "assets", ok=False)
    assert run("--rollback") == second
    run("--rollback", ok=False)
    fixture("1.10.0")
    src.write_bytes(src.read_bytes() + b"\n")
    run("--local-assets", "assets", ok=False)
    fixture("1.10.0")
    final = run("--local-assets", "assets")
    assert final == (src.read_bytes(), notices.read_bytes(), helper.read_bytes())
    history = (saved / "NOTICES.txt").read_bytes()
    (saved / "NOTICES.txt").write_bytes(b"edited")
    run("--rollback", ok=False)
    (saved / "NOTICES.txt").write_bytes(history)
    fixture("2.0.0")
    helper.write_bytes(b"incomplete")
    run("--local-assets", "assets", ok=False)
    fixture("2.0.0")
    binary.write_bytes(b"#!/bin/sh\necho 'qiming-native legacy'\n")
    run("--local-assets", "assets", ok=False)
    binary.write_bytes(final[0])
    assert run("assets/" + src.name, local=True)[0] == src.read_bytes()
    fixture("1.11.0")
    run("assets/" + src.name, local=True, ok=False)
    assert run("--rollback", local=True) == final
    assert os.access(updater, os.X_OK)
    if os.name != "nt":
        assert updater.stat().st_mode & 0o777 == 0o755
    fixture("2.0.1")
    helper.unlink()  # explicit updates must work without downloading an installer
    requests = folder / "requests"
    requests.write_bytes(b"")
    run("--version", "2.0.1-rc.1", installed=True, ok=False)
    assert requests.read_bytes() == b""
    assert run("--version", "2.0.1", installed=True) == (src.read_bytes(), notices.read_bytes(), final[2])
    base = "https://github.com/cat9999aaa/qiming-skill/releases/download/v2.0.1/"
    assert requests.read_text().splitlines() == [base + item.name + suffix
                                               for item in (src, notices) for suffix in ("", ".sha256")]
    assert run("--rollback", installed=True) == final
    print("PASS isolated upgrade, version guards, post-install failure recovery, verified binary and notices rollback")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        native(Path(sys.argv[1]).resolve(strict=True), Path(work))
    with tempfile.TemporaryDirectory() as work:
        installers(Path(work))
