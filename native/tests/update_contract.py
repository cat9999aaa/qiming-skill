"""Black-box tests of the native task-boundary update protocol."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

exe = Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    cache = home / "updates.json"
    env = dict(os.environ, QIMING_UPDATE_HOME=str(home), QIMING_LANG="en",
               https_proxy="http://127.0.0.1:1", NO_PROXY="", no_proxy="")
    env.pop("QIMING_UPDATES", None)

    def run(*args, overrides=None, ok=True):
        result = subprocess.run([exe, *args], cwd=home.parent, env={**env, **(overrides or {})},
                                capture_output=True, timeout=15, encoding="utf8")
        assert (result.returncode == 0) == ok, (args, result)
        if ok:
            assert result.stderr == "", (args, result.stderr)
        return result.stdout.strip()

    def poll():
        return json.loads(run("updates", "poll"))["notice"]

    def set_result(tag, checked=None):
        data = json.loads(run("updates", "status"))
        data.update(checked=int(time.time()) if checked is None else checked, attempted=int(time.time()),
                    latest=tag, summary="[en] Local search improvements\n[ja] 検索の改善")
        cache.write_text(json.dumps(data), encoding="utf8")

    version = run("--version").split()[-1]
    assert not cache.exists()
    set_result("v" + version)
    assert not poll()
    set_result("v0.0.1")
    assert not poll()
    set_result("v99.0.0-rc.2")
    assert not poll()
    set_result("v99.0.0")
    # A normal pipe must neither print nor consume a notice.
    assert json.loads(run("version"))["result"]["native_version"] == version
    assert json.loads(run("updates", "status"))["shown"] == ""
    msg = poll()
    assert all(s in msg for s in (version, "v99.0.0", "Local search", "/releases/tag/v99.0.0", "qiming"))
    assert not poll()
    set_result("v99.0.1")
    assert not json.loads(run("updates", "poll", overrides={"QIMING_UPDATES": "off"}))["notice"]
    assert run("updates", "off") == "ok" and not poll()
    assert run("updates", "on") == "ok"
    assert run("updates", "later") == "ok" and not poll()
    assert run("updates", "on") == "ok"
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        observed = list(pool.map(lambda _: poll(), range(8)))
    assert sum(bool(m) for m in observed) == 1
    set_result("v99.0.2", 1)
    assert not poll()
    assert run("updates", "auto-off") == "ok"
    # This binary is run outside an enrolled install prefix.
    assert json.loads(run("updates", "status"))["automatic"] == ""
    assert run("updates", "refresh") == "offline"
    before = json.loads(run("updates", "status"))
    assert before["latest"] == "v99.0.2"
    assert not poll() and before == json.loads(run("updates", "status"))
    cache.write_text("{}", encoding="utf8")
    assert not poll()
    deadline = time.monotonic() + 10
    while True:
        state = json.loads(cache.read_bytes())
        if state.get("outcome") == "offline":
            break
        assert time.monotonic() < deadline, state
        time.sleep(.05)
    assert state["attempted"] > 0
    assert json.loads(run("version"))["status"] == "ok"
    cache.write_text("broken", encoding="utf8")
    assert json.loads(run("version"))["status"] == "ok"
    run("updates", "status", ok=False)
print("PASS native update cache, stable filtering, delivery once, pause, offline and detached refresh")
