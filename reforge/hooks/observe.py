"""Generic adapter: normalize one explicitly classified metadata event. No side effects."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit import normalize

def main():
    # This is NOT an approval hook and emits no allow/deny decision.
    try:
        event = normalize(json.load(sys.stdin))
    except (ValueError, TypeError):
        print("ignored invalid event", file=sys.stderr)
        return 0
    print(json.dumps(event, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
