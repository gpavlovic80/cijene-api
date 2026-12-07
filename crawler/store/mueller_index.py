"""
Print the CSV links on Müller's price list page, one per line.

TEMPORARY, remove when Müller lets non-browser clients read the index page.
Since 2026-11-26 the page answers them with HTTP 403 (Fastly bot check).
Headless Chromium from Playwright is refused as well; the installed Google
Chrome (channel "chrome") passes the check when it does not name itself
HeadlessChrome. Prints nothing when the page
does not load, and exits with 0 either way, as the upstream crawler expects
of its mueller-index script.
"""

import sys

from playwright.sync_api import sync_playwright

INDEX_URL = "https://www.mueller.hr/usluge/popis-maloprodajnih-cijena/"
ATTEMPTS = 20
WAIT_MS = 2000


def csv_links(hrefs: list[str]) -> list[str]:
    return [h for h in hrefs if h.split("?", 1)[0].lower().endswith(".csv")]


def user_agent(version: str) -> str:
    """Headless Chrome names itself HeadlessChrome, and Fastly refuses that."""
    major = version.split(".", 1)[0]
    return (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36"
    )


def read_links() -> list[str]:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            channel="chrome",
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            context = browser.new_context(
                locale="hr-HR", user_agent=user_agent(browser.version)
            )
            page = context.new_page()
            page.goto(INDEX_URL, wait_until="domcontentloaded", timeout=60_000)
            for _ in range(ATTEMPTS):
                try:
                    hrefs = page.eval_on_selector_all(
                        "a[href]", "els => els.map(e => e.href)"
                    )
                except Exception:
                    hrefs = []
                links = csv_links(hrefs)
                if links:
                    return links
                page.wait_for_timeout(WAIT_MS)
            return []
        finally:
            browser.close()


def main() -> int:
    try:
        links = read_links()
    except Exception as err:
        print(f"mueller_index: {err}", file=sys.stderr)
        links = []
    for link in links:
        print(link)
    return 0


if __name__ == "__main__":
    sys.exit(main())
