"""Command-line interface for CarGurus scraper."""

import argparse


def create_parser() -> argparse.ArgumentParser:
    """Create and return the argument parser."""
    parser = argparse.ArgumentParser(
        description="Scrape CarGurus car listings to SQLite database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scrape Tesla Model 3 listings
  python main.py --url "https://www.cargurus.com/Cars/l-Used-Tesla-Model-3-d2475"

  # Scrape with custom database file
  python main.py --url "..." --db my_cars.db

  # Limit to first 3 pages (for testing)
  python main.py --url "..." --max-pages 3

  # Show browser window (for debugging or solving CAPTCHA)
  python main.py --url "..." --visible

  # Increase delay between pages
  python main.py --url "..." --delay 5.0
        """,
    )

    parser.add_argument(
        "--url",
        "-u",
        required=True,
        help="CarGurus search URL (apply filters on site, then copy URL)",
    )

    parser.add_argument(
        "--db",
        "-d",
        default="cars.db",
        help="Output SQLite database file (default: cars.db)",
    )

    parser.add_argument(
        "--max-pages",
        "-m",
        type=int,
        default=None,
        help="Maximum pages to scrape (default: all pages)",
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=3.0,
        help="Base delay between pages in seconds (default: 3.0)",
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

    return parser


def parse_args(args=None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = create_parser()
    return parser.parse_args(args)
