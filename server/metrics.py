"""Aggregates the JSONL event log into the README numbers."""
import statistics
from collections import Counter


def percentile(values: list, p: float) -> float:
    if not values:
        return 0.0
    vals = sorted(values)
    if len(vals) == 1:
        return float(vals[0])
    k = (len(vals) - 1) * p / 100.0
    f, c = int(k), min(int(k) + 1, len(vals) - 1)
    return float(vals[f] + (vals[c] - vals[f]) * (k - f))


def summarize(records: list) -> dict:
    counts = Counter(r.get("type") for r in records)
    barge = [r["latency_ms"] for r in records
             if r.get("type") == "barge_in" and r.get("latency_ms") is not None]
    turns = [r["latency_ms"] for r in records
             if r.get("type") == "turn_latency" and r.get("latency_ms") is not None]
    sounds = [r.get("sound") for r in records if r.get("type") == "backchannel"]
    handoffs = [r for r in records if r.get("type") == "handoff"]
    accepted = [r for r in records if r.get("type") == "handoff_accepted" and r.get("wait_ms") is not None]
    return {
        "events_total": len(records),
        "counts": dict(counts),
        "barge_in": {
            "n": len(barge),
            "p50_ms": round(percentile(barge, 50), 1),
            "p95_ms": round(percentile(barge, 95), 1),
        },
        "turn_latency_ms": {
            "n": len(turns),
            "p50": round(percentile(turns, 50), 1),
            "p95": round(percentile(turns, 95), 1),
        },
        "backchannels": {"n": len(sounds), "distinct": len(set(sounds))},
        "handoffs": {"n": len(handoffs),
                     "triggers": Counter(h.get("trigger") for h in handoffs)},
        "takeover": {
            "accepted": len(accepted),
            "wait_p50_ms": round(percentile([a["wait_ms"] for a in accepted], 50), 1),
            "human_turns": counts.get("human_turn", 0),
            "handbacks": counts.get("handback", 0),
        },
    }
