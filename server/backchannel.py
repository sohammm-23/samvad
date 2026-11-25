"""Backchannel engine — the "acha / haan / go on" layer that makes an agent
feel like it is listening rather than waiting its turn.

Rules enforced here:
- fire only on a mid-utterance pause (not on end-of-utterance silence)
- never overlap the user's words (fires while frames are inactive)
- budget per utterance (default 2) and never the same sound twice in a row
- only after enough speech has accumulated (not on a stray syllable)
"""
from . import lexicons
from .lexicons import SOUNDS_EN, SOUNDS_HI


def detect_language(text: str) -> str:
    toks = [t.strip("".join(lexicons.STOPWORDS)).lower() for t in text.split()]
    toks = [t for t in toks if t]
    if not toks:
        return "en"
    hits = sum(1 for t in toks if t in lexicons.HINGLISH_MARKERS)
    return "hi" if hits / len(toks) >= 0.2 else "en"


class BackchannelEngine:
    def __init__(self, pause_frames: int = 4, min_spoken_frames: int = 8,
                 max_per_utterance: int = 2):
        self.pause_frames = pause_frames
        self.min_spoken_frames = min_spoken_frames
        self.max_per_utterance = max_per_utterance
        self._pause = 0
        self._spoken = 0
        self._used = 0
        self._last = None
        self.user_lang = "en"

    def reset_utterance(self, transcript: str = ""):
        self._pause = 0
        self._spoken = 0
        self._used = 0
        if transcript:
            self.user_lang = detect_language(transcript)

    def on_frame(self, active: bool, spoken_frames: int):
        """Feed per-frame VAD state during user_speaking. Returns a sound to
        play, or None. This is the ONLY place backchannels are minted."""
        self._spoken = spoken_frames
        if active:
            self._pause = 0
            return None
        self._pause += 1
        if self._pause != self.pause_frames:
            return None
        if self._spoken < self.min_spoken_frames or self._used >= self.max_per_utterance:
            return None
        bank = SOUNDS_HI if self.user_lang == "hi" else SOUNDS_EN
        candidates = [s for s in bank if s != self._last]
        if not candidates:
            return None
        import random
        sound = random.choice(candidates)
        self._last = sound
        self._used += 1
        return sound
