"""Scraper for Tesla's own used inventory, using Playwright."""

import asyncio
from typing import List, Optional

from playwright.async_api import async_playwright

from .database import Database
from .models import CarListing
from .scraper import ScraperError


def build_url(model: str, zip_code: str, range_miles: int) -> str:
    """Build a Tesla used inventory URL, cheapest first. A range of 0 is nationwide."""
    return (
        f"https://www.tesla.com/inventory/used/{model}"
        f"?arrangeby=plh&zip={zip_code}&range={range_miles}"
    )


def parse_results(vehicles: List[dict]) -> List[CarListing]:
    """Parse Tesla API vehicles, dropping duplicates and incomplete entries."""
    listings = {}
    for vehicle in vehicles:
        listing = CarListing.from_tesla(vehicle)
        if listing.vin and listing.year and listing.price and listing.mileage:
            listings[listing.vin] = listing
    return list(listings.values())


class TeslaScraper:
    """Scrape used inventory from tesla.com."""

    def __init__(self, db_path: str = "cars.db", headless: bool = False, quiet: bool = False):
        self.db = Database(db_path)
        self.headless = headless
        self.quiet = quiet

    def _log(self, message: str):
        if not self.quiet:
            print(message, flush=True)

    async def scrape(
        self,
        model: str,
        zip_code: str,
        range_miles: int = 100,
        max_results: Optional[int] = None,
    ) -> int:
        """Save the listings Tesla's inventory page loads. Returns the number saved."""
        vehicles: List[dict] = []

        async def handle_response(response):
            if "inventory" not in response.url or response.status != 200:
                return
            if "json" not in response.headers.get("content-type", ""):
                return
            try:
                results = (await response.json()).get("results")
            except Exception:  # body already gone, or not the JSON we want
                return
            # Without an exact match Tesla groups results in a dict of lists
            groups = results.values() if isinstance(results, dict) else [results]
            for group in groups:
                vehicles.extend(v for v in group or [] if isinstance(v, dict))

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
                page.on("response", handle_response)

                url = build_url(model, zip_code, range_miles)
                self._log(f"Loading: {url}")
                response = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                if response and response.status == 403:
                    raise ScraperError(
                        "Tesla blocked the request (bot detection). Use the cargurus "
                        "command instead, or browse https://www.tesla.com/inventory/used"
                    )
                await asyncio.sleep(8)
                # Scroll to trigger lazy loading
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(3)
            finally:
                await browser.close()

        listings = parse_results(vehicles)[:max_results]
        self.db.insert_listings(listings)
        self._log(f"\nSaved {len(listings)} listings to {self.db.db_path}")
        return len(listings)
