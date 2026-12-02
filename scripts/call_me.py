#!/usr/bin/env python3
"""Place a Samvad phone call to your verified mobile via Twilio.

Usage:
    .venv/bin/python -m scripts.call_me            # call the default number
    .venv/bin/python -m scripts.call_me +91XXXXXX  # call another verified number
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server.config import settings  # noqa: E402

DEFAULT_TO = settings.twilio_default_to  # set TWILIO_TO in .env — no personal data in the repo
FROM = settings.twilio_from  # set TWILIO_FROM in .env


async def main():
    to = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TO
    voice_url = settings.public_url.rstrip("/") + "/twilio/voice"
    if not settings.public_url:
        print("SAMVAD_PUBLIC_URL missing in .env — start ngrok first")
        return
    import httpx
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    async with httpx.AsyncClient(timeout=30, auth=auth) as c:
        r = await c.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Calls.json",
            data={"To": to, "From": FROM, "Url": voice_url})
        if r.status_code < 300:
            print(f"📞 call placed: {FROM} -> {to}")
            print(f"   Samvad will answer. Session log: logs/session_*.jsonl")
        else:
            print("call failed:", r.status_code, r.text[:200])


asyncio.run(main())
