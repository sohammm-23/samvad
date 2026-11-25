"""Escalation Sentinel + Handoff Packet — the Bolna wedge.

Watches transcripts for three trigger families (explicit ask > frustration
> confidence drop) and, on fire, produces a structured context bundle a
human agent can absorb in ~10 seconds instead of replaying the call.
"""
from dataclasses import dataclass, field
from .lexicons import ESCALATION_ASK_WORDS, FRUSTRATION_WORDS, INTENT_WORDS


def detect_intent(text: str) -> str:
    """Deterministic: first match wins in INTENT_WORDS priority order —
    never depend on set iteration order."""
    toks = set(text.lower().replace("?", " ").replace(".", " ").replace(",", " ").split())
    for intent in INTENT_WORDS:
        if intent in toks:
            return intent
    return "general"


@dataclass
class HandoffPacket:
    trigger: str
    confidence: float
    transcript: list
    intent: str = "general"
    emotion_timeline: list = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "trigger": self.trigger,
            "confidence": round(self.confidence, 3),
            "intent": self.intent,
            "transcript": self.transcript,
            "emotion_timeline": self.emotion_timeline,
            "summary": self.summary,
            "transfer_mode": "warm",
        }


def _mk_summary(transcript: list, intent: str) -> str:
    """v1 heuristic summary — last 2 user turns. The LLM-written summary is
    a backlog item."""
    user_lines = [t.get("text") or t.get("content", "") for t in transcript
                  if t.get("role") == "user"]
    tail = " ".join(user_lines[-2:]) if user_lines else "no user speech captured"
    return f"Caller is discussing: {intent}. Recent: {tail[-200:]}"


class EscalationSentinel:
    def check(self, text: str, llm_confidence: float | None = None):
        """Return a trigger name or None. Priority: explicit ask first — a
        caller who asks for a human should never be argued with."""
        toks = text.lower().replace("?", " ").replace(".", " ").replace(",", " ").split()
        toks = {t.strip("!.,?") for t in toks if t}
        if toks & ESCALATION_ASK_WORDS:
            return "explicit_ask"
        if toks & FRUSTRATION_WORDS:
            return "frustration"
        if llm_confidence is not None and llm_confidence < 0.35:
            return "low_confidence"
        return None

    def build_packet(self, trigger: str, transcript: list,
                     llm_confidence: float | None = None) -> dict:
        last_user = next((t.get("text") or t.get("content", "") for t in reversed(transcript)
                          if t.get("role") == "user"), "")
        packet = HandoffPacket(
            trigger=trigger,
            confidence=0.0 if trigger == "explicit_ask" else (llm_confidence or 0.3),
            transcript=list(transcript),
            intent=detect_intent(last_user),
            summary=_mk_summary(transcript, detect_intent(last_user)),
        )
        return packet.to_dict()
