"""CarGurus scraper using Playwright."""

import asyncio
import random
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.async_api import Page, async_playwright

from .database import Database
from .parser import extract_search, parse_listings

# CarGurus codes for each Tesla model
TESLA_MODELS = {
    "m3": "m112/d2475",
    "my": "m112/d3044",
    "ms": "m112/d2039",
    "mx": "m112/d2132",
}

CAPTCHA_SELECTOR = 'iframe[src*="captcha"], .captcha-container, #captcha, [class*="captcha"]'


class ScraperError(Exception):
    """A scrape could not be completed."""


class CaptchaDetected(ScraperError):
    """The site is asking for a CAPTCHA."""


def build_search_url(model: str, zip_code: str, range_miles: int) -> str:
    """Build a CarGurus search URL for a Tesla model, cheapest first. Range 0 is nationwide."""
    query = {
        "zip": zip_code,
        "distance": range_miles or 50000,
        # Without this, CarGurus mixes in cars from anywhere that can be delivered
        "isDeliveryEnabled": "false",
        "makeModelTrimPaths": TESLA_MODELS[model],
        "sortType": "PRICE",
        "sortDirection": "ASC",
    }
    return f"https://www.cargurus.com/search?{urlencode(query)}"


def build_page_url(url: str, page_num: int) -> str:
    """Return the URL of a given results page, keeping all filters."""
    parts = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key not in ("page", "resultsPage", "pageAlignment")
    ]
    if page_num > 1:
        query.append(("page", str(page_num)))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


class CarGurusScraper:
    """Scrape car listings from CarGurus."""

    def __init__(
        self,
        db_path: str = "cars.db",
        headless: bool = True,
        base_delay: float = 3.0,
        quiet: bool = False,
    ):
        self.db = Database(db_path)
        self.headless = headless
        self.base_delay = base_delay
        self.quiet = quiet

    def _log(self, message: str):
        if not self.quiet:
            print(message, flush=True)

    async def _load_search(self, page: Page, url: str) -> dict:
        """Load a results page and return its search data."""
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        search = extract_search(await page.content())
        if search:
            return search

        # No results in the page: give a CAPTCHA time to appear
        await asyncio.sleep(3)
        if await page.query_selector(CAPTCHA_SELECTOR):
            if self.headless:
                raise CaptchaDetected("CarGurus is asking for a CAPTCHA.")
            await asyncio.to_thread(
                input, "Solve the CAPTCHA in the browser, then press Enter here..."
            )
        search = extract_search(await page.content())
        if not search:
            raise ScraperError(
                "No search results found in the page. Check that the URL is a CarGurus "
                "results page; if it is, the site's format may have changed."
            )
        return search

    async def scrape(self, url: str, max_pages: Optional[int] = None) -> int:
        """Save all listings of a CarGurus search. Returns the number saved."""
        seen = set()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled"],
            )
            try:
                context = await browser.new_context(
                    viewport={"width": 1920, "height": 1080}, locale="en-US"
                )
                page = await context.new_page()

                self._log(f"Loading: {url}")
                search = await self._load_search(page, build_page_url(url, 1))
                total_pages = search.get("pageCount") or 1
                if max_pages:
                    total_pages = min(total_pages, max_pages)
                self._log(
                    f"Found {search.get('totalListings', 0)} listings, "
                    f"reading {total_pages} page(s)"
                )

                for page_num in range(1, total_pages + 1):
                    if page_num > 1:
                        await asyncio.sleep(self.base_delay + random.uniform(0.5, 2.0))
                        try:
                            search = await self._load_search(
                                page, build_page_url(url, page_num)
                            )
                        except CaptchaDetected:
                            self._log(f"CAPTCHA on page {page_num}, stopping early.")
                            break

                    listings = {
                        item.id: item
                        for item in parse_listings(search)
                        if item.id not in seen
                    }
                    if not listings:
                        self._log(f"  Page {page_num}: nothing new, stopping.")
                        break
                    seen.update(listings)
                    self.db.insert_listings(listings.values())
                    self._log(f"  Page {page_num}: saved {len(listings)}")
            finally:
                await browser.close()

        self._log(f"\nSaved {len(seen)} listings to {self.db.db_path}")
        return len(seen)
