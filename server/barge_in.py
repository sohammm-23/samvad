"""Two-stage barge-in: stopping is acoustic, deciding is semantic.

Stage 1 (BargeInJudge, ~300ms): energy/VAD frames only — kill TTS fast.
Stage 2 (classify_interrupt, post-stop): the interrupted utterance is
transcribed, then classified so the agent knows whether to stay silent,
respond to the new instruction, or resume where it was cut off.
"""
from .lexicons import HARD_STOP_WORDS, NOISE_WORDS, STOPWORDS


class BargeInJudge:
    """Stage 1 — acoustic trigger. Fires after N consecutive active frames
    (~250-300ms of real speech at 100ms frames) so coughs and chair creaks
    don't cut the agent off."""

    def __init__(self, frames_needed: int = 3):
        self.frames_needed = frames_needed
        self._count = 0

    def on_frame(self, active: bool) -> bool:
        self._count = self._count + 1 if active else 0
        return self._count >= self.frames_needed


def _tokens(text: str) -> list:
    out = []
    for tok in text.lower().split():
        tok = tok.strip("".join(STOPWORDS))
        if tok:
            out.append(tok)
    return out


def classify_interrupt(text: str) -> str:
    """Stage 2 — semantic verdict on the utterance that interrupted the agent.

    Returns one of:
      "hard_stop" — user demands silence ("arre ruk ruk") -> stay quiet
      "noise"     — backchannel noise ("hmm", "acha acha") -> resume remainder
      "redirect"  — new instruction ("ruk ruk, Delhi bhejo usko") -> respond
    """
    toks = _tokens(text)
    if not toks:
        return "noise"
    hard = [t for t in toks if t in HARD_STOP_WORDS]
    noise = [t for t in toks if t in NOISE_WORDS]
    content = [t for t in toks if t not in HARD_STOP_WORDS and t not in NOISE_WORDS]
    if content:  # there is a real instruction in there
        return "redirect"
    if hard:
        return "hard_stop"
    if noise:
        return "noise"
    return "redirect"


def estimate_remaining(text: str, bytes_sent: int, bytes_per_sec: int = 2000,
                       chars_per_sec: float = 14.0) -> str:
    """Rough recovery estimate: how much of the interrupted sentence the
    caller actually heard, based on audio bytes streamed so far."""
    spoken_chars = int(bytes_sent / max(bytes_per_sec, 1) * chars_per_sec)
    return text[min(spoken_chars, len(text)):].strip()
