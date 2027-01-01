"""Command-line interface: car-search cargurus | tesla | plot."""

import argparse
import asyncio
import sys

from playwright.async_api import Error as PlaywrightError

from . import plotter
from .scraper import CarGurusScraper, CaptchaDetected, ScraperError, build_search_url
from .tesla_scraper import TeslaScraper

MODELS = {"3": "m3", "y": "my", "s": "ms", "x": "mx"}


def model_code(value: str) -> str:
    """Accept 3, m3, "Model 3" and so on."""
    short = value.lower().replace(" ", "").replace("-", "")
    short = short.removeprefix("model").removeprefix("m")
    if short not in MODELS:
        raise argparse.ArgumentTypeError(f"unknown model {value!r}, use 3, y, s or x")
    return MODELS[short]


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="car-search",
        description="Collect used Tesla listings and find the best deals.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    database = argparse.ArgumentParser(add_help=False)
    database.add_argument(
        "-d", "--db", default="cars.db", help="SQLite database file (default: cars.db)"
    )

    collect = argparse.ArgumentParser(add_help=False, parents=[database])
    collect.add_argument(
        "-m", "--model", type=model_code, default="m3", help="3, y, s or x (default: 3)"
    )
    collect.add_argument("-z", "--zip", help="ZIP code to search around")
    collect.add_argument(
        "-r", "--range", type=int, default=100, help="miles, 0 for nationwide (default: 100)"
    )
    collect.add_argument("-q", "--quiet", action="store_true", help="print errors only")

    cargurus = commands.add_parser(
        "cargurus", parents=[collect], help="collect listings from CarGurus"
    )
    cargurus.add_argument(
        "-u", "--url", help="use this CarGurus results URL instead of --model/--zip/--range"
    )
    cargurus.add_argument("--max-pages", type=int, help="stop after this many pages")
    cargurus.add_argument(
        "--delay", type=float, default=3.0, help="seconds between pages (default: 3)"
    )
    cargurus.add_argument(
        "-v", "--visible", action="store_true", help="show the browser, to solve a CAPTCHA"
    )

    tesla = commands.add_parser(
        "tesla", parents=[collect], help="collect listings from tesla.com (often blocked)"
    )
    tesla.add_argument("--max", type=int, help="save at most this many listings")
    tesla.add_argument(
        "--headless", action="store_true", help="hide the browser (Tesla blocks this)"
    )

    plot = commands.add_parser("plot", parents=[database], help="list and plot the best deals")
    plot.add_argument("-o", "--output", help="save to this image instead of opening a window")
    plot.add_argument(
        "--warranty-year", type=int, help="oldest model year to buy (default: this year - 6)"
    )
    plot.add_argument(
        "--warranty-miles",
        type=int,
        default=100_000,
        help="battery warranty mileage limit (default: 100000)",
    )
    plot.add_argument(
        "--miles-per-year", type=int, default=10_000, help="miles you drive (default: 10000)"
    )
    plot.add_argument("-s", "--source", choices=["cargurus", "tesla"], help="only this source")
    plot.add_argument(
        "-c", "--color-by", choices=["trim", "source"], default="trim", help="default: trim"
    )
    return parser


def run(args: argparse.Namespace) -> int:
    if args.command == "plot":
        return plotter.run(
            args.db,
            output_path=args.output,
            warranty_year=args.warranty_year,
            warranty_miles=args.warranty_miles,
            miles_per_year=args.miles_per_year,
            source=args.source,
            color_by=args.color_by,
        )

    if args.command == "cargurus":
        url = args.url or build_search_url(args.model, args.zip, args.range)
        scraper = CarGurusScraper(args.db, not args.visible, args.delay, args.quiet)
        saved = asyncio.run(scraper.scrape(url, args.max_pages))
    else:
        scraper = TeslaScraper(args.db, args.headless, args.quiet)
        saved = asyncio.run(scraper.scrape(args.model, args.zip, args.range, args.max))

    if not saved:
        print("No listings found.", file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    parser = create_parser()
    args = parser.parse_args(argv)
    if args.command != "plot" and not args.zip and not getattr(args, "url", None):
        parser.error("--zip is required" + (" (or --url)" if args.command == "cargurus" else ""))

    try:
        return run(args)
    except CaptchaDetected as e:
        print(f"Error: {e} Run again with --visible to solve it.", file=sys.stderr)
        return 2
    except ScraperError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except PlaywrightError as e:
        if "Executable doesn't exist" in str(e):
            print(
                "Error: the browser is not installed. Run: uv run playwright install chromium",
                file=sys.stderr,
            )
        else:
            print(f"Browser error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
