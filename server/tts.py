"""Voice engines: Groq Orpheus (premium, English) + edge-tts (fallback,
Hindi/Hinglish). Routing is by detected language, with fallback so a dead
engine can never fail silently."""
import httpx
from .backchannel import detect_language
from .config import settings

GROQ_TTS_URL = "https://api.groq.com/openai/v1/audio/speech"


async def synth_groq(text: str) -> bytes:
    """Groq-hosted Orpheus — much more natural prosody, WAV out."""
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            GROQ_TTS_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json={"model": "canopylabs/orpheus-v1-english",
                  "input": text,
                  "voice": settings.tts_voice_en,
                  "response_format": "wav"},
        )
        r.raise_for_status()
        return r.content


async def say(text: str) -> tuple[bytes, str]:
    """The mouth for agent replies. Returns (audio, fmt).
    Default persona: Neerja Expressive (en-IN) for everything — Indian
    accent, expressive, reads Latin Hinglish + English. If the engine is
    switched to 'groq' in config, pure-English sentences use Orpheus."""
    if (settings.tts_engine == "groq" and settings.has_llm_key
            and detect_language(text) == "en"):
        try:
            return await synth_groq(text), "wav"
        except Exception:
            pass  # Groq TTS hiccup -> edge-tts below
    return await synth(text), "mp3"


async def stream(text: str, voice: str | None = None):
    """edge-tts streaming — cancel-able mid-word; used for backchannels."""
    import edge_tts
    com = edge_tts.Communicate(text, voice or settings.tts_voice)
    async for chunk in com.stream():
        if chunk["type"] == "audio":
            yield chunk["data"]


async def synth(text: str, voice: str | None = None) -> bytes:
    """edge-tts full clip (backchannels: fast beats fancy)."""
    out = bytearray()
    async for chunk in stream(text, voice):
        out.extend(chunk)
    return bytes(out)
