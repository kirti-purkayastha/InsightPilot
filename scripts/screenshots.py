"""Capture app screenshots for the README: `python scripts/screenshots.py [base_url]`.

Requires a running app (`make app`). Uses the dev-dependency Playwright; set
CHROMIUM_PATH to reuse an existing Chromium instead of `playwright install chromium`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501"
OUT = Path(__file__).resolve().parents[1] / "assets"
SHOTS = [
    ("overview", "", None),
    ("explore", "explore", None),
    ("forecasts", "forecasts", None),
    ("ask_docs", "ask", "docs"),
    ("brief", "brief", None),
    ("overview_macro", "", "macro"),
    ("statistics_spc", "statistics", "bc"),
    ("statistics_rates", "statistics", "bc_rates"),
]


def settle(page: Page) -> None:
    page.wait_for_selector('[data-testid="stApp"]')
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=90_000
    )
    page.wait_for_timeout(2500)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page.on("pageerror", lambda e: errors.append(str(e)))
        for name, path, action in SHOTS:
            page.goto(f"{BASE}/{path}")
            settle(page)
            if action == "macro":
                page.get_by_test_id("stSidebar").get_by_test_id("stSelectbox").first.click()
                page.get_by_role("option", name="Canadian Macro Monitor").click()
                settle(page)
            if action in ("bc", "bc_rates"):
                page.get_by_test_id("stSidebar").get_by_test_id("stSelectbox").first.click()
                page.get_by_role("option", name="BC Surgical Access").click()
                settle(page)
            if action == "bc":
                page.get_by_test_id("stSelectbox").filter(has_text="Series").click()
                page.get_by_role("option", name="Interior", exact=True).click()
                settle(page)
            if action == "bc_rates":
                page.get_by_role("tab", name="Rates & significance").click()
                settle(page)
            if action == "docs":
                page.get_by_role("tab", name="📚 Documents").click()
                page.get_by_label("Question about the documents").fill(
                    "How quickly must a manufacturer report a drug shortage?"
                )
                page.get_by_role("button", name="Search").click()
                settle(page)
            exc = page.locator('[data-testid="stException"], [data-testid="stAlertContentError"]')
            if exc.count():
                errors.append(f"{name}: {exc.first.inner_text()[:300]}")
            page.screenshot(path=OUT / f"{name}.png", full_page=True)
            print("saved", name)
        browser.close()
    if errors:
        print("ERRORS:\n" + "\n".join(errors))
        sys.exit(1)


if __name__ == "__main__":
    main()
