"""HTML caching for offline scraping."""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse


class HtmlCache:
    """Cache HTML pages to disk for offline scraping."""

    def __init__(self, cache_dir: str = "cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _url_to_filename(self, url: str, page_num: int) -> str:
        """Generate a filename from URL and page number."""
        parsed = urlparse(url)
        # Use path and query to create a readable prefix
        path_part = parsed.path.replace("/", "_").strip("_")[:50]
        # Add hash of full URL for uniqueness
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        return f"{path_part}_{url_hash}_page{page_num:03d}.html"

    def _metadata_filename(self, url: str) -> str:
        """Generate metadata filename for a scrape session."""
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        return f"metadata_{url_hash}.json"

    def save_page(self, url: str, page_num: int, html: str) -> Path:
        """Save HTML content to cache."""
        filename = self._url_to_filename(url, page_num)
        filepath = self.cache_dir / filename
        filepath.write_text(html, encoding="utf-8")
        return filepath

    def save_metadata(self, url: str, total_pages: int, total_listings: int):
        """Save scrape session metadata."""
        metadata = {
            "url": url,
            "total_pages": total_pages,
            "total_listings": total_listings,
            "scraped_at": datetime.now().isoformat(),
        }
        filepath = self.cache_dir / self._metadata_filename(url)
        filepath.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    def load_page(self, url: str, page_num: int) -> Optional[str]:
        """Load HTML content from cache."""
        filename = self._url_to_filename(url, page_num)
        filepath = self.cache_dir / filename
        if filepath.exists():
            return filepath.read_text(encoding="utf-8")
        return None

    def load_metadata(self, url: str) -> Optional[dict]:
        """Load scrape session metadata."""
        filepath = self.cache_dir / self._metadata_filename(url)
        if filepath.exists():
            return json.loads(filepath.read_text(encoding="utf-8"))
        return None

    def has_cached_pages(self, url: str) -> bool:
        """Check if any cached pages exist for this URL."""
        return self.load_metadata(url) is not None

    def get_cached_page_count(self, url: str) -> int:
        """Count how many pages are cached for this URL."""
        count = 0
        page_num = 1
        while self.load_page(url, page_num) is not None:
            count += 1
            page_num += 1
        return count

    def list_cached_sessions(self) -> list[dict]:
        """List all cached scrape sessions."""
        sessions = []
        for filepath in self.cache_dir.glob("metadata_*.json"):
            try:
                metadata = json.loads(filepath.read_text(encoding="utf-8"))
                sessions.append(metadata)
            except (json.JSONDecodeError, IOError):
                continue
        return sorted(sessions, key=lambda x: x.get("scraped_at", ""), reverse=True)
