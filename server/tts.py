"""edge-tts streaming (free, Microsoft voices). Chunks arrive in order so
the browser can queue-play them, and the generator can be cancelled
mid-word — which is exactly what barge-in does to it.

One consistent persona voice (hi-IN-MadhurNeural) reads both Latin-script
Hinglish and Devanagari Hindi — voice consistency matters more to a caller
than per-sentence accent purity."""
import edge_tts
from .config import settings


async def stream(text: str, voice: str | None = None):
    com = edge_tts.Communicate(text, voice or settings.tts_voice)
    async for chunk in com.stream():
        if chunk["type"] == "audio":
            yield chunk["data"]


async def synth(text: str, voice: str | None = None) -> bytes:
    out = bytearray()
    async for chunk in stream(text, voice):
        out.extend(chunk)
    return bytes(out)
