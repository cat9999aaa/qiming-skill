#!/usr/bin/env python3
"""Qiming's public protocol and convenience commands."""
import sys


def _common_scope(argv):
    # Only recognize complete unambiguous invocations. argparse owns all other
    # forms, including help, abbreviated flags, duplicate flags and diagnostics.
    if len(argv) == 2 and argv[0] == "--workspace-manifest":
        manifest, start = argv[1], "."
    elif len(argv) == 4 and argv[::2] == ["--workspace-manifest", "--start-dir"]:
        manifest, start = argv[1], argv[3]
    elif len(argv) == 4 and argv[::2] == ["--start-dir", "--workspace-manifest"]:
        start, manifest = argv[1], argv[3]
    else:
        return None
    if manifest.startswith("-") or start.startswith("-"):
        return None
    return {"protocol": "qiming.tool/1", "request_id": "scope", "op": "scope_check",
            "workspace_manifest": manifest, "args": {"start_dir": start}}


def _reference_dispatch(request):
    from qiming_core.reference_cli import _python_dispatch
    return _python_dispatch(request)


def _main():
    if sys.argv[1:2] == ["scope"]:
        request = _common_scope(sys.argv[2:])
        if request is not None:
            from qiming_transport import short_scope
            return short_scope(request, _reference_dispatch)
    import json
    prefetched = None
    request = None
    if (len(sys.argv) == 5 and sys.argv[1] == "search" and sys.argv[3] == "--workspace-manifest"
          and not sys.argv[2].startswith("-") and not sys.argv[4].startswith("-")):
        request = {"protocol": "qiming.tool/1", "request_id": "search", "op": "search",
                   "workspace_manifest": sys.argv[4], "args": {"query": sys.argv[2]}}
        raw = json.dumps(request)
    elif sys.argv[1:] == ["--stdin"]:
        try:
            raw = sys.stdin.read()
            request = json.loads(raw)
        except (OSError, ValueError):
            request = None
            raw = ""
        prefetched = (raw, request)
    if isinstance(request, dict) and request.get("op") in ("scope_check", "search"):
        from qiming_transport import scope_reply, EXIT_CODES
        if request["op"] == "scope_check":
            reply = scope_reply(request, raw)
            if reply is None:
                reply = _reference_dispatch(request)
        else:
            from qiming_core.native import route
            reply = route(request, raw, python_dispatch=_reference_dispatch)
        sys.stdout.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n")
        return EXIT_CODES[reply["status"]]
    from qiming_core.reference_cli import main
    return main(prefetched)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(_main())
else:
    # Load the original Python API into this public module's namespace so its
    # registered handlers continue to see the caller's monkeypatches.
    import os
    from importlib.machinery import SourceFileLoader
    implementation = os.path.join(os.path.dirname(__file__), "qiming_core", "reference_cli.py")
    exec(SourceFileLoader(__name__, implementation).get_code(__name__), globals())
