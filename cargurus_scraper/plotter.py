"""Plotting module for car listings with Pareto frontier analysis."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import matplotlib.pyplot as plt
import numpy as np


def load_listings(db_path: str, source: str = None) -> List[dict]:
    """Load latest listings from database, optionally filtered by source."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    # Get the most recent scrape for each listing
    if source:
        query = """
            SELECT *
            FROM listings
            WHERE (id, source, scraped_at) IN (
                SELECT id, source, MAX(scraped_at)
                FROM listings
                GROUP BY id, source
            )
            AND price IS NOT NULL
            AND year IS NOT NULL
            AND mileage IS NOT NULL
            AND source = ?
        """
        rows = conn.execute(query, (source,)).fetchall()
    else:
        query = """
            SELECT *
            FROM listings
            WHERE (id, source, scraped_at) IN (
                SELECT id, source, MAX(scraped_at)
                FROM listings
                GROUP BY id, source
            )
            AND price IS NOT NULL
            AND year IS NOT NULL
            AND mileage IS NOT NULL
        """
        rows = conn.execute(query).fetchall()
    conn.close()

    return [dict(row) for row in rows]


def calculate_age(year: int) -> float:
    """Calculate car age in years from model year."""
    current_year = datetime.now().year
    return current_year - year


def calculate_pareto_frontier(listings: List[dict]) -> List[dict]:
    """
    Find Pareto-optimal cars minimizing price, age, and mileage.

    A car is Pareto-optimal if no other car is strictly better
    in all three dimensions.
    """
    pareto_optimal = []

    for car in listings:
        dominated = False
        car_price = car["price"]
        car_age = calculate_age(car["year"])
        car_mileage = car["mileage"]

        for other in listings:
            if other["id"] == car["id"] and other.get("source") == car.get("source"):
                continue

            other_price = other["price"]
            other_age = calculate_age(other["year"])
            other_mileage = other["mileage"]

            # Check if 'other' dominates 'car'
            if (
                other_price <= car_price
                and other_age <= car_age
                and other_mileage <= car_mileage
                and (
                    other_price < car_price
                    or other_age < car_age
                    or other_mileage < car_mileage
                )
            ):
                dominated = True
                break

        if not dominated:
            pareto_optimal.append(car)

    return pareto_optimal


def get_trim_category(trim: str) -> str:
    """Categorize trim into standard groups.

    Handles both CarGurus and Tesla naming conventions:
    - CarGurus: "Long Range AWD", "RWD", "Performance AWD", "Standard Range Plus RWD"
    - Tesla: "Long Range All-Wheel Drive", "Standard Range Plus Rear-Wheel Drive",
             "Model 3 Rear-Wheel Drive", "Long Range All-Wheel Drive Performance"
    """
    if trim is None:
        return "other"

    trim_lower = trim.lower()

    # Performance variants (check first - "Long Range All-Wheel Drive Performance")
    if "performance" in trim_lower:
        return "performance"

    # Long Range variants
    if "long range" in trim_lower:
        return "long_range"

    # Mid Range (treat as long_range since it's closer to LR than SR)
    if "mid range" in trim_lower:
        return "long_range"

    # Standard Range / RWD variants
    # Includes: "RWD", "Standard Range Plus RWD", "Standard Plus RWD",
    #           "Standard Range Plus Rear-Wheel Drive", "Model 3 Rear-Wheel Drive"
    if any(pattern in trim_lower for pattern in [
        "standard",
        "rwd",
        "rear-wheel",
        "rear wheel",
    ]):
        return "standard_rwd"

    return "other"


TRIM_COLORS = {
    "long_range": "blue",
    "performance": "red",
    "standard_rwd": "green",
    "other": "gray",
}

TRIM_LABELS = {
    "long_range": "Long Range",
    "performance": "Performance",
    "standard_rwd": "Standard/RWD",
    "other": "Other",
}

SOURCE_COLORS = {
    "cargurus": "blue",
    "tesla": "red",
    "other": "gray",
}

SOURCE_LABELS = {
    "cargurus": "CarGurus",
    "tesla": "Tesla",
    "other": "Other",
}


def get_trim_color(trim: str) -> str:
    """Map trim names to colors."""
    return TRIM_COLORS[get_trim_category(trim)]


def get_source_category(source: str) -> str:
    """Get source category for coloring."""
    if source is None:
        return "other"
    source_lower = source.lower()
    if source_lower in SOURCE_COLORS:
        return source_lower
    return "other"


def calculate_trend_line(x: List[float], y: List[float]) -> Tuple[np.ndarray, np.ndarray]:
    """
    Calculate linear regression trend line.
    Returns (x_line, y_line) for plotting, or (None, None) if insufficient data.
    """
    if len(x) < 2:
        return None, None

    x_arr = np.array(x)
    y_arr = np.array(y)

    # Linear regression: y = mx + b
    coeffs = np.polyfit(x_arr, y_arr, 1)
    x_line = np.linspace(x_arr.min(), x_arr.max(), 100)
    y_line = np.polyval(coeffs, x_line)

    return x_line, y_line


def calculate_depreciation_rates(
    trim_data: dict,
) -> dict:
    """
    Calculate depreciation rates per mile and per year for each trim category.

    Returns dict with keys for each trim category containing:
        - dollars_per_mile: depreciation in dollars per mile
        - dollars_per_year: depreciation in dollars per year
        - slope_year: raw slope from price vs year regression ($/year in thousands)
        - slope_mileage: raw slope from price vs mileage regression ($/1k miles in thousands)
    """
    results = {}

    for cat in ["long_range", "performance", "standard_rwd"]:
        data = trim_data[cat]
        if len(data["years"]) < 3:
            continue

        # Price vs Year regression (prices in $k, years as-is)
        # slope is in $k per year
        years_arr = np.array(data["years"])
        mileages_arr = np.array(data["mileages"])  # in thousands
        prices_arr = np.array(data["prices"])  # in thousands

        # Depreciation per year (slope of price vs year)
        year_coeffs = np.polyfit(years_arr, prices_arr, 1)
        slope_year = year_coeffs[0]  # $k per year (positive means newer = more expensive)
        # Depreciation is negative of slope (older = cheaper means positive depreciation)
        dollars_per_year = -slope_year * 1000  # convert to actual dollars

        # Depreciation per mile (slope of price vs mileage)
        mileage_coeffs = np.polyfit(mileages_arr, prices_arr, 1)
        slope_mileage = mileage_coeffs[0]  # $k per 1k miles
        # Depreciation is negative of slope (more miles = cheaper means positive depreciation)
        dollars_per_mile = -slope_mileage * 1000 / 1000  # convert to $/mile

        results[cat] = {
            "dollars_per_mile": dollars_per_mile,
            "dollars_per_year": dollars_per_year,
            "slope_year": slope_year,
            "slope_mileage": slope_mileage,
        }

    return results


def plot_listings(
    listings: List[dict],
    pareto_cars: List[dict],
    warranty_year: int = None,
    warranty_miles: int = 100_000,
    output_path: str = None,
    miles_per_year: int = 10_000,
    color_by: str = "trim",
):
    """
    Create scatter plots with Pareto frontier and depreciation analysis.

    Top row: Price vs Year, Price vs Mileage
    Bottom row: Depreciation rates by category

    Args:
        color_by: "trim" to color by trim category, "source" to color by data source
    """
    if not listings:
        print("No listings to plot")
        return

    # Default warranty year: current year - 8
    if warranty_year is None:
        warranty_year = datetime.now().year - 8

    # Extract data
    prices = [car["price"] / 1000 for car in listings]  # in thousands
    years = [car["year"] for car in listings]
    mileages = [car["mileage"] / 1000 for car in listings]  # in thousands

    # Determine coloring based on color_by parameter
    if color_by == "source":
        categories = [get_source_category(car.get("source")) for car in listings]
        color_map = SOURCE_COLORS
        label_map = SOURCE_LABELS
        category_keys = ["cargurus", "tesla"]
    else:  # default to trim
        categories = [get_trim_category(car.get("trim")) for car in listings]
        color_map = TRIM_COLORS
        label_map = TRIM_LABELS
        category_keys = ["long_range", "performance", "standard_rwd"]

    colors = [color_map[cat] for cat in categories]

    # Group data by category for trend lines
    category_data = {cat: {"years": [], "mileages": [], "prices": []} for cat in color_map.keys()}
    for i, car in enumerate(listings):
        cat = categories[i]
        category_data[cat]["years"].append(years[i])
        category_data[cat]["mileages"].append(mileages[i])
        category_data[cat]["prices"].append(prices[i])

    # Pareto points
    pareto_ids = {(car["id"], car.get("source")) for car in pareto_cars}
    is_pareto = [
        (car["id"], car.get("source")) in pareto_ids for car in listings
    ]

    # Calculate depreciation rates for later use (only for trim mode)
    depreciation_rates = calculate_depreciation_rates(category_data) if color_by == "trim" else {}

    # Create figure with three subplots (2 on top, 1 on bottom)
    fig = plt.figure(figsize=(14, 10))
    ax1 = fig.add_subplot(2, 2, 1)
    ax2 = fig.add_subplot(2, 2, 2)
    ax3 = fig.add_subplot(2, 1, 2)
    title_suffix = f" (by {color_by.title()})" if color_by == "source" else ""
    fig.suptitle(f"Car Listings - Pareto Analysis{title_suffix}", fontsize=14, fontweight="bold")

    # --- Left plot: Price vs Year ---
    # Regular points
    for i, car in enumerate(listings):
        if not is_pareto[i]:
            ax1.scatter(
                years[i],
                prices[i],
                c=colors[i],
                alpha=0.6,
                s=50,
                edgecolors="white",
                linewidths=0.5,
            )

    # Pareto points (highlighted)
    pareto_years = [car["year"] for car in pareto_cars]
    pareto_prices = [car["price"] / 1000 for car in pareto_cars]

    ax1.scatter(
        pareto_years,
        pareto_prices,
        c="gold",
        s=150,
        marker="*",
        edgecolors="black",
        linewidths=1,
        zorder=5,
        label="Pareto Optimal",
    )

    # Sort pareto points by year for connecting line
    if pareto_cars:
        sorted_pareto = sorted(zip(pareto_years, pareto_prices))
        sorted_years, sorted_prices = zip(*sorted_pareto)
        ax1.plot(sorted_years, sorted_prices, "gold", alpha=0.5, linewidth=2, zorder=4)

    # Warranty limit line (e.g., 2017 for 8-year warranty in 2025)
    ax1.axvline(
        x=warranty_year,
        color="red",
        linestyle="--",
        linewidth=2,
        label=f"{warranty_year} warranty limit",
    )

    # Trend lines for each category (Price vs Year)
    for cat in category_keys:
        data = category_data[cat]
        if len(data["years"]) >= 3:  # Need at least 3 points for meaningful trend
            x_line, y_line = calculate_trend_line(data["years"], data["prices"])
            if x_line is not None:
                ax1.plot(
                    x_line, y_line,
                    color=color_map[cat],
                    linestyle="--",
                    linewidth=1.5,
                    alpha=0.5,
                    zorder=3,
                )

    ax1.set_xlabel("Model Year", fontsize=11)
    ax1.set_ylabel("Price ($k)", fontsize=11)
    ax1.set_title("Price vs Year")
    ax1.legend(loc="upper left")
    ax1.grid(True, alpha=0.3)
    # Make x-axis show integer years
    ax1.xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    # --- Right plot: Price vs Mileage ---
    # Regular points
    for i, car in enumerate(listings):
        if not is_pareto[i]:
            ax2.scatter(
                mileages[i],
                prices[i],
                c=colors[i],
                alpha=0.6,
                s=50,
                edgecolors="white",
                linewidths=0.5,
            )

    # Pareto points (highlighted)
    pareto_mileages = [car["mileage"] / 1000 for car in pareto_cars]

    ax2.scatter(
        pareto_mileages,
        pareto_prices,
        c="gold",
        s=150,
        marker="*",
        edgecolors="black",
        linewidths=1,
        zorder=5,
        label="Pareto Optimal",
    )

    # Sort pareto points by mileage for connecting line
    if pareto_cars:
        sorted_pareto = sorted(zip(pareto_mileages, pareto_prices))
        sorted_mileages, sorted_prices = zip(*sorted_pareto)
        ax2.plot(
            sorted_mileages, sorted_prices, "gold", alpha=0.5, linewidth=2, zorder=4
        )

    # Warranty limit line (100k miles)
    ax2.axvline(
        x=warranty_miles / 1000,
        color="red",
        linestyle="--",
        linewidth=2,
        label=f"{warranty_miles // 1000}k mi warranty limit",
    )

    # Trend lines for each category (Price vs Mileage)
    for cat in category_keys:
        data = category_data[cat]
        if len(data["mileages"]) >= 3:  # Need at least 3 points for meaningful trend
            x_line, y_line = calculate_trend_line(data["mileages"], data["prices"])
            if x_line is not None:
                ax2.plot(
                    x_line, y_line,
                    color=color_map[cat],
                    linestyle="--",
                    linewidth=1.5,
                    alpha=0.5,
                    zorder=3,
                )

    ax2.set_xlabel("Mileage (k miles)", fontsize=11)
    ax2.set_ylabel("Price ($k)", fontsize=11)
    ax2.set_title("Price vs Mileage")
    ax2.legend(loc="upper right")
    ax2.grid(True, alpha=0.3)

    # --- Bottom plot: Depreciation Rates (only for trim mode) ---
    from matplotlib.lines import Line2D

    if depreciation_rates and color_by == "trim":
        cats_with_data = [cat for cat in category_keys if cat in depreciation_rates]
        x_positions = np.arange(len(cats_with_data))
        bar_width = 0.25

        # Calculate depreciation values - show as positive numbers (cost/loss)
        depreciation_per_mile = [abs(depreciation_rates[cat]["dollars_per_mile"]) for cat in cats_with_data]
        depreciation_per_year_age = [abs(depreciation_rates[cat]["dollars_per_year"]) for cat in cats_with_data]
        depreciation_per_year_total = [
            abs(depreciation_rates[cat]["dollars_per_year"]) + abs(depreciation_rates[cat]["dollars_per_mile"]) * miles_per_year
            for cat in cats_with_data
        ]

        # Create grouped bar chart
        colors_for_bars = [color_map[cat] for cat in cats_with_data]
        bars1 = ax3.bar(x_positions - bar_width, depreciation_per_mile, bar_width,
                        label="$/mile", color=colors_for_bars, alpha=0.5, hatch="//")
        bars2 = ax3.bar(x_positions, depreciation_per_year_age, bar_width,
                        label="$/year (age only)", color=colors_for_bars, alpha=0.7, hatch="\\\\")
        bars3 = ax3.bar(x_positions + bar_width, depreciation_per_year_total, bar_width,
                        label=f"$/year (age + {miles_per_year // 1000}k mi)", color=colors_for_bars, alpha=1.0,
                        edgecolor="black", linewidth=1)

        # Add value labels on bars
        for bars, values, fmt in [(bars1, depreciation_per_mile, "${:.2f}"),
                                   (bars2, depreciation_per_year_age, "${:,.0f}"),
                                   (bars3, depreciation_per_year_total, "${:,.0f}")]:
            for bar, val in zip(bars, values):
                height = bar.get_height()
                ax3.annotate(fmt.format(val),
                            xy=(bar.get_x() + bar.get_width() / 2, height),
                            xytext=(0, 3),
                            textcoords="offset points",
                            ha='center', va='bottom', fontsize=8, rotation=45)

        ax3.set_xlabel("Trim", fontsize=11)
        ax3.set_ylabel("Depreciation ($)", fontsize=11)
        ax3.set_title(f"Depreciation Rates by Trim (assuming {miles_per_year // 1000}k miles/year)")
        ax3.set_xticks(x_positions)
        ax3.set_xticklabels([label_map[cat] for cat in cats_with_data])
        ax3.legend(loc="upper right")
        ax3.grid(True, alpha=0.3, axis="y")
    elif color_by == "source":
        # For source mode, show listing counts by source
        cats_with_data = [cat for cat in category_keys if len(category_data[cat]["prices"]) > 0]
        x_positions = np.arange(len(cats_with_data))
        counts = [len(category_data[cat]["prices"]) for cat in cats_with_data]
        avg_prices = [np.mean(category_data[cat]["prices"]) if category_data[cat]["prices"] else 0 for cat in cats_with_data]
        avg_mileages = [np.mean(category_data[cat]["mileages"]) if category_data[cat]["mileages"] else 0 for cat in cats_with_data]

        colors_for_bars = [color_map[cat] for cat in cats_with_data]
        bars = ax3.bar(x_positions, counts, 0.5, color=colors_for_bars, alpha=0.8, edgecolor="black")

        # Add count labels
        for bar, count, avg_p, avg_m in zip(bars, counts, avg_prices, avg_mileages):
            height = bar.get_height()
            ax3.annotate(f"{count} listings\nAvg: ${avg_p:.0f}k\n{avg_m:.0f}k mi",
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha='center', va='bottom', fontsize=9)

        ax3.set_xlabel("Source", fontsize=11)
        ax3.set_ylabel("Number of Listings", fontsize=11)
        ax3.set_title("Listings by Source")
        ax3.set_xticks(x_positions)
        ax3.set_xticklabels([label_map[cat] for cat in cats_with_data])
        ax3.grid(True, alpha=0.3, axis="y")
    else:
        ax3.text(0.5, 0.5, "Insufficient data for analysis",
                 ha="center", va="center", transform=ax3.transAxes, fontsize=12)
        ax3.set_title("Analysis")

    # Build legend based on color_by mode
    if color_by == "source":
        legend_labels = [f"{label_map[cat]} (+ trend)" for cat in category_keys]
        legend_colors = [color_map[cat] for cat in category_keys]
    else:
        legend_labels = [f"{label_map[cat]} (+ trend)" for cat in category_keys] + ["Other"]
        legend_colors = [color_map[cat] for cat in category_keys] + ["gray"]

    final_handles = [
        Line2D([0], [0], color=c, marker="o", markersize=8, linestyle="--", linewidth=1.5, alpha=0.5)
        for c in legend_colors
    ]

    # Add color legend between top and bottom plots
    fig.legend(
        handles=final_handles,
        labels=legend_labels,
        loc="upper center",
        ncol=len(legend_labels),
        bbox_to_anchor=(0.5, 0.52),
    )

    plt.tight_layout()
    plt.subplots_adjust(top=0.93, hspace=0.35)

    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        print(f"Plot saved to {output_path}")
    else:
        plt.show()


def print_pareto_summary(pareto_cars: List[dict]):
    """Print summary of Pareto-optimal cars."""
    print(f"\n{'=' * 60}")
    print(f"PARETO-OPTIMAL CARS ({len(pareto_cars)} found)")
    print("=" * 60)

    # Sort by price
    sorted_cars = sorted(pareto_cars, key=lambda x: x["price"])

    for car in sorted_cars:
        age = calculate_age(car["year"])
        print(
            f"\n{car['year']} {car['make']} {car['model']} {car.get('trim', '')}"
        )
        print(f"  Price: ${car['price']:,}")
        print(f"  Mileage: {car['mileage']:,} mi")
        print(f"  Age: {age} years")
        print(f"  Location: {car.get('city', 'N/A')}")
        if car.get("url"):
            print(f"  URL: {car['url']}")


def main():
    parser = argparse.ArgumentParser(
        description="Plot car listings with Pareto frontier analysis"
    )
    parser.add_argument(
        "--db",
        "-d",
        default="cars.db",
        help="SQLite database file (default: cars.db)",
    )
    parser.add_argument(
        "--output",
        "-o",
        default=None,
        help="Output image file (e.g., plot.png). If not specified, shows interactive plot.",
    )
    current_year = datetime.now().year
    # Default: account for 2 years of ownership, so warranty expires at current_year + 2 - 8
    default_warranty_year = current_year + 2 - 8  # 2019 for 2025
    parser.add_argument(
        "--warranty-year",
        type=int,
        default=default_warranty_year,
        help=f"Oldest model year with warranty after 2yr ownership (default: {default_warranty_year})",
    )
    parser.add_argument(
        "--warranty-miles",
        type=int,
        default=100_000,
        help="Battery warranty mileage limit (default: 100000)",
    )
    parser.add_argument(
        "--miles-per-year",
        type=int,
        default=10_000,
        help="Expected miles driven per year for depreciation calc (default: 10000)",
    )
    parser.add_argument(
        "--source",
        "-s",
        default=None,
        help="Filter by source (e.g., 'cargurus', 'tesla'). Default: all sources.",
    )
    parser.add_argument(
        "--color-by",
        "-c",
        choices=["trim", "source"],
        default="trim",
        help="Color points by 'trim' (Long Range/Performance/Standard) or 'source' (CarGurus/Tesla). Default: trim.",
    )

    args = parser.parse_args()

    if not Path(args.db).exists():
        print(f"Error: Database file '{args.db}' not found")
        return 1

    # Load data
    source_msg = f" (source: {args.source})" if args.source else ""
    print(f"Loading listings from {args.db}{source_msg}...")
    listings = load_listings(args.db, source=args.source)
    print(f"Found {len(listings)} listings")

    if not listings:
        print("No listings found with valid price, year, and mileage")
        return 1

    # Calculate Pareto frontier
    pareto_cars = calculate_pareto_frontier(listings)
    print(f"Found {len(pareto_cars)} Pareto-optimal cars")

    # Print summary
    print_pareto_summary(pareto_cars)

    # Plot
    plot_listings(
        listings,
        pareto_cars,
        warranty_year=args.warranty_year,
        warranty_miles=args.warranty_miles,
        output_path=args.output,
        miles_per_year=args.miles_per_year,
        color_by=args.color_by,
    )

    return 0


if __name__ == "__main__":
    exit(main())
