#!/usr/bin/env python3
"""Print the README numbers from a session's JSONL event log.

Usage: python -m scripts.report logs/session_XXXX.jsonl
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server.metrics import summarize  # noqa: E402


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    path = Path(sys.argv[1])
    records = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    s = summarize(records)
    print(f"events: {s['events_total']}")
    print(f"counts: {s['counts']}")
    b = s["barge_in"]
    print(f"barge-in: n={b['n']}  p50={b['p50_ms']}ms  p95={b['p95_ms']}ms")
    t = s["turn_latency_ms"]
    print(f"turn latency: n={t['n']}  p50={t['p50']}ms  p95={t['p95']}ms")
    print(f"backchannels: {s['backchannels']}")
    print(f"handoffs: {s['handoffs']}")


if __name__ == "__main__":
    main()
