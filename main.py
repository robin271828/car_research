#!/usr/bin/env python3
"""CarGurus web scraper - main entry point."""

import asyncio
import sys

from cargurus_scraper.cli import parse_args
from cargurus_scraper.scraper import CarGurusScraper, CaptchaDetected, ScraperError


def main():
    """Main entry point."""
    args = parse_args()

    scraper = CarGurusScraper(
        db_path=args.db,
        headless=not args.visible,
        base_delay=args.delay,
        quiet=args.quiet,
    )

    try:
        total = asyncio.run(scraper.scrape(args.url, max_pages=args.max_pages))
        return 0 if total > 0 else 1

    except CaptchaDetected as e:
        print(f"Error: {e}", file=sys.stderr)
        print("Tip: Run with --visible flag to solve CAPTCHA manually", file=sys.stderr)
        return 2

    except ScraperError as e:
        print(f"Scraper error: {e}", file=sys.stderr)
        return 1

    except KeyboardInterrupt:
        print("\nInterrupted by user")
        return 130

    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
