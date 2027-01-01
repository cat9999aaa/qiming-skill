"""Recommend a different already-configured model only for repeated no-progress reasoning errors."""
import json
if __package__:
    from .cli_help import select, parser
else:
    from cli_help import select, parser

def next_model(events, available, threshold=2):
    """Events are ordered; error classification comes from actual trusted observations."""
    if threshold < 2 or not events:
        return None
    last = events[-1]
    if not all(last.get(k) for k in ("task", "model", "fingerprint")):
        return None
    if last.get("kind") != "reasoning_error" or last.get("progress") is not False:
        return None
    key = tuple(last[k] for k in ("task", "model", "fingerprint"))
    count = 0
    for e in reversed(events):
        if (tuple(e.get(k) for k in ("task", "model", "fingerprint")) != key or
                e.get("kind") != "reasoning_error" or e.get("progress") is not False):
            break
        count += 1
    return next((m for m in available if m != last["model"]), None) if count >= threshold else None

if __name__ == "__main__":
    argv, t = select()
    p = parser(t, "route")
    p.add_argument("events",help=t("events"))
    p.add_argument("models", nargs="+",help=t("models"))
    p.add_argument("--threshold",type=int,default=2,help=t("threshold"))
    args=p.parse_args(argv)
    with open(args.events,encoding="utf8") as f:
        print(json.dumps({"next_model":next_model(json.load(f),args.models,args.threshold)},ensure_ascii=False))
