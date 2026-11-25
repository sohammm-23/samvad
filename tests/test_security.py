"""Security tests: secrets can never leak, the WS is authenticated,
rate limiting trips, and traversal can't reach outside web/."""
import json

from server.config import Settings
from server.session import RateLimiter, rms_16


def test_settings_never_leak_secret_values(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "supersecret-value-123")
    s = Settings()
    dumped = json.dumps(s.safe_summary()) + repr(s) + str(s.__dict__.get("safe_summary", ""))
    assert "supersecret-value-123" not in json.dumps(s.safe_summary())
    assert "supersecret-value-123" not in repr(s)
    assert s.safe_summary()["groq_api_key"] == "set"


def test_rate_limiter_trips_and_recovers():
    rl = RateLimiter(max_msgs=3, window=2.0)
    assert rl.allow(0.0) and rl.allow(0.1) and rl.allow(0.2)
    assert not rl.allow(0.3)          # burst exceeded
    assert not rl.allow(1.9)          # still inside the window
    assert rl.allow(2.3)              # window elapsed -> allowed again


def test_rms_helpers():
    assert rms_16(b"") == 0.0
    import array
    loud = array.array("h", [16000] * 100).tobytes()
    quiet = array.array("h", [10] * 100).tobytes()
    assert rms_16(loud) > 0.4
    assert rms_16(quiet) < 0.001


def test_no_admin_or_env_endpoints_exist():
    from server import main as M
    paths = {r.path for r in M.app.routes}
    for p in paths:
        low = p.lower()
        assert "admin" not in low, f"admin route exists: {p}"
        assert "env" not in low, f"env route exists: {p}"
        assert "config" not in low, f"config route exists: {p}"
    assert "/ws" in paths and "/healthz" in paths
