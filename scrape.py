"""Read the public Allen Academy schedule page and save every listed event.

Loads https://allenacademy.teamsnapsites.com/schedule/ in a headless browser
(the schedule is drawn by JavaScript), pages through every entry, and writes
data/scraped.json. Run build.py afterwards to produce the calendar and page.
"""
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import async_playwright

SCHEDULE_URL = "https://allenacademy.teamsnapsites.com/schedule/"
SITE = "https://allenacademy.teamsnapsites.com"
OUT = Path(__file__).parent / "data" / "scraped.json"

ROW_JS = """
() => Array.from(document.querySelectorAll('.Panel-row--withCells[role=row]')).map(r => {
  const cells = Array.from(r.querySelectorAll('[role=cell]'));
  const link = cells[3] ? cells[3].querySelector('a') : null;
  return {
    home: cells[0] ? cells[0].innerText.trim() : '',
    away: cells[1] ? cells[1].innerText.trim() : '',
    when: cells[2] ? cells[2].innerText.trim() : '',
    location: cells[3] ? cells[3].innerText.trim() : '',
    location_href: link ? link.getAttribute('href') : ''
  };
})
"""


async def scrape():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        # TeamSnap shows times in the viewer's time zone, so view it as a Bryan, TX visitor would.
        context = await browser.new_context(timezone_id="America/Chicago", locale="en-US")
        page = await context.new_page()
        await page.goto(SCHEDULE_URL, wait_until="networkidle", timeout=90000)
        await page.wait_for_selector(".Panel-row--withCells[role=row]", timeout=60000)

        summary = await page.inner_text("p:has-text('entries')")
        m = re.search(r"of\s+(\d+)\s+entries", summary)
        expected = int(m.group(1)) if m else None

        rows, seen_pages = [], 0
        while True:
            seen_pages += 1
            first_before = await page.inner_text(".Panel-row--withCells[role=row] >> nth=0")
            rows.extend(await page.evaluate(ROW_JS))
            nxt = page.locator("button.Button:has-text('Next')")
            if await nxt.count() == 0:
                break
            cls = await nxt.first.get_attribute("class") or ""
            if "Disabled" in cls or (expected and len(rows) >= expected) or seen_pages > 50:
                break
            await nxt.first.click()
            # wait until the table actually changes
            for _ in range(40):
                await page.wait_for_timeout(250)
                now = await page.inner_text(".Panel-row--withCells[role=row] >> nth=0")
                if now != first_before:
                    break
        await browser.close()

    rows = [r for r in rows if r["when"]]  # drop blank spacer rows
    if expected is not None and len(rows) != expected:
        print(f"WARNING: page says {expected} entries, collected {len(rows)}", file=sys.stderr)
    if not rows:
        raise SystemExit("No rows found. The page layout may have changed; keeping the old data.")

    for r in rows:
        if r["location_href"].startswith("/"):
            r["location_href"] = SITE + r["location_href"]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "expected": expected,
        "rows": rows,
    }, indent=2))
    print(f"Collected {len(rows)} rows (page reports {expected}).")


if __name__ == "__main__":
    asyncio.run(scrape())
