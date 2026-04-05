"""CarGurus web scraper using Playwright."""

import asyncio
import random
import re
from typing import Optional
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from playwright.async_api import async_playwright, Page

from .cache import HtmlCache
from .database import Database
from .parser import PreflightParser


class ScraperError(Exception):
    """Base exception for scraper errors."""

    pass


class CaptchaDetected(ScraperError):
    """Raised when CAPTCHA is detected."""

    pass


class CarGurusScraper:
    """Scrape car listings from CarGurus."""

    def __init__(
        self,
        db_path: str = "cars.db",
        headless: bool = True,
        base_delay: float = 3.0,
        quiet: bool = False,
        cache_dir: Optional[str] = None,
    ):
        self.db = Database(db_path)
        self.headless = headless
        self.base_delay = base_delay
        self.quiet = quiet
        self.parser = PreflightParser()
        self.cache = HtmlCache(cache_dir) if cache_dir else None

    def _log(self, message: str):
        """Print message if not in quiet mode."""
        if not self.quiet:
            print(message)

    async def _check_captcha(self, page: Page) -> bool:
        """Check if CAPTCHA is present on page."""
        captcha_selectors = [
            'iframe[src*="recaptcha"]',
            'iframe[src*="hcaptcha"]',
            ".captcha-container",
            "#captcha",
            '[class*="captcha"]',
        ]
        for selector in captcha_selectors:
            element = await page.query_selector(selector)
            if element:
                return True
        return False

    async def _extract_preflight(self, page: Page) -> Optional[dict]:
        """Extract window.__PREFLIGHT__ data from page."""
        # Parse from HTML - the JS global isn't always accessible
        html = await page.content()
        return self.parser.extract_preflight_from_html(html)

    def _build_page_url(self, base_url: str, page_num: int) -> str:
        """Build URL for specific results page."""
        # Remove any existing page parameter and fragment
        parsed = urlparse(base_url)

        # Parse existing query params
        params = parse_qs(parsed.query)

        # Remove existing page params
        params.pop("resultsPage", None)
        params.pop("page", None)

        # Add new page param (CarGurus uses 1-indexed pages)
        if page_num > 1:
            params["resultsPage"] = [str(page_num)]

        # Rebuild query string (flatten lists)
        query_items = []
        for key, values in params.items():
            for value in values:
                query_items.append((key, value))
        new_query = urlencode(query_items)

        # Rebuild URL without fragment
        new_url = urlunparse((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            new_query,
            ""  # No fragment
        ))

        return new_url

    async def _human_delay(self):
        """Add random delay to appear more human-like."""
        delay = self.base_delay + random.uniform(0.5, 2.0)
        await asyncio.sleep(delay)

    def scrape_from_cache(self, url: str, max_pages: Optional[int] = None) -> int:
        """
        Scrape listings from cached HTML files.

        Args:
            url: Original CarGurus search URL (used to find cached files)
            max_pages: Maximum pages to process (None for all)

        Returns:
            Total number of listings scraped
        """
        if not self.cache:
            raise ScraperError("No cache directory configured")

        metadata = self.cache.load_metadata(url)
        if not metadata:
            raise ScraperError(f"No cached data found for URL: {url}")

        total_pages = metadata.get("total_pages", 0)
        if max_pages:
            total_pages = min(total_pages, max_pages)

        self._log(f"Processing {total_pages} cached pages from {metadata.get('scraped_at', 'unknown date')}")

        total_scraped = 0
        for page_num in range(1, total_pages + 1):
            html = self.cache.load_page(url, page_num)
            if not html:
                self._log(f"  Page {page_num}: cached file not found, skipping")
                continue

            preflight = self.parser.extract_preflight_from_html(html)
            if not preflight:
                self._log(f"  Page {page_num}: could not extract data")
                continue

            listings = self.parser.parse_listings(preflight, url)
            inserted, skipped = self.db.insert_listings(listings)
            total_scraped += inserted

            self._log(
                f"  Page {page_num}: {len(listings)} found, {inserted} saved, {skipped} duplicates"
            )

        self._log(f"\nTotal scraped: {total_scraped} listings")
        self._log(f"Database: {self.db.db_path}")
        self._log(f"Total in DB: {self.db.get_listing_count()} records")
        self._log(f"Unique listings: {self.db.get_unique_listing_count()}")

        return total_scraped

    async def scrape(self, url: str, max_pages: Optional[int] = None) -> int:
        """
        Scrape listings from CarGurus URL.

        Args:
            url: CarGurus search URL with filters applied
            max_pages: Maximum pages to scrape (None for all)

        Returns:
            Total number of listings scraped
        """
        total_scraped = 0

        async with async_playwright() as p:
            # Launch browser with anti-detection settings
            browser = await p.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled"],
            )

            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                locale="en-US",
            )

            page = await context.new_page()

            try:
                # Load first page
                self._log(f"Loading: {url}")
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                # Give JS time to execute and populate __PREFLIGHT__
                await asyncio.sleep(3)

                # Check for CAPTCHA
                if await self._check_captcha(page):
                    if self.headless:
                        raise CaptchaDetected(
                            "CAPTCHA detected. Run with --visible flag to solve manually."
                        )
                    else:
                        self._log("CAPTCHA detected. Please solve it in the browser...")
                        input("Press Enter after solving CAPTCHA...")

                # Extract initial data
                html = await page.content()
                preflight = self.parser.extract_preflight_from_html(html)
                if not preflight:
                    raise ScraperError(
                        "Could not extract page data. Site structure may have changed."
                    )

                total_listings = self.parser.get_total_listings(preflight)
                page_size = self.parser.get_page_size(preflight)
                total_pages = (
                    (total_listings + page_size - 1) // page_size
                    if page_size > 0
                    else 1
                )

                if max_pages:
                    total_pages = min(total_pages, max_pages)

                self._log(
                    f"Found {total_listings} listings across ~{total_pages} pages"
                )

                # Save metadata if caching
                if self.cache:
                    self.cache.save_metadata(url, total_pages, total_listings)
                    self._log(f"Caching to: {self.cache.cache_dir}")

                # Process all pages
                for page_num in range(1, total_pages + 1):
                    if page_num > 1:
                        page_url = self._build_page_url(url, page_num)
                        self._log(f"Loading page {page_num}/{total_pages}...")
                        await page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                        await asyncio.sleep(3)

                        # Check for CAPTCHA again
                        if await self._check_captcha(page):
                            if self.headless:
                                self._log(
                                    f"CAPTCHA detected on page {page_num}. Stopping."
                                )
                                break
                            else:
                                self._log("CAPTCHA detected. Please solve it...")
                                input("Press Enter after solving CAPTCHA...")

                        html = await page.content()
                        preflight = self.parser.extract_preflight_from_html(html)
                        if not preflight:
                            self._log(f"Could not extract data from page {page_num}")
                            continue

                    # Cache the HTML page
                    if self.cache:
                        self.cache.save_page(url, page_num, html)

                    # Parse and save listings
                    listings = self.parser.parse_listings(preflight, url)
                    inserted, skipped = self.db.insert_listings(listings)
                    total_scraped += inserted

                    self._log(
                        f"  Page {page_num}: {len(listings)} found, {inserted} saved, {skipped} duplicates"
                    )

                    # Delay between pages (except for last page)
                    if page_num < total_pages:
                        await self._human_delay()

            finally:
                await browser.close()

        self._log(f"\nTotal scraped: {total_scraped} listings")
        self._log(f"Database: {self.db.db_path}")
        self._log(f"Total in DB: {self.db.get_listing_count()} records")
        self._log(f"Unique listings: {self.db.get_unique_listing_count()}")

        return total_scraped
