"""Read-only analysis of explicitly classified workflow events."""
import json
if __package__:
    from .cli_help import select, parser
else:
    from cli_help import select, parser
import math
import re
from pathlib import Path

KINDS = {"workflow_approval", "required_control", "scope_change", "overdesign"}
IDENT = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")

def normalize(event):
    if not isinstance(event, dict):
        raise ValueError("event must be an object")
    clean = {key: event.get(key) for key in ("task", "scope", "kind")}
    if not all(isinstance(clean[key], str) and IDENT.fullmatch(clean[key]) for key in ("task", "scope")):
        raise ValueError("task and scope must be opaque identifiers")
    if clean["kind"] not in KINDS:
        raise ValueError("unknown event kind")
    minutes = event.get("minutes", 0)
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not math.isfinite(minutes) or minutes < 0:
        raise ValueError("invalid minutes")
    clean["minutes"] = minutes
    return clean

def analyze(events):
    seen = set()
    repeats, required, overdesign, minutes = 0, 0, 0, 0
    for raw in events:
        event = normalize(raw)
        key = (event["task"], event["scope"])
        kind = event["kind"]
        if kind == "required_control":
            required += 1
        elif kind == "scope_change":
            seen.discard(key)
        elif kind == "overdesign":
            overdesign += 1
        elif key in seen:
            repeats += 1
            minutes += event["minutes"]
        else:
            seen.add(key)
    return {"duplicate_workflow_requests": repeats, "required_controls": required, "overdesign_observations": overdesign, "avoidable_minutes_estimate": minutes, "decision": "review-only"}

def main():
    argv, t = select()
    p = parser(t, "audit")
    p.add_argument("events", type=Path, help=t("events"))
    args = p.parse_args(argv)
    with args.events.open(encoding="utf-8") as f:
        events = [json.loads(line) for line in f if line.strip()]
    print(json.dumps(analyze(events), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
