"""Annotate a host's live user turn locally. No global hooks, history or actions."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def annotate(exe, text, *, root=None, scope="", bindings=(), hold=None):
    """Call once at the host's existing dispatch point. Root comes from host state."""
    if not isinstance(text, str):
        raise TypeError("expected plain text")
    fallback = {"kind": "uncertain", "action": "review", "intents": [], "link": ""}
    hint = fallback
    try:
        event = dict(id="input", text=text, source="owner")
        if root is not None:
            event.update(target=root, context=[{"id": root, "subject": ""}])
        argv = [str(Path(exe).resolve(strict=True)), "reforge", "refine"]
        if root is None:
            argv.append("--text")
            data = text.encode()
        else:
            batch = {"events": [event], "scope": scope, "bindings": bindings}
            if hold is not None:
                batch["holds"] = [hold]
            data = json.dumps(batch, ensure_ascii=False).encode()
        process = subprocess.run(argv, input=data, capture_output=True, timeout=3, check=True)
        row = json.loads(process.stdout)
        if root is not None:
            row, = row
        actions = {"answer", "review", "record", "hold"}
        if (isinstance(row, dict) and row.get("id") == "input" and
                row.get("link") == (root or "") and row.get("action") in actions and
                isinstance(row.get("intents"), list) and
                all(isinstance(i, dict) and i.get("action") in actions for i in row["intents"])):
            hint = row
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass
    return {"text": text, "hint": hint, "available": hint is not fallback}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--root", help="optional active task set by the host")
    args = parser.parse_args()
    # Each JSON line is a string. Never accept source/authority in a message.
    for line in sys.stdin.buffer:
        try:
            output = annotate(args.exe, json.loads(line), root=args.root)
        except (TypeError, ValueError):
            output = {"error": "expected a JSON string", "available": False}
        print(json.dumps(output), flush=True)


if __name__ == "__main__":
    main()
