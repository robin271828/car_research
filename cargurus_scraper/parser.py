"""Parse the search data embedded in CarGurus pages."""

import json
from typing import List, Optional

from .models import CarListing

MARKER = "window.__remixContext = "


def extract_search(html: str) -> Optional[dict]:
    """Return the search results object embedded in a page, or None if there is none."""
    start = html.find(MARKER)
    if start == -1:
        return None
    try:
        context, _ = json.JSONDecoder().raw_decode(html, start + len(MARKER))
    except json.JSONDecodeError:
        return None

    # The route name differs between /search and /Cars/l-... pages, so check them all.
    for route in context.get("state", {}).get("loaderData", {}).values():
        if isinstance(route, dict) and "tiles" in (route.get("search") or {}):
            return route["search"]
    return None


def parse_listings(search: dict) -> List[CarListing]:
    """Parse the listings of one results page, skipping ads and incomplete entries."""
    listings = []
    for tile in search["tiles"]:
        if not tile.get("type", "").startswith("LISTING"):
            continue
        listing = CarListing.from_cargurus(tile.get("data") or {})
        if listing.id and listing.year and listing.make and listing.model:
            listings.append(listing)
    return listings
