"""Record a demo video of the Samvad web app using Playwright video capture.

Usage: .venv/bin/python -m scripts.record_demo
Produces /tmp/samvad_demo.webm -> convert to mp4 with ffmpeg.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server.config import settings  # noqa: E402


async def main():
    from playwright.async_api import async_playwright

    url = f"http://127.0.0.1:8123/?token={settings.twilio_auth_token and '' or ''}"
    # token comes from the running server's log to stay in sync
    import re
    log = Path("/tmp/samvad-ui.log")
    m = re.search(r"token=([A-Za-z0-9_-]+)", log.read_text())
    token = m.group(1)
    url = f"http://127.0.0.1:8123/?token={token}"

    out_dir = "/tmp/samvad_vid"
    Path(out_dir).mkdir(exist_ok=True)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 940},
            record_video_dir=out_dir,
            record_video_size={"width": 1440, "height": 940},
        )
        page = await context.new_page()
        await page.goto(url, wait_until="networkidle")
        await page.wait_for_timeout(2500)          # landing view

        # 1. purpose (English) -> research + plan generation
        purpose = ("Remind a customer about an overdue EMI payment — "
                   "conduct the entire call in English, politely.")
        await page.fill("#purpose", purpose)
        await page.click("#planBtn")
        await page.wait_for_timeout(1500)          # "researching…" state
        await page.wait_for_selector("#planBody .ho-val", timeout=60000)
        await page.wait_for_timeout(3000)          # read the plan header
        await page.eval_on_selector("#planPanel", "el => el.scrollIntoView()")
        await page.wait_for_timeout(4000)          # plan + principles + transcript

        # 2. add a user-authored principle (the ✎ feature)
        await page.fill("#newPrinciple", "Never mention the loan amount in front of family members")
        await page.click("#addPrinBtn")
        await page.wait_for_timeout(2500)

        # 3. open the agent desk popup
        await page.click("#deskBtn")
        await page.wait_for_timeout(2500)
        await page.click("#deskClose")
        await page.wait_for_timeout(1200)

        await context.close()                      # flushes the video file
        await browser.close()
    videos = list(Path(out_dir).glob("*.webm"))
    print("video:", videos[0] if videos else "NONE")


asyncio.run(main())
