"""Groq chat completions. Language mirroring (Hinglish -> Hinglish) is
prompt-level, so it costs nothing and is tunable in one place."""
import httpx
from .config import settings

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are Samvad, a voice agent on a live phone call in India.
Rules:
- Keep every reply under 2 short sentences. You are speaking aloud, not writing.
- Match the caller's SPOKEN language by judging the WORDS, never the script:
  English words -> reply in English. Hindi words -> reply in Hindi or natural
  Hinglish. Mixed Hinglish -> reply in natural Hinglish.
- IMPORTANT: the transcript may appear in Devanagari, or even Urdu/Arabic
  script, even when the caller spoke English or Hinglish — that is an ASR
  artifact. Judge the words, ignore the script, and NEVER reply in Urdu or
  Arabic script.
- No emojis, no markdown, no lists.
- If the caller seems frustrated, acknowledge it in one short line first.
"""


async def complete(messages: list) -> str:
    payload = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
        "temperature": 0.4,
        "max_tokens": 150,
        "stream": False,
    }
    if "gpt-oss" in settings.llm_model:
        payload["reasoning_effort"] = "low"  # keep voice latency down
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json=payload,
        )
        r.raise_for_status()
        return (r.json()["choices"][0]["message"]["content"] or "").strip()
