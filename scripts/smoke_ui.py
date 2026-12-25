"""Exercise CrosscheckAI in Chrome with the offline mock provider.

Start the app first. Run with uv run --no-project --with playwright python scripts/smoke_ui.py.
Set CHROME_EXECUTABLE to use an installed Chrome and SCREENSHOT_PREFIX to save screenshots.
"""

import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501"
    prefix = os.environ.get("SCREENSHOT_PREFIX")

    def capture(page, name):
        if prefix:
            page.screenshot(path=f"{prefix}-{name}.png", full_page=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, executable_path=os.environ.get("CHROME_EXECUTABLE")
        )
        page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.get_by_role("heading", name="Compare documents").wait_for(timeout=30000)
        page.wait_for_load_state("networkidle")
        capture(page, "new")
        page.get_by_text("Local mock", exact=False).wait_for(timeout=10000)
        directory = Path(__file__).resolve().parents[1] / "datasets" / "smoke"
        page.locator('input[type="file"]').set_input_files(
            [directory / "campus-1.txt", directory / "campus-2.txt"]
        )
        page.get_by_role("button", name="Start analysis").click()
        page.get_by_role("button", name="Approve", exact=True).wait_for(timeout=60000)
        page.get_by_role("button", name="Approve", exact=True).is_enabled()
        page.wait_for_function("!document.querySelector('[data-testid=stProgress]')", timeout=60000)
        capture(page, "review")
        page.get_by_role("button", name="Request review").click()
        page.get_by_text("flagged for review", exact=False).first.wait_for()
        page.get_by_role("button", name="Approve", exact=True).click()
        page.get_by_text("1 of 4 findings reviewed", exact=True).wait_for()
        page.get_by_text("Pending", exact=True).click()
        for reviewed in range(2, 5):
            approve = page.get_by_role("button", name="Approve", exact=True)
            expect(approve).to_be_enabled(timeout=30000)
            approve.click()
            page.get_by_text(f"{reviewed} of 4 findings reviewed", exact=True).wait_for()
        download = page.get_by_role("button", name="Download report (JSON)")
        download.wait_for(timeout=30000)
        with page.expect_download() as result:
            download.click()
        assert result.value.suggested_filename.endswith(".json")
        page.get_by_role("button", name="New analysis").click()
        page.get_by_text("Saved runs", exact=True).wait_for()
        page.get_by_role("combobox", name="Select a saved run").click()
        page.get_by_role("option").filter(has_text="campus-1").first.click()
        page.get_by_role("button", name="Open run").click()
        page.get_by_role("heading", name="Evidence review").wait_for()
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
        mobile.goto(url)
        mobile.get_by_role("heading", name="Compare documents").wait_for(timeout=30000)
        mobile.wait_for_load_state("networkidle")
        capture(mobile, "mobile")
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        saved = mobile.get_by_role("combobox", name="Select a saved run")
        saved.press("ArrowDown")
        saved.press("ArrowDown")
        saved.press("Enter")
        mobile.get_by_role("button", name="Open run").click()
        mobile.get_by_role("heading", name="Evidence review").wait_for()
        mobile.get_by_text("Source A", exact=True).wait_for()
        capture(mobile, "mobile-review")
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.get_by_role("button", name="New analysis").click()
        page.locator('input[type="file"]').set_input_files(
            [
                {
                    "name": "policy-a.txt",
                    "mimeType": "text/plain",
                    "buffer": b"Retention: Records are kept for 30 days.",
                },
                {
                    "name": "policy-b.txt",
                    "mimeType": "text/plain",
                    "buffer": b"Retention: Records are kept for 60 days.",
                },
            ]
        )
        page.get_by_text("Local mock", exact=False).wait_for()
        page.get_by_role("button", name="Start analysis").click()
        page.get_by_text("policy-a.txt", exact=True).first.wait_for(timeout=60000)
        assert not errors, errors
        browser.close()
    print("Chrome smoke passed: example, mock review, export, saved run and mobile.")


if __name__ == "__main__":
    main()
