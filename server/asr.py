"""Groq Whisper ASR. The API key lives server-side only and is never
logged, never returned, never sent to the browser. A prompt biases the
model toward the agent's Hinglish vocabulary — big accuracy win on
code-mixed speech."""
import httpx
from .config import settings
from .vad import pcm_to_wav

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

ASR_PROMPT = (
    "Voice agent conversation, Hinglish. Common words: order, status, batao, "
    "karo, refund, cancel, delivery, acha, haan, theek hai, ruk, ruko, arre, "
    "bakwas, chahiye, paisa, kal, abhi, mujhe, aap, theek, bhejo, paisa, EMI."
)


async def transcribe(pcm: bytes) -> str:
    wav = pcm_to_wav(pcm, rate=settings.sample_rate)
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            files={"file": ("audio.wav", wav, "audio/wav")},
            data={"model": settings.asr_model, "response_format": "json",
                  "prompt": ASR_PROMPT},
        )
        r.raise_for_status()
        return (r.json().get("text") or "").strip()
