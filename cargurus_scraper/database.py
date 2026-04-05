"""SQLite database operations for storing car listings."""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List

from .models import CarListing


class Database:
    """SQLite database handler for car listings."""

    def __init__(self, db_path: str = "cars.db"):
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self):
        """Initialize database with schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS listings (
                    id INTEGER,
                    source TEXT,                     -- cargurus, autotrader, cars.com, etc.
                    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    url TEXT,

                    -- Vehicle info
                    year INTEGER,
                    make TEXT,
                    model TEXT,
                    trim TEXT,
                    vin TEXT,

                    -- Pricing
                    price INTEGER,
                    imv_price INTEGER,
                    deal_rating TEXT,
                    deal_score REAL,

                    -- Specs
                    mileage INTEGER,
                    drivetrain TEXT,
                    body_type TEXT,
                    transmission TEXT,
                    fuel_type TEXT,
                    exterior_color TEXT,
                    interior_color TEXT,

                    -- EV-specific
                    battery_capacity TEXT,
                    ev_range INTEGER,

                    -- Location
                    seller_name TEXT,
                    city TEXT,
                    state TEXT,
                    distance_miles REAL,

                    PRIMARY KEY (id, source, scraped_at)
                )
            """)

            # Create indexes for common queries
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_make_model ON listings(make, model)"
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_year ON listings(year)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_price ON listings(price)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_source ON listings(source)")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_scraped_at ON listings(scraped_at)"
            )
            conn.commit()

    def insert_listing(self, listing: CarListing) -> bool:
        """Insert a single listing. Returns True if inserted, False if duplicate."""
        with sqlite3.connect(self.db_path) as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO listings (
                        id, source, scraped_at, url, year, make, model, trim, vin,
                        price, imv_price, deal_rating, deal_score,
                        mileage, drivetrain, body_type, transmission, fuel_type,
                        exterior_color, interior_color, battery_capacity, ev_range,
                        seller_name, city, state, distance_miles
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        listing.id,
                        listing.source,
                        listing.scraped_at or datetime.now(),
                        listing.url,
                        listing.year,
                        listing.make,
                        listing.model,
                        listing.trim,
                        listing.vin,
                        listing.price,
                        listing.imv_price,
                        listing.deal_rating,
                        listing.deal_score,
                        listing.mileage,
                        listing.drivetrain,
                        listing.body_type,
                        listing.transmission,
                        listing.fuel_type,
                        listing.exterior_color,
                        listing.interior_color,
                        listing.battery_capacity,
                        listing.ev_range,
                        listing.seller_name,
                        listing.city,
                        listing.state,
                        listing.distance_miles,
                    ),
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def insert_listings(self, listings: List[CarListing]) -> tuple[int, int]:
        """Insert multiple listings. Returns (inserted_count, skipped_count)."""
        inserted = 0
        skipped = 0
        for listing in listings:
            if self.insert_listing(listing):
                inserted += 1
            else:
                skipped += 1
        return inserted, skipped

    def get_listing_count(self) -> int:
        """Get total number of listings in database."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM listings")
            return cursor.fetchone()[0]

    def get_unique_listing_count(self) -> int:
        """Get number of unique listing IDs in database."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(DISTINCT id) FROM listings")
            return cursor.fetchone()[0]
