"""Call planner — the pre-call rehearsal.

Given a call purpose, Samvad researches how professionals actually handle
such calls (web search, no API key) and drafts a structured plan: goal,
tone, humane-response principles, an opening line, a demo transcript the
user can read before dialing, and compliance/ethical risks. The plan then
ships to the live call as system context.
"""
import json
import re
from urllib.parse import quote

import httpx

from . import llm
from .agent_tools import get_latest_news

WIKI_API = ("https://en.wikipedia.org/w/api.php?action=query&list=search"
            "&srsearch={q}&format=json&srlimit=3")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) samvad/0.2"}


async def web_search(query: str, max_results: int = 6) -> list:
    """Research layer. Public search engines now bot-wall scrapers
    (Bing geo-garbles, Google captchas, Reddit 403s) — so we use sources
    that welcome programmatic access: Google News RSS (a search endpoint
    for ANY topic) + Wikipedia search. Both keyless and proven reliable."""
    out = []
    short = " ".join(query.split()[:7])  # RSS/search prefer compact queries
    try:
        news = await get_latest_news(short)
        headlines = news if isinstance(news, list) else news.get("headlines", [])
        for h in headlines[:4]:
            if isinstance(h, str) and len(h) > 15:
                out.append({"source": "news", "text": h})
    except Exception:
        pass
    try:
        async with httpx.AsyncClient(timeout=15, headers=UA) as c:
            r = await c.get(WIKI_API.format(q=quote(" ".join(query.split()[:5]))))
            for hit in r.json().get("query", {}).get("search", [])[:3]:
                snip = re.sub(r"<[^>]+>", "", hit.get("snippet", ""))
                out.append({"source": f"wikipedia:{hit.get('title', '')}",
                            "text": snip[:280]})
    except Exception:
        pass
    return out


PLANNER_PROMPT = """You are Samvad's call planner. A user will make a phone call in India
with the purpose below. Using the web search results (real-world practice) and your
knowledge, produce a JSON plan for a HUMANE, professional call.

Return ONLY valid JSON with exactly these keys:
{
  "goal": "one line — what success looks like",
  "tone": "one line",
  "humane_principles": ["3-5 short rules for treating the other person with dignity"],
  "opening_line": "the agent's first sentence, natural Hinglish or English",
  "transcript": [{"role": "agent" | "caller", "text": "..."}, ...6-8 turns showing a realistic, warm conversation including one difficult moment the agent handles well],
  "risks": ["2-4 compliance/ethics notes: consent, DND-hours, no pressure tactics, privacy"]
}

Rules:
- Transcript language: natural Hinglish or English, matching the Indian context.
- Humane by default: empathy first, acknowledge feelings, offer options, never
  pressure, accept refusals gracefully.
- Write Hindi/Hinglish words in Latin (Roman) script only.
- Use search results for real-world practice; never invent statistics or laws.
"""


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in planner response")
    return json.loads(m.group(0))


def _normalize(plan: dict) -> dict:
    """The planner model sometimes deviates from the schema (steps[],
    callPurpose...). Accept known variants, map back to the canonical keys."""
    if not plan.get("transcript"):
        steps = plan.get("steps") or plan.get("conversation") or plan.get("dialogue") or []
        plan["transcript"] = [{"role": "agent",
                               "text": s.get("script") or s.get("text") or s.get("line") or ""}
                              for s in steps if isinstance(s, dict)]
    plan["goal"] = (plan.get("goal") or plan.get("callPurpose")
                    or plan.get("call_purpose") or "")
    plan.setdefault("tone", "warm, respectful")
    plan.setdefault("humane_principles", [])
    if not plan.get("opening_line"):
        tr = plan.get("transcript") or []
        plan["opening_line"] = tr[0].get("text", "") if tr else ""
    plan.setdefault("risks", [])
    plan["transcript"] = plan.get("transcript") or []
    return plan


async def plan_call(purpose: str, extra_principles: list | None = None) -> dict:
    results = await web_search(f"how to handle phone calls professionally India {purpose} "
                               "best practices humane script")
    search_text = "\n".join(
        f"- [{r.get('source', '')}] {r.get('text', '')}" for r in results
        if "error" not in r) or "(live search thin — rely on best practices)"

    reply = await llm.complete([
        {"role": "user",
         "content": f"CALL PURPOSE: {purpose}\n\nWEB SEARCH RESULTS:\n{search_text}\n\n"
                    f"Produce the JSON plan now."}],
        tools=False,
        system=PLANNER_PROMPT,
        max_tokens=900,
    )
    try:
        plan = _parse_json(reply)
    except Exception:
        plan = {"goal": purpose, "tone": "warm, professional",
                "humane_principles": ["Listen before speaking", "Accept refusals gracefully"],
                "opening_line": "Namaste! Main Samvad bol raha hoon.",
                "transcript": [{"role": "agent", "text": reply[:400]}],
                "risks": ["planner JSON parse failed — showing raw draft"]}
    plan["purpose"] = purpose
    plan["search_used"] = len(results)
    plan = _normalize(plan)
    # user-authored principles ride in with full authority — merged last, deduped
    for p in (extra_principles or [])[:10]:
        p = str(p).strip()[:200]
        if p and not any(p.lower() == x.lower() for x in plan["humane_principles"]):
            plan["humane_principles"].append(p)
    return plan
