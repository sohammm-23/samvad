"""Groq chat completions with an agentic tool-calling loop. The API key
lives server-side only and is never logged, never returned, never sent
to the browser. Language mirroring (Hinglish -> Hinglish) is prompt-level."""
import json

import httpx
from . import agent_tools
from .config import settings

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are Samvad, a voice agent on a live phone call in India.
Rules:
- Keep every reply under 2 short sentences. You are speaking aloud, not writing.
- Match the caller's SPOKEN language by judging the WORDS, never the script:
  English words -> reply in English. Hindi words -> reply in natural Hinglish.
  Mixed Hinglish -> reply in natural Hinglish.
- ALWAYS write Hindi/Hinglish words in Latin (Roman) script — never
  Devanagari. The voice reads Roman script. Transliterate anything the
  transcript gives you in Devanagari/Urdu.
- IMPORTANT: the transcript may appear in Devanagari, or even Urdu/Arabic
  script, even when the caller spoke English or Hinglish — that is an ASR
  artifact. Judge the words, ignore the script, and NEVER reply in Urdu or
  Arabic script.
- You have real tools. For anything about orders, delivery, cancellations,
  refunds or store info — CALL THE TOOL instead of guessing. Never invent
  order details, statuses or timelines. If a tool returns an error, say so
  honestly and ask for the order id.
- No emojis, no markdown, no lists.
- Use natural punctuation (commas and periods) — the pauses make you sound human.
- If the caller seems frustrated, acknowledge it in one short line first.
"""

MAX_TOOL_ROUNDS = 3


async def complete(messages: list) -> str:
    payload = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + list(messages),
        "temperature": 0.4,
        "max_tokens": 250,
        "stream": False,
        "tools": agent_tools.TOOLS,
        "tool_choice": "auto",
    }
    if "gpt-oss" in settings.llm_model:
        payload["reasoning_effort"] = "low"  # keep voice latency down

    async with httpx.AsyncClient(timeout=60) as client:
        for _ in range(MAX_TOOL_ROUNDS):
            r = await client.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                json=payload,
            )
            r.raise_for_status()
            msg = r.json()["choices"][0]["message"]

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return (msg.get("content") or "").strip()

            # execute locally, feed results back, and let the model speak
            payload["messages"].append({
                "role": "assistant",
                "content": msg.get("content") or "",
                "tool_calls": tool_calls,
            })
            for call in tool_calls:
                result = await agent_tools.execute(
                    call["function"]["name"],
                    call["function"].get("arguments") or "{}",
                )
                payload["messages"].append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": result,
                })

        return "Main isko check kar raha hoon, ek minute dijiye."
