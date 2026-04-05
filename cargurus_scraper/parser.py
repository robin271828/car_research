"""Parse CarGurus page data."""

import json
import re
from typing import List, Optional

from .models import CarListing


class PreflightParser:
    """Parse window.__PREFLIGHT__ data from CarGurus pages."""

    @staticmethod
    def extract_preflight_from_html(html: str) -> Optional[dict]:
        """Extract PREFLIGHT JSON from raw HTML."""
        # Look for window.__PREFLIGHT__ = {...}
        # The JSON ends with }; followed by whitespace and then another statement or script end
        pattern = r'window\.__PREFLIGHT__\s*=\s*(\{.*?\});\s*(?:window\.|</script>|\n\s*\n|\s*$)'
        match = re.search(pattern, html, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass

        # Alternative: find the start and balance braces
        start_marker = 'window.__PREFLIGHT__ = '
        start_idx = html.find(start_marker)
        if start_idx == -1:
            return None

        json_start = start_idx + len(start_marker)
        # Find balanced braces
        brace_count = 0
        json_end = json_start
        in_string = False
        escape_next = False

        for i, char in enumerate(html[json_start:], json_start):
            if escape_next:
                escape_next = False
                continue
            if char == '\\':
                escape_next = True
                continue
            if char == '"' and not escape_next:
                in_string = not in_string
                continue
            if in_string:
                continue
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0:
                    json_end = i + 1
                    break

        if json_end > json_start:
            try:
                return json.loads(html[json_start:json_end])
            except json.JSONDecodeError:
                pass

        return None

    @staticmethod
    def get_total_listings(preflight: dict) -> int:
        """Extract total listing count from PREFLIGHT data."""
        # Try different possible locations for total count
        if "totalListings" in preflight:
            return preflight["totalListings"]
        if "searchResults" in preflight:
            return preflight["searchResults"].get("totalListings", 0)
        if "listingSummary" in preflight:
            return preflight["listingSummary"].get("totalListings", 0)
        return 0

    @staticmethod
    def get_tiles(preflight: dict) -> List[dict]:
        """Extract tiles (listings) array from PREFLIGHT data."""
        tiles = []

        # Try different possible locations for tiles
        raw_tiles = []
        if "tiles" in preflight:
            raw_tiles = preflight["tiles"]
        elif "searchResults" in preflight:
            raw_tiles = preflight["searchResults"].get("tiles", [])
        elif "listings" in preflight:
            raw_tiles = preflight["listings"]

        # Tiles have nested structure: {type: "LISTING_*", data: {...}}
        for tile in raw_tiles:
            tile_type = tile.get("type", "")
            if tile_type.startswith("LISTING"):
                # Extract the nested data object
                tile_data = tile.get("data", tile)
                tiles.append(tile_data)

        return tiles

    @staticmethod
    def get_page_size(preflight: dict) -> int:
        """Get the number of listings per page."""
        tiles = PreflightParser.get_tiles(preflight)
        return len(tiles) if tiles else 15  # Default to 15 if unknown

    @staticmethod
    def parse_listings(preflight: dict, base_url: str = "") -> List[CarListing]:
        """Parse all listings from PREFLIGHT data."""
        tiles = PreflightParser.get_tiles(preflight)
        listings = []

        for tile in tiles:
            try:
                listing = CarListing.from_tile(tile, base_url)
                # Only include listings with valid required fields
                if listing.id and listing.year and listing.make and listing.model:
                    listings.append(listing)
            except Exception:
                # Skip malformed tiles
                continue

        return listings
