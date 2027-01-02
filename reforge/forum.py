"""Auto-collect JSONL from a host. Only projected data reaches the shared board.

python -m reforge.forum BOARD --private LOCAL < events.jsonl
Choose separate directories outside version control. LOCAL must be on local
storage, with access restricted to the operator. No network client or commands.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

TOPICS = ("traces", "failures", "candidates", "comparisons")


def _encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _store(folder, data):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.resolve() != folder:
        raise ValueError("redirected topic directory")
    dest = folder / (hashlib.sha256(data).hexdigest() + ".json")
    tmp = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    try:
        with tmp:
            tmp.write(data)
        os.replace(tmp.name, dest)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return dest


def _metrics(row):
    result = {}
    for key in ("passed", "total", "elapsed_ns", "bytes"):
        value = row.get(key)
        if type(value) is int and 0 <= value < 2**63:
            result[key] = value
    for key in ("policy_sha256", "cases_sha256"):
        value = row.get(key)
        if isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value):
            result[key] = value
    return result


def _trace(row):
    result = {}
    for key in ("id", "task"):
        value = row.get(key)
        if isinstance(value, str) and value:
            result[key + "_ref"] = hashlib.sha256(value.encode()).hexdigest()
    code = row.get("exitCode")
    if type(code) is int and -(2**31) <= code < 2**32:
        result["exitCode"] = code
    if "error" in row and row["error"] is not None:
        result["error"] = bool(row["error"])
    if row.get("feedback") in ("adopt", "edit", "reject", "abandon"):
        result["feedback"] = row["feedback"]
    ratio = row.get("diff_ratio")
    if type(ratio) in (int, float) and 0 <= ratio <= 1:
        result["diff_ratio"] = ratio
    return result


def record(root, topic, payload):
    """Publish one anonymous, content-addressed summary, returning its path."""
    if topic not in TOPICS or not isinstance(payload, dict):
        raise ValueError("expected a known topic and a JSON object")
    if topic in ("traces", "failures"):
        result = _trace(payload)
    else:
        result = _metrics(payload)
        if topic == "candidates" and "weights" in payload:
            weights = payload["weights"]
            if not (isinstance(weights, list) and len(weights) <= 32 and
                    all(type(w) is int and -32768 <= w <= 32767 for w in weights)):
                raise ValueError("expected at most 32 signed 16-bit weights")
            result["weights"] = weights
        if topic == "comparisons":
            for key in ("baseline", "candidate"):
                if isinstance(payload.get(key), dict):
                    result[key] = _metrics(payload[key])
            if type(payload.get("promotable")) is bool:
                result["promotable"] = payload["promotable"]
    return _store(Path(root).resolve() / topic, _encode(result))



def findings(rows):
    """Aggregate observable failures by step across tasks, not by retry count.

    Only an independent recheck of the same task, tool, step and acceptance
    contract can clear the incident. A later failure reopens it.
    """
    active, found, verified = {}, {}, set()
    for r in rows:
        key = tuple(r.get(k) for k in ("tool", "step", "criterion", "task"))
        if not all(isinstance(v, str) and v.strip() for v in key):
            continue
        code = r.get("exitCode")
        failed = (type(code) is int and code != 0) or bool(r.get("error"))
        correction = (r.get("feedback") in ("edit", "reject") and
                      r.get("cause") in ("wrong_link", "missed_link", "tool_error") and
                      "predicted" in r and "corrected" in r and
                      r["predicted"] != r["corrected"])
        if failed or correction:
            reason = r.get("cause") if correction else r.get("fingerprint") or str(code)
            if not isinstance(reason, str):
                continue
            group = key[:3] + (reason,)
            found.setdefault(group, set()).add(key[3])
            active.setdefault(key, set()).add(group)
            verified.discard((key, group))
        elif (r.get("independent") is True and r.get("passed") is True and
              r.get("evidence") and type(code) is int and code == 0):
            verified.update((key, g) for g in active.pop(key, ()))
    for group, tasks in found.items():
        fixed = sum(g == group for _, g in verified)
        yield {"fingerprint": hashlib.sha256(_encode(group)).hexdigest(),
               "affected": len(tasks), "verified": fixed, "open": len(tasks)-fixed,
               "recurring": len(tasks) > 1}


def collect(board, private, lines):
    """Keep original JSON lines locally and mirror allowlisted fields only."""
    board, private = Path(board).resolve(), Path(private).resolve()
    if board.is_relative_to(private) or private.is_relative_to(board):
        raise ValueError("the board and archive must be separate")
    if private.anchor.startswith("\\\\"):
        raise ValueError("choose local storage for the raw archive")
    sequence = []
    for number, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw.decode("utf-8"))
            if not isinstance(row, dict):
                raise ValueError
            _encode(row)  # reject non-finite numbers and invalid Unicode
        except ValueError:
            raise ValueError(f"invalid JSON event at line {number}") from None
        sequence.append(_store(private / "events", raw).stem)
        record(board, "traces", row)
        trace = _trace(row)
        if (trace.get("exitCode") or trace.get("error") or
                trace.get("feedback") in ("reject", "abandon")):
            record(board, "failures", row)
    if sequence:
        # Group within this ordered batch. Keep the record pointers locally.
        events = (json.loads((private / "events" / (k + ".json")).read_bytes())
                  for k in sequence)
        for item in findings(events):
            _store(board / "failures", _encode(item))
        # Preserve order and multiplicity even without host timestamps.
        _store(private / "streams", _encode(sequence))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path, help="local or mounted forum directory")
    parser.add_argument("--private", type=Path, required=True, help="local raw archive")
    args = parser.parse_args()
    try:
        collect(args.board, args.private, sys.stdin.buffer)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
