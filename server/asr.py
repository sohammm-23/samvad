"""Groq Whisper ASR. The API key lives server-side only and is never
logged, never returned, never sent to the browser.

NOTE: no `prompt` bias here — a Hindi-weighted prompt pushed the model
into Urdu/Devanagari script for English input. Auto-detect with no
prompt transcribes English as English and Hinglish as Hinglish."""
import httpx
from .config import settings
from .vad import pcm_to_wav

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


async def transcribe(pcm: bytes, partial: bool = False) -> str:
    # `partial` marks interim probe transcriptions (live UI + word probes);
    # real providers treat them the same, tests use it to separate them.
    wav = pcm_to_wav(pcm, rate=settings.sample_rate)
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            files={"file": ("audio.wav", wav, "audio/wav")},
            data={"model": settings.asr_model, "response_format": "json"},
        )
        r.raise_for_status()
        return (r.json().get("text") or "").strip()
