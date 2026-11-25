import json

from server.events import EventLog
from server.metrics import percentile, summarize


def test_percentile_basics():
    assert percentile([], 50) == 0.0
    assert percentile([5], 95) == 5.0
    vals = [10, 20, 30, 40]
    assert percentile(vals, 0) == 10.0
    assert percentile(vals, 100) == 40.0
    assert percentile(vals, 50) == 25.0


def test_eventlog_writes_valid_jsonl(tmp_path):
    log = EventLog(tmp_path / "s.jsonl")
    log.log("barge_in", latency_ms=12)
    log.log("transcript_final", text="acha acha", chars=100)
    lines = (tmp_path / "s.jsonl").read_text().splitlines()
    assert len(lines) == 2
    recs = [json.loads(l) for l in lines]
    assert recs[0]["type"] == "barge_in" and recs[0]["latency_ms"] == 12
    assert "ts" in recs[0]


def test_eventlog_stringifies_bad_fields(tmp_path):
    log = EventLog(tmp_path / "s.jsonl")
    log.log("x", payload={"weird": True})  # dict must not crash the writer
    rec = json.loads((tmp_path / "s.jsonl").read_text())
    assert isinstance(rec["payload"], str)


def test_summarize_computes_the_readme_numbers(tmp_path):
    log = EventLog(tmp_path / "s.jsonl")
    for ms in (10, 20, 300, 22):
        log.log("barge_in", latency_ms=ms)
    log.log("backchannel", sound="acha")
    log.log("backchannel", sound="haan")
    log.log("handoff", trigger="frustration")
    log.log("turn_latency", latency_ms=800)
    s = summarize(log.read_all())
    assert s["barge_in"]["n"] == 4
    assert s["barge_in"]["p50_ms"] == 21.0  # sorted: 10,20,22,300 -> p50=21
    assert s["barge_in"]["p95_ms"] > 200
    assert s["backchannels"]["n"] == 2
    assert s["handoffs"]["triggers"]["frustration"] == 1
    assert s["counts"].get("transcript_final", 0) == 0  # none logged in this fixture
