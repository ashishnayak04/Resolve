"""Render the demo deck using only the browser acceptance test captures."""

from pathlib import Path
import re

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.emulate_media(media="print")
        page.goto((ROOT / "docs/pitch.html").as_uri())
        if not page.evaluate("Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)"):
            raise RuntimeError("Run tests/e2e.py with RESOLVE_E2E_SCREENSHOTS=artifacts first.")
        for slide in page.locator("section").all():
            assert slide.evaluate("""s => [...s.children].filter(x => !x.matches('footer,svg')).every(
                x => x.getBoundingClientRect().bottom <= s.querySelector('footer').getBoundingClientRect().top)""")
        pdf = page.pdf(path=OUT / "Resolve.pdf", print_background=True, prefer_css_page_size=True)
        assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 8
        browser.close()
        print("Verified 8 pages in docs/Resolve.pdf")


if __name__ == "__main__":
    main()
