"""Energy VAD (zero-dependency default) + 16-bit PCM utilities.

Silero VAD is a backlog item; this threshold VAD with hysteresis and an
adaptive noise floor is deliberately good enough for a v1 demo.
"""
import math


class EnergyVAD:
    def __init__(self, on_factor: float = 4.0, floor_alpha: float = 0.05,
                 min_floor: float = 0.004, abs_min: float = 0.015):
        self.on_factor = on_factor
        self.floor_alpha = floor_alpha
        self.min_floor = min_floor
        self.abs_min = abs_min
        self.floor = min_floor
        self.speaking = False

    def feed(self, rms: float) -> bool:
        # adapt the noise floor only while "silent", so sustained speech
        # can never drag the threshold up over itself
        if not self.speaking:
            self.floor += (rms - self.floor) * self.floor_alpha
            self.floor = max(self.floor, self.min_floor)
        thr_on = max(self.on_factor * self.floor, self.abs_min)
        if not self.speaking and rms > thr_on:
            self.speaking = True
        elif self.speaking and rms < thr_on * 0.5:
            self.speaking = False
        return self.speaking


def pcm_to_wav(pcm: bytes, rate: int = 16000, channels: int = 1,
               sampwidth: int = 2) -> bytes:
    import io
    import wave
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(sampwidth)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()
