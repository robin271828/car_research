"""Data models for car listings."""

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

TESLA_MODEL_NAMES = {
    "m3": "Model 3",
    "my": "Model Y",
    "ms": "Model S",
    "mx": "Model X",
}


def _to_int(value: Any) -> Optional[int]:
    """Convert numbers and strings such as "310 mi" to int. None if there is no number."""
    if isinstance(value, (int, float)):
        return int(value)
    match = re.match(r"\s*([\d,]*\d)", value or "")
    return int(match.group(1).replace(",", "")) if match else None


@dataclass
class CarListing:
    """Represents a single car listing."""

    # Required fields
    id: int
    year: int
    make: str
    model: str
    price: int
    mileage: int

    # Optional fields
    trim: Optional[str] = None
    vin: Optional[str] = None
    url: Optional[str] = None

    # Pricing details
    imv_price: Optional[int] = None
    deal_rating: Optional[str] = None
    deal_score: Optional[float] = None

    # Vehicle specs
    body_type: Optional[str] = None
    drivetrain: Optional[str] = None
    transmission: Optional[str] = None
    fuel_type: Optional[str] = None
    exterior_color: Optional[str] = None
    interior_color: Optional[str] = None

    # EV specific
    battery_capacity: Optional[str] = None
    ev_range: Optional[int] = None

    # Location/Seller
    seller_name: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    distance_miles: Optional[float] = None

    # Metadata
    source: Optional[str] = None  # e.g., "cargurus", "autotrader", "cars.com"
    scraped_at: Optional[datetime] = None

    @classmethod
    def from_cargurus(cls, data: dict) -> "CarListing":
        """Parse the data of a CarGurus listing tile."""

        def section(name: str) -> dict:
            return data.get(name) or {}

        car = section("ontologyDto")
        price = section("priceDto")
        battery = section("evBatteryDto")
        seller = section("sellerDto")
        listing_id = data.get("id")

        return cls(
            id=listing_id,
            year=_to_int(car.get("carYear")),
            make=car.get("makeName"),
            model=car.get("modelName"),
            trim=car.get("trimName"),
            price=_to_int(price.get("current")),
            mileage=_to_int(section("mileage").get("value")),
            vin=data.get("vin"),
            url=f"https://www.cargurus.com/details/{listing_id}",
            imv_price=_to_int(data.get("imvPrice") or price.get("expected")),
            deal_rating=data.get("dealRating"),
            deal_score=data.get("dealScore"),
            body_type=car.get("bodyTypeName"),
            drivetrain=data.get("localizedDrivetrain"),
            transmission=data.get("transmission"),
            fuel_type=section("fuelDto").get("type"),
            exterior_color=section("exteriorColor").get("name"),
            interior_color=section("interiorColor").get("name"),
            battery_capacity=battery.get("capacity"),
            ev_range=_to_int(battery.get("range")),
            seller_name=seller.get("serviceProviderName"),
            city=seller.get("city"),
            state=seller.get("region"),
            distance_miles=data.get("distance"),
            source="cargurus",
            scraped_at=datetime.now(),
        )

    @classmethod
    def from_tesla(cls, vehicle: dict) -> "CarListing":
        """Parse a vehicle from Tesla's inventory API."""

        def first(name: str) -> Optional[str]:
            return (vehicle.get(name) or [None])[0]

        vin = vehicle.get("VIN") or ""
        model_code = (vehicle.get("Model") or "").lower()
        trim = vehicle.get("TrimName") or first("TRIM")
        drivetrain = None
        for name in ("All-Wheel Drive", "Rear-Wheel Drive"):
            if name in (trim or ""):
                drivetrain = name

        return cls(
            # Stable across runs, so that a car seen twice is recognised
            id=int(hashlib.sha256(vin.encode()).hexdigest()[:12], 16),
            year=_to_int(vehicle.get("Year")),
            make="Tesla",
            model=TESLA_MODEL_NAMES.get(model_code, vehicle.get("Model")),
            trim=trim,
            price=_to_int(vehicle.get("Price") or vehicle.get("PurchasePrice")),
            mileage=_to_int(vehicle.get("Odometer")),
            vin=vin,
            url=f"https://www.tesla.com/{model_code}/order/{vin}",
            drivetrain=drivetrain,
            exterior_color=first("PAINT"),
            interior_color=first("INTERIOR"),
            city=vehicle.get("City"),
            state=vehicle.get("StateProvince") or vehicle.get("State"),
            fuel_type="Electric",
            source="tesla",
            scraped_at=datetime.now(),
        )
