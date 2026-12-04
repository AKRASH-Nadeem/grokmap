"""Open an HTML report in headless Chromium and fail on console errors or a broken layout.

python scripts/smoke_report.py grokmap-report.html     (needs: pip install playwright; playwright install chromium)
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(path: str) -> int:
    url = Path(path).resolve().as_uri()
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in (1280, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            page.wait_for_timeout(500)
            if page.evaluate("document.documentElement.scrollWidth") > width + 1:
                errors.append(f"page is wider than a {width}px screen")
            if page.locator("#files tbody tr").count() == 0:
                errors.append("the file list is empty")
            if page.locator("#treemap .cell[tabindex='0']").count() == 0:
                errors.append("the treemap has no focusable boxes")
        browser.close()
    for e in errors:
        print(f"report smoke test: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
