"""Browser check of the assistant UI with a scripted model (no inference).

Run: python tests/browser_agent.py   (needs playwright and Chrome or Chromium)
Saves screenshots to runtime/browser/.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765
CHROME = os.getenv("CHROME_PATH", "/usr/bin/google-chrome")


def main():
    out = ROOT / "runtime" / "browser"
    out.mkdir(parents=True, exist_ok=True)
    db = Path(tempfile.mkdtemp()) / "browser.sqlite"
    server = subprocess.Popen([sys.executable, "-m", "tests.support.scripted_server", str(db), str(PORT)], cwd=ROOT)
    results = []
    try:
        time.sleep(3)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME if Path(CHROME).exists() else None, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"http://127.0.0.1:{PORT}/#/assistant")
            page.wait_for_selector("[data-chat-form] textarea")

            def send(text):
                page.fill("[data-chat-form] textarea", text)
                page.press("[data-chat-form] textarea", "Enter")

            send("my laptop is not working")
            page.wait_for_selector("[data-chat-interaction] .interaction-choice", timeout=15000)
            results.append(("question card rendered", page.locator("[data-chat-interaction] .interaction-choice").count() == 3))
            page.screenshot(path=str(out / "1-question-card.png"))

            page.locator("[data-chat-interaction] .interaction-choice", has_text="It gets very hot").click()
            drafted = page.input_value("[data-chat-form] textarea")
            results.append(("choice fills the reply box, sends nothing by itself", drafted == "It gets very hot"))
            page.press("[data-chat-form] textarea", "Enter")
            page.wait_for_function("document.querySelectorAll('.chat-assistant').length >= 2", timeout=15000)
            page.wait_for_selector("text=blocked vents", timeout=15000)
            results.append(("choice sent as the customer's reply", page.locator(".chat-user", has_text="It gets very hot").count() >= 1))
            results.append(("earlier card kept read-only", page.locator("[data-chat-interaction]").count() == 0))
            page.screenshot(path=str(out / "2-after-choice.png"))

            send("compare the macbook air and the zenbook")
            page.wait_for_selector(".chat-compare-table", timeout=15000)
            heads = page.locator(".chat-compare-table thead th").all_inner_texts()
            results.append(("comparison table rendered", any("MacBook Air" in h for h in heads) and any("Zenbook" in h for h in heads)))
            results.append(("catalog photos shown", page.locator(".chat-compare-table img").count() >= 2))
            page.screenshot(path=str(out / "3-comparison.png"), full_page=False)

            page.evaluate("document.documentElement.lang='ar'")
            browser.close()
    finally:
        server.terminate()
    for name, ok in results:
        print(("PASS " if ok else "FAIL ") + name)
    return 0 if results and all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
