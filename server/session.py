"""Per-connection rate limiter + frame helpers. Abuse of the single local
websocket should close the connection, not starve the event loop."""
import time
from array import array


class RateLimiter:
    def __init__(self, max_msgs: int = 300, window: float = 2.0):
        self.max_msgs = max_msgs
        self.window = window
        self._events: list[float] = []

    def allow(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        self._events = [t for t in self._events if now - t <= self.window]
        if len(self._events) >= self.max_msgs:
            return False
        self._events.append(now)
        return True


def rms_16(buf: bytes) -> float:
    """RMS of little-endian int16 PCM, normalized to [0, 1]."""
    n = len(buf) // 2
    if n == 0:
        return 0.0
    samples = array("h", buf[: n * 2])
    total = 0
    for v in samples:
        total += v * v
    return (total / n) ** 0.5 / 32768.0
