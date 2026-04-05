"""Data models for car listings."""

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional


@dataclass
class CarListing:
    """Represents a single car listing from CarGurus."""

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

    def to_dict(self) -> dict:
        """Convert to dictionary for database insertion."""
        return asdict(self)

    @classmethod
    def from_tile(cls, tile: dict, base_url: str = "") -> "CarListing":
        """Parse a CarGurus tile object into a CarListing."""

        def safe_get(d, *keys, default=None):
            """Safely navigate nested dictionaries."""
            for key in keys:
                if isinstance(d, dict):
                    d = d.get(key, default)
                else:
                    return default
            return d if d is not None else default

        # Build listing URL if we have an ID
        listing_id = tile.get("id")
        listing_url = None
        if listing_id:
            listing_url = f"https://www.cargurus.com/Cars/inventorylisting/viewDetailsFilterViewInventoryListing.action?listingId={listing_id}"

        return cls(
            id=listing_id,
            year=tile.get("carYear") or tile.get("year"),
            make=tile.get("makeName") or tile.get("make"),
            model=tile.get("modelName") or tile.get("model"),
            trim=tile.get("trimName") or tile.get("trim"),
            price=tile.get("price"),
            mileage=tile.get("mileage"),
            vin=tile.get("vin"),
            url=listing_url,
            imv_price=tile.get("expectedPrice") or tile.get("imvPrice"),
            deal_rating=tile.get("dealRating"),
            deal_score=tile.get("dealScore"),
            body_type=tile.get("bodyTypeName") or tile.get("bodyType"),
            drivetrain=tile.get("localizedDriveTrain") or tile.get("driveTrain") or tile.get("drivetrain"),
            transmission=tile.get("localizedTransmission") or tile.get("transmission"),
            fuel_type=tile.get("fuelType") or tile.get("localizedFuelType"),
            exterior_color=tile.get("exteriorColorName") or tile.get("exteriorColor"),
            interior_color=tile.get("interiorColorName") or tile.get("interiorColor"),
            battery_capacity=tile.get("batteryCapacity"),
            ev_range=tile.get("electricRange") or tile.get("evRange"),
            seller_name=safe_get(tile, "seller", "name")
            or tile.get("sellerName")
            or tile.get("dealerName"),
            city=safe_get(tile, "sellerLocation", "city")
            or safe_get(tile, "location", "city")
            or tile.get("sellerCity"),
            state=tile.get("sellerRegion")
            or safe_get(tile, "sellerLocation", "state")
            or safe_get(tile, "location", "state")
            or tile.get("sellerState"),
            distance_miles=tile.get("distanceMiles") or tile.get("distance"),
            source="cargurus",
            scraped_at=datetime.now(),
        )

    @classmethod
    def from_tesla(cls, vehicle: dict) -> "CarListing":
        """Parse a Tesla inventory API response into a CarListing."""
        # Tesla uses VIN as the unique ID
        vin = vehicle.get("VIN")

        # Build Tesla inventory URL
        listing_url = None
        if vin:
            listing_url = f"https://www.tesla.com/m3/order/{vin}"

        # Map model codes to full names
        model_map = {
            "m3": "Model 3",
            "my": "Model Y",
            "ms": "Model S",
            "mx": "Model X",
        }
        model_code = vehicle.get("Model", "").lower()
        model_name = model_map.get(model_code, vehicle.get("Model"))

        # Extract trim from TrimName or construct from options
        trim = vehicle.get("TrimName") or vehicle.get("TRIM", [None])[0]

        # Get odometer (Tesla uses "Odometer" field)
        odometer = vehicle.get("Odometer")
        if odometer is None:
            odometer = vehicle.get("odometer")

        # Get price (Tesla uses "Price" or "PurchasePrice")
        price = vehicle.get("Price") or vehicle.get("PurchasePrice")

        return cls(
            id=hash(vin) & 0x7FFFFFFF,  # Convert VIN to positive int ID
            year=vehicle.get("Year"),
            make="Tesla",
            model=model_name,
            trim=trim,
            price=price,
            mileage=odometer,
            vin=vin,
            url=listing_url,
            drivetrain=vehicle.get("ADL_OPTS", [None])[0] if vehicle.get("ADL_OPTS") else None,
            exterior_color=vehicle.get("PAINT", [None])[0] if vehicle.get("PAINT") else None,
            interior_color=vehicle.get("INTERIOR", [None])[0] if vehicle.get("INTERIOR") else None,
            city=vehicle.get("City"),
            state=vehicle.get("StateProvince") or vehicle.get("State"),
            fuel_type="Electric",
            source="tesla",
            scraped_at=datetime.now(),
        )
