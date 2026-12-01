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


async def complete(messages: list, tools: bool = True, system: str | None = None,
                   max_tokens: int = 250) -> str:
    sys_prompt = system if system is not None else SYSTEM_PROMPT
    payload = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": sys_prompt}] + list(messages),
        "temperature": 0.4,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if tools:  # the call planner runs tool-less — plain completion
        payload["tools"] = agent_tools.TOOLS
        payload["tool_choice"] = "auto"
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


async def stream_reply(messages: list):
    """v2 streaming brain. Yields:
        ("text", delta)          — spoken text, chunk by chunk, across rounds
        ("tool", name, result)   — after each executed tool call
    Tool rounds are handled internally: the generator keeps streaming the
    follow-up round until the model answers in plain text."""
    convo = [{"role": "system", "content": SYSTEM_PROMPT}] + list(messages)
    base = {
        "model": settings.llm_model,
        "temperature": 0.4,
        "max_tokens": 250,
        "stream": True,
        "tools": agent_tools.TOOLS,
        "tool_choice": "auto",
    }
    if "gpt-oss" in settings.llm_model:
        base["reasoning_effort"] = "low"  # keep voice latency down

    async with httpx.AsyncClient(timeout=120) as client:
        for _round in range(MAX_TOOL_ROUNDS):
            payload = dict(base)
            payload["messages"] = convo
            tool_acc: dict = {}

            async with client.stream(
                "POST", GROQ_URL,
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                json=payload,
            ) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    for ch in chunk.get("choices", []):
                        delta = ch.get("delta") or {}
                        if delta.get("content"):
                            yield "text", delta["content"]
                        for tc in delta.get("tool_calls") or []:
                            i = tc.get("index", 0)
                            acc = tool_acc.setdefault(i, {"id": "", "name": "", "args": ""})
                            if tc.get("id"):
                                acc["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                acc["name"] += fn["name"]
                            if fn.get("arguments"):
                                acc["args"] += fn["arguments"]

            if not tool_acc:
                return  # plain-text answer, fully streamed

            calls = []
            for i, a in sorted(tool_acc.items()):
                calls.append({"id": a["id"] or f"call_{i}", "type": "function",
                              "function": {"name": a["name"],
                                           "arguments": a["args"] or "{}"}})
            convo.append({"role": "assistant", "content": "", "tool_calls": calls})
            for i, a in sorted(tool_acc.items()):
                result = await agent_tools.execute(a["name"], a["args"] or "{}")
                yield "tool", a["name"], result
                convo.append({"role": "tool", "tool_call_id": a["id"] or f"call_{i}",
                              "content": result})

    yield "text", "Main isko check kar raha hoon, ek minute dijiye."
