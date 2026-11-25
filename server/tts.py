"""edge-tts streaming (free, Microsoft voices). Chunks arrive in order so
the browser can queue-play them, and the generator can be cancelled
mid-word — which is exactly what barge-in does to it.

Voice is auto-selected by script: Devanagari replies get the Hindi voice,
Latin-script replies keep the Indian-English voice."""
import edge_tts
from .config import settings

VOICE_DEVANAGARI = "hi-IN-MadhurNeural"


def pick_voice(text: str) -> str:
    if any("\u0900" <= ch <= "\u097F" for ch in text):
        return VOICE_DEVANAGARI
    return settings.tts_voice


async def stream(text: str, voice: str | None = None):
    com = edge_tts.Communicate(text, voice or pick_voice(text))
    async for chunk in com.stream():
        if chunk["type"] == "audio":
            yield chunk["data"]


async def synth(text: str, voice: str | None = None) -> bytes:
    out = bytearray()
    async for chunk in stream(text, voice):
        out.extend(chunk)
    return bytes(out)
