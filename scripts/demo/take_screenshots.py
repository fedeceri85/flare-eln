"""Capture README screenshots from a server running on demo data.

Needs Playwright (`pip install playwright`) and Google Chrome. Steps:

    DB_NAME=flare_demo python manage.py migrate --noinput
    DB_NAME=flare_demo python scripts/demo/seed_demo_data.py
    DB_NAME=flare_demo FLARE_AI_ENABLED=1 FLARE_VERSION=vX.Y.Z python manage.py runserver 127.0.0.1:8765
    python scripts/demo/take_screenshots.py            # in another terminal

Set FLARE_VERSION to the release the screenshots are for; without it the
header shows "dev" next to the logo. Images are written to docs/images/. The
AI chat screenshot shows a prepared conversation stored in the browser, so no
AI provider is needed. Its answer matches the seeded demo data.
"""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
USERNAME, PASSWORD = "maya", "flare-demo-password"

CHAT = {
    "conversationId": "00000000-0000-4000-8000-000000000000",
    "open": True,
    "suggestions": [],
    "messages": [
        {
            "role": "user",
            "text": "Which animals in \"ABR after noise exposure\" have a click threshold above 60 dB?",
        },
        {
            "role": "assistant",
            "state": "complete",
            "kind": "reply",
            "tools": [{"name": "search_experiments", "count": 1}, {"name": "search_recordings", "count": 1}],
            "text": (
                "Five of the ten recordings in **ABR after noise exposure** have a click threshold above 60 dB:\n\n"
                "- **B6J-0413** (male): 73 dB, recorded 04/11/2026\n"
                "- **B6J-0417** (male): 72 dB, recorded 23/11/2026\n"
                "- **B6J-0414** (female): 66 dB, recorded 03/11/2026\n"
                "- **B6J-0418** (female): 65 dB, recorded 04/12/2026\n"
                "- **B6J-0420** (female): 61 dB, recorded 28/11/2026\n\n"
                "All five are noted as noise exposed. "
                "The five unexposed controls range from 25 to 37 dB."
            ),
        },
    ],
}

SHOTS = [
    # filename, path, prepare chat?
    ("home.png", "/", False),
    ("procedures.png", "/procedures/licence/PP0000000/protocol/2/", False),
    ("projects.png", "/projects/", False),
    ("ai-assistant.png", "/projects/2/experiments/2/recordings/", True),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--out", default=str(ROOT / "docs" / "images"))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        context = browser.new_context(viewport={"width": 1600, "height": 960}, device_scale_factor=2)
        page = context.new_page()
        page.goto(args.base_url + "/login/")
        page.fill("input[name=username]", USERNAME)
        page.fill("input[name=password]", PASSWORD)
        page.click("button[type=submit]")
        page.wait_for_load_state("networkidle")

        for filename, path, with_chat in SHOTS:
            if with_chat:
                page.evaluate(
                    "state => sessionStorage.setItem('flare-ai-chat-v1', JSON.stringify(state))",
                    CHAT,
                )
            else:
                page.evaluate("() => sessionStorage.removeItem('flare-ai-chat-v1')")
            page.goto(args.base_url + path)
            page.wait_for_load_state("networkidle")
            page.screenshot(path=str(out / filename))
            print("saved", out / filename)

        browser.close()


if __name__ == "__main__":
    main()
