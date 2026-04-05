"""Tesla inventory scraper using Playwright to bypass anti-bot measures."""

import argparse
import asyncio
import json
import re
from pathlib import Path
from typing import List, Optional

from playwright.async_api import async_playwright, Page
from playwright_stealth import Stealth

from .database import Database
from .models import CarListing


class TeslaScraper:
    """Scrape Tesla's official used inventory using Playwright."""

    BASE_URL = "https://www.tesla.com/inventory/used"

    # Model code to URL path mapping
    MODEL_CODES = {
        "m3": "m3",
        "model3": "m3",
        "3": "m3",
        "my": "my",
        "modely": "my",
        "y": "my",
        "ms": "ms",
        "models": "ms",
        "s": "ms",
        "mx": "mx",
        "modelx": "mx",
        "x": "mx",
    }

    def __init__(
        self,
        db_path: str = "cars.db",
        headless: bool = True,
        quiet: bool = False,
    ):
        self.db = Database(db_path)
        self.headless = headless
        self.quiet = quiet

    def _log(self, message: str):
        """Print message if not in quiet mode."""
        if not self.quiet:
            print(message)

    def _normalize_model(self, model: str) -> str:
        """Normalize model input to Tesla's expected code."""
        normalized = model.lower().replace(" ", "").replace("-", "")
        return self.MODEL_CODES.get(normalized, model.lower())

    def build_url(
        self,
        model: str = "m3",
        zip_code: str = "94025",
        range_miles: int = 100,
    ) -> str:
        """Build Tesla inventory URL."""
        model_code = self._normalize_model(model)
        url = f"{self.BASE_URL}/{model_code}?arrangeby=plh&zip={zip_code}&range={range_miles}"
        return url

    async def _extract_inventory_data(self, page: Page) -> Optional[dict]:
        """Extract inventory data from the page."""
        # Tesla stores data in window.tesla object or __NEXT_DATA__
        try:
            # Try to get data from __NEXT_DATA__ script tag
            content = await page.content()

            # Look for JSON data in script tag
            next_data_match = re.search(
                r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                content,
                re.DOTALL,
            )
            if next_data_match:
                data = json.loads(next_data_match.group(1))
                return data

            # Try to evaluate window.__PRELOADED_STATE__ or similar
            preloaded = await page.evaluate("""
                () => {
                    if (window.__PRELOADED_STATE__) return window.__PRELOADED_STATE__;
                    if (window.__NEXT_DATA__) return window.__NEXT_DATA__;
                    if (window.tesla && window.tesla.inventory) return window.tesla.inventory;
                    return null;
                }
            """)
            if preloaded:
                return preloaded

        except Exception as e:
            self._log(f"Warning: Could not extract structured data: {e}")

        return None

    async def _extract_from_api_intercept(
        self,
        page: Page,
        model: str,
        zip_code: str,
        range_miles: int,
    ) -> List[dict]:
        """Intercept API calls to get inventory data."""
        vehicles = []
        api_responses = []

        # Set up request interception
        async def handle_response(response):
            url = response.url
            # Capture any inventory-related API calls
            if ("inventory" in url or "api" in url) and response.status == 200:
                try:
                    content_type = response.headers.get("content-type", "")
                    if "json" in content_type:
                        data = await response.json()
                        api_responses.append({"url": url, "data": data})
                        if "results" in data:
                            vehicles.extend(data["results"])
                except Exception:
                    pass

        page.on("response", handle_response)

        # Navigate to the page
        url = self.build_url(model, zip_code, range_miles)
        self._log(f"Loading: {url}")
        await page.goto(url, wait_until="networkidle", timeout=60000)

        # Wait a bit for any additional API calls
        await asyncio.sleep(5)

        # Scroll to trigger lazy loading
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(3)

        # Debug: log what API calls we captured
        if api_responses:
            self._log(f"Captured {len(api_responses)} API responses")
            for resp in api_responses[:3]:  # Show first 3
                self._log(f"  - {resp['url'][:80]}...")

        return vehicles

    def parse_results(self, vehicles: List[dict]) -> List[CarListing]:
        """Parse vehicle data into CarListing objects."""
        listings = []

        for vehicle in vehicles:
            try:
                listing = CarListing.from_tesla(vehicle)
                # Only include if we have required fields
                if listing.vin and listing.year and listing.price and listing.mileage:
                    listings.append(listing)
            except Exception as e:
                self._log(f"  Warning: Failed to parse vehicle: {e}")
                continue

        return listings

    async def scrape_async(
        self,
        model: str = "m3",
        zip_code: str = "94025",
        range_miles: int = 100,
        max_results: Optional[int] = None,
    ) -> int:
        """
        Scrape Tesla inventory asynchronously.

        Args:
            model: Model code (m3, my, ms, mx)
            zip_code: ZIP code for location search
            range_miles: Search radius (0 = nationwide)
            max_results: Maximum results to fetch (None for all)

        Returns:
            Total number of listings scraped
        """
        total_scraped = 0

        self._log(f"Scraping Tesla {model.upper()} inventory...")
        self._log(f"Location: ZIP {zip_code}, Range: {'Nationwide' if range_miles == 0 else f'{range_miles} miles'}")

        async with async_playwright() as p:
            # Tesla uses aggressive bot detection (Akamai) - visible mode recommended
            if self.headless:
                self._log("Note: Tesla has strong bot detection. If blocked, try --visible mode.")

            # Try Chromium with anti-detection flags
            browser = await p.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled"],
            )

            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
            )

            page = await context.new_page()

            try:
                # Intercept API responses to get inventory data
                vehicles = await self._extract_from_api_intercept(
                    page, model, zip_code, range_miles
                )

                if not vehicles:
                    self._log("No vehicles found via API intercept, trying page extraction...")
                    # Fallback: try to extract from page HTML
                    content = await page.content()

                    # Check for Access Denied (Akamai block)
                    if "Access Denied" in content:
                        self._log("ERROR: Tesla blocked the request (Akamai bot detection)")
                        self._log("Try running with --visible flag to use a visible browser")
                        return 0

                    # Look for __NEXT_DATA__ script
                    next_data_match = re.search(
                        r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',
                        content,
                        re.DOTALL,
                    )
                    if next_data_match:
                        try:
                            data = json.loads(next_data_match.group(1))
                            self._log("Found __NEXT_DATA__")
                            # Navigate the Next.js structure
                            props = data.get("props", {}).get("pageProps", {})

                            # Try different possible paths
                            if "results" in props:
                                vehicles = props["results"]
                            elif "inventory" in props:
                                vehicles = props.get("inventory", {}).get("results", [])
                            elif "initialResults" in props:
                                vehicles = props["initialResults"]

                            # Also check for dehydratedState (React Query)
                            if not vehicles and "dehydratedState" in props:
                                queries = props["dehydratedState"].get("queries", [])
                                for q in queries:
                                    state = q.get("state", {}).get("data", {})
                                    if "results" in state:
                                        vehicles = state["results"]
                                        break
                        except json.JSONDecodeError as e:
                            self._log(f"Failed to parse __NEXT_DATA__: {e}")

                    # Try window objects via evaluate
                    if not vehicles:
                        try:
                            window_data = await page.evaluate("""
                                () => {
                                    // Check various possible data locations
                                    const locations = [
                                        window.__NEXT_DATA__?.props?.pageProps?.results,
                                        window.__NEXT_DATA__?.props?.pageProps?.inventory?.results,
                                        window.__PRELOADED_STATE__?.inventory?.results,
                                        window.tesla?.inventory?.results,
                                    ];
                                    for (const loc of locations) {
                                        if (loc && Array.isArray(loc)) return loc;
                                    }
                                    return [];
                                }
                            """)
                            if window_data:
                                vehicles = window_data
                        except Exception as e:
                            self._log(f"Failed to evaluate window data: {e}")

                self._log(f"Found {len(vehicles)} vehicles")

                if max_results and len(vehicles) > max_results:
                    vehicles = vehicles[:max_results]

                listings = self.parse_results(vehicles)
                inserted, skipped = self.db.insert_listings(listings)
                total_scraped = inserted

                self._log(f"Parsed {len(listings)} valid listings, {inserted} saved, {skipped} duplicates")

            finally:
                await browser.close()

        self._log(f"\nTotal scraped: {total_scraped} listings")
        self._log(f"Database: {self.db.db_path}")
        self._log(f"Total in DB: {self.db.get_listing_count()} records")
        self._log(f"Unique listings: {self.db.get_unique_listing_count()}")

        return total_scraped

    def scrape(
        self,
        model: str = "m3",
        zip_code: str = "94025",
        range_miles: int = 100,
        max_results: Optional[int] = None,
    ) -> int:
        """Synchronous wrapper for scrape_async."""
        return asyncio.run(
            self.scrape_async(model, zip_code, range_miles, max_results)
        )


def main():
    parser = argparse.ArgumentParser(
        description="Scrape Tesla used inventory to SQLite database"
    )
    parser.add_argument(
        "--model",
        "-m",
        default="m3",
        help="Model code: m3, my, ms, mx (default: m3)",
    )
    parser.add_argument(
        "--zip",
        "-z",
        default="94025",
        help="ZIP code for location search (default: 94025)",
    )
    parser.add_argument(
        "--range",
        "-r",
        type=int,
        default=100,
        help="Search radius in miles, 0 for nationwide (default: 100)",
    )
    parser.add_argument(
        "--db",
        "-d",
        default="cars.db",
        help="Output SQLite database file (default: cars.db)",
    )
    parser.add_argument(
        "--max",
        type=int,
        default=None,
        help="Maximum results to fetch (default: all)",
    )
    parser.add_argument(
        "--visible",
        "-v",
        action="store_true",
        help="Run browser in visible mode (not headless)",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress progress output",
    )

    args = parser.parse_args()

    scraper = TeslaScraper(
        db_path=args.db,
        headless=not args.visible,
        quiet=args.quiet,
    )

    try:
        scraper.scrape(
            model=args.model,
            zip_code=args.zip,
            range_miles=args.range,
            max_results=args.max,
        )
    except Exception as e:
        print(f"Error: {e}")
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
