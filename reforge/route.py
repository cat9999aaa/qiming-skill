"""Recommend a different already-configured model only for repeated no-progress reasoning errors."""
import argparse
import json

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
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("events")
    p.add_argument("models", nargs="+")
    p.add_argument("--threshold",type=int,default=2)
    args=p.parse_args()
    with open(args.events,encoding="utf8") as f:
        print(json.dumps({"next_model":next_model(json.load(f),args.models,args.threshold)},ensure_ascii=False))
