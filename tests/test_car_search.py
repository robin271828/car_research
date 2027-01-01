"""Offline tests: parsing, URLs, storage and plotting."""

import json
import subprocess
import sys
from pathlib import Path

import matplotlib
import pytest

from cargurus_scraper import plotter
from cargurus_scraper.cli import main, model_code
from cargurus_scraper.database import Database
from cargurus_scraper.models import CarListing
from cargurus_scraper.parser import extract_search, parse_listings
from cargurus_scraper.scraper import build_page_url, build_search_url
from cargurus_scraper.tesla_scraper import parse_results

matplotlib.use("Agg")
EXAMPLES = Path(__file__).parent.parent / "examples"

TILE = {
    "id": 1,
    "vin": "TESTVIN",
    "distance": 12,
    "ontologyDto": {
        "makeName": "Tesla",
        "modelName": "Model 3",
        "carYear": "2021",
        "trimName": "Long Range AWD",
    },
    "priceDto": {"current": 21999, "expected": 23000},
    "mileage": {"value": 40123, "unit": "MILES"},
    "evBatteryDto": {"capacity": "75 kWh", "range": "310 mi"},
    "sellerDto": {"serviceProviderName": "Dealer", "city": "San Jose", "region": "CA"},
}
TESLA = {
    "VIN": "TESTVIN",
    "Model": "my",
    "Year": 2022,
    "TrimName": "Long Range All-Wheel Drive",
    "Price": 27000,
    "Odometer": 30000,
}


def page(tiles):
    context = {"state": {"loaderData": {"root": None, "routes/x": {"search": {"tiles": tiles}}}}}
    return f"<script>window.__remixContext = {json.dumps(context)};__remixContext.p = 1;</script>"


def test_parse_cargurus_page():
    html = page([{"type": "LISTING_USED_STANDARD", "data": TILE}, {"type": "SEO_PRECISION_TILE"}])
    (car,) = parse_listings(extract_search(html))
    assert (car.year, car.price, car.mileage, car.ev_range) == (2021, 21999, 40123, 310)
    assert (car.model, car.trim, car.city, car.state) == (
        "Model 3", "Long Range AWD", "San Jose", "CA",
    )


def test_page_without_results():
    assert extract_search("<html>Access Denied</html>") is None


def test_page_url_keeps_filters():
    url = build_search_url("my", "95051", 50)
    assert "m112%2Fd3044" in url
    assert "isDeliveryEnabled=false" in url
    assert "distance=50000" in build_search_url("my", "95051", 0)
    assert build_page_url(url + "&page=7#listing=1", 2) == url + "&page=2"
    assert build_page_url(url, 1) == url


def test_parse_tesla():
    (car,) = parse_results([TESLA, TESLA, {"VIN": "INCOMPLETE"}])
    assert car.url == "https://www.tesla.com/my/order/TESTVIN"
    assert car.drivetrain == "All-Wheel Drive"


def test_tesla_id_is_stable_between_runs():
    code = (
        "from cargurus_scraper.models import CarListing;"
        "print(CarListing.from_tesla({'VIN': 'TESTVIN'}).id)"
    )
    other = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert int(other.stdout) == CarListing.from_tesla(TESLA).id


def test_second_scrape_updates_price(tmp_path):
    db = tmp_path / "cars.db"
    for price in (27000, 26000):
        Database(db).insert_listings(parse_results([{**TESLA, "Price": price}]))
    (car,) = plotter.load_listings(db)
    assert car["price"] == 26000


@pytest.mark.parametrize("color_by", ["trim", "source"])
@pytest.mark.parametrize("name", ["tesla-model3-2025-12", "cargurus-model3-2025-11"])
def test_plot_examples(tmp_path, name, color_by):
    out = tmp_path / "plot.png"
    args = ["plot", "--db", str(EXAMPLES / f"{name}.db"), "-o", str(out), "-c", color_by]
    assert main(args) == 0
    assert out.stat().st_size > 10_000


@pytest.mark.parametrize("value", ["3", "m3", "Model 3", "model-3"])
def test_model_names(value):
    assert model_code(value) == "m3"


def test_zip_is_required():
    with pytest.raises(SystemExit):
        main(["cargurus"])
