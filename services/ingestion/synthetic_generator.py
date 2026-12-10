"""
Synthetic Retail Demand Data Generator
Generates realistic, reproducible retail sales data for the platform.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


# ── Configuration ──────────────────────────────────────────────────────────


@dataclass
class GeneratorConfig:
    seed: int = 42
    n_stores: int = 20
    n_warehouses: int = 5
    n_skus: int = 500
    n_categories: int = 20
    n_suppliers: int = 30
    days: int = 730  # 2 years of history
    start_date: str = "2023-01-01"
    output_dir: str = "./data/synthetic"
    # Demand parameters
    base_demand_min: float = 2.0
    base_demand_max: float = 150.0
    demand_noise_std: float = 0.15
    # Seasonality parameters
    enable_weekly_pattern: bool = True
    enable_yearly_seasonality: bool = True
    enable_holiday_effects: bool = True
    # Promotion parameters
    n_promotions: int = 50
    promotion_lift_range: Tuple[float, float] = (0.15, 0.80)
    # Pricing
    price_change_frequency: float = 0.02  # probability of price change per day


# ── US Holidays (simplified) ───────────────────────────────────────────────


US_HOLIDAYS = {
    "New Year's Day": (1, 1),
    "Valentine's Day": (2, 14),
    "St. Patrick's Day": (3, 17),
    "Easter": None,  # dynamic
    "Mother's Day": None,  # 2nd Sunday May
    "Memorial Day": None,  # last Monday May
    "Father's Day": None,  # 3rd Sunday June
    "Independence Day": (7, 4),
    "Labor Day": None,  # 1st Monday September
    "Halloween": (10, 31),
    "Thanksgiving": None,  # 4th Thursday November
    "Christmas Eve": (12, 24),
    "Christmas Day": (12, 25),
    "New Year's Eve": (12, 31),
}

STORE_REGIONS = [
    ("Northeast", ["New York", "Boston", "Philadelphia", "Hartford", "Providence"]),
    ("Southeast", ["Atlanta", "Miami", "Charlotte", "Tampa", "Orlando"]),
    ("Midwest", ["Chicago", "Detroit", "Columbus", "Indianapolis", "Milwaukee"]),
    ("Southwest", ["Dallas", "Houston", "Phoenix", "San Antonio", "Las Vegas"]),
    ("West", ["Los Angeles", "Seattle", "San Francisco", "Portland", "Denver"]),
]

CATEGORIES = [
    ("Beverages", ["Water", "Juice", "Soda", "Coffee", "Tea", "Energy Drinks", "Beer", "Wine"]),
    ("Dairy", ["Milk", "Cheese", "Yogurt", "Butter", "Cream", "Eggs"]),
    ("Bakery", ["Bread", "Rolls", "Muffins", "Cake", "Cookies", "Pastries"]),
    ("Produce", ["Apples", "Bananas", "Tomatoes", "Lettuce", "Carrots", "Potatoes"]),
    ("Meat", ["Chicken", "Beef", "Pork", "Fish", "Turkey", "Lamb"]),
    ("Frozen", ["Frozen Meals", "Ice Cream", "Frozen Vegetables", "Frozen Pizza"]),
    ("Snacks", ["Chips", "Nuts", "Popcorn", "Crackers", "Pretzels", "Candy"]),
    ("Personal Care", ["Shampoo", "Soap", "Toothpaste", "Deodorant", "Lotion"]),
    ("Household", ["Detergent", "Paper Towels", "Trash Bags", "Cleaning Spray", "Dish Soap"]),
    ("Electronics", ["Batteries", "Phone Chargers", "Earbuds", "USB Cables"]],
]


def _get_holidays_for_year(year: int) -> List[date]:
    holidays = []
    for name, fixed in US_HOLIDAYS.items():
        if fixed:
            try:
                holidays.append(date(year, fixed[0], fixed[1]))
            except ValueError:
                pass
    # Thanksgiving: 4th Thursday in November
    nov_1 = date(year, 11, 1)
    thursdays = [nov_1 + timedelta(days=i) for i in range(30) if (nov_1 + timedelta(days=i)).weekday() == 3]
    if len(thursdays) >= 4:
        holidays.append(thursdays[3])
    # Christmas Day
    holidays.append(date(year, 12, 25))
    return holidays


def _demand_seasonal_factor(d: date, category: str) -> float:
    """Return multiplicative seasonal factor for a date and category."""
    month = d.month
    dow = d.weekday()  # 0=Mon ... 6=Sun

    # Weekly pattern: weekends higher for most categories
    weekly = {0: 0.85, 1: 0.85, 2: 0.90, 3: 0.95, 4: 1.10, 5: 1.25, 6: 1.20}
    weekly_factor = weekly.get(dow, 1.0)

    # Yearly seasonality
    # Q4 boost for most categories
    if month in [11, 12]:
        seasonal = 1.3
    elif month in [6, 7, 8]:
        seasonal = 1.1 if category in ["Beverages", "Produce", "Frozen"] else 0.95
    elif month in [1, 2]:
        seasonal = 0.85
    else:
        seasonal = 1.0

    # Category-specific overrides
    if category == "Beverages" and month in [6, 7, 8]:
        seasonal = 1.4
    if category == "Bakery" and month == 12:
        seasonal = 1.5
    if category == "Electronics" and month == 12:
        seasonal = 1.8
    if category == "Personal Care" and month in [1, 2]:
        seasonal = 1.1

    return weekly_factor * seasonal


class SyntheticDataGenerator:
    def __init__(self, config: Optional[GeneratorConfig] = None):
        self.config = config or GeneratorConfig()
        self.rng = np.random.default_rng(self.config.seed)
        random.seed(self.config.seed)

        self.start_date = date.fromisoformat(self.config.start_date)
        self.end_date = self.start_date + timedelta(days=self.config.days - 1)
        self.dates = pd.date_range(self.start_date, self.end_date, freq="D")

        self.holidays: set[date] = set()
        for year in range(self.start_date.year, self.end_date.year + 1):
            self.holidays.update(_get_holidays_for_year(year))

        self.stores: Optional[pd.DataFrame] = None
        self.warehouses: Optional[pd.DataFrame] = None
        self.categories: Optional[pd.DataFrame] = None
        self.products: Optional[pd.DataFrame] = None
        self.promotions: Optional[pd.DataFrame] = None

        Path(self.config.output_dir).mkdir(parents=True, exist_ok=True)

    # ── Entity generators ──────────────────────────────────────────────────

    def generate_stores(self) -> pd.DataFrame:
        rows = []
        store_id = 1
        for region, cities in STORE_REGIONS:
            n = max(1, self.config.n_stores // len(STORE_REGIONS))
            for i in range(n):
                city = cities[i % len(cities)]
                rows.append({
                    "store_id": f"STR{store_id:04d}",
                    "name": f"{city} #{store_id}",
                    "region": region,
                    "city": city,
                    "state": "US",
                    "country": "US",
                    "latitude": float(self.rng.uniform(25, 48)),
                    "longitude": float(self.rng.uniform(-120, -70)),
                    "store_type": self.rng.choice(["superstore", "neighborhood", "express"], p=[0.3, 0.5, 0.2]),
                    "is_active": True,
                    "opened_at": (self.start_date - timedelta(days=int(self.rng.integers(100, 1000)))).isoformat(),
                })
                store_id += 1
                if store_id > self.config.n_stores:
                    break
            if store_id > self.config.n_stores:
                break

        self.stores = pd.DataFrame(rows[:self.config.n_stores])
        return self.stores

    def generate_warehouses(self) -> pd.DataFrame:
        rows = []
        for i in range(1, self.config.n_warehouses + 1):
            region = STORE_REGIONS[(i - 1) % len(STORE_REGIONS)][0]
            rows.append({
                "warehouse_id": f"WH{i:03d}",
                "name": f"Distribution Center {i}",
                "region": region,
                "city": f"Hub City {i}",
                "country": "US",
                "capacity_units": int(self.rng.integers(50000, 500000)),
                "is_active": True,
            })
        self.warehouses = pd.DataFrame(rows)
        return self.warehouses

    def generate_categories(self) -> pd.DataFrame:
        rows = []
        cat_id = 1
        for cat_name, subcats in CATEGORIES[:self.config.n_categories]:
            rows.append({
                "category_id": f"CAT{cat_id:03d}",
                "code": cat_name.upper().replace(" ", "_"),
                "name": cat_name,
                "parent_id": None,
                "level": 1,
            })
            parent_id = f"CAT{cat_id:03d}"
            cat_id += 1
            for sub in subcats[:3]:
                rows.append({
                    "category_id": f"CAT{cat_id:03d}",
                    "code": sub.upper().replace(" ", "_"),
                    "name": sub,
                    "parent_id": parent_id,
                    "level": 2,
                })
                cat_id += 1

        self.categories = pd.DataFrame(rows)
        return self.categories

    def generate_products(self) -> pd.DataFrame:
        if self.categories is None:
            self.generate_categories()

        leaf_cats = self.categories[self.categories["level"] == 2]
        if len(leaf_cats) == 0:
            leaf_cats = self.categories

        rows = []
        for i in range(1, self.config.n_skus + 1):
            cat_row = leaf_cats.iloc[(i - 1) % len(leaf_cats)]
            base_price = float(self.rng.uniform(1.5, 89.99))
            unit_cost = round(base_price * float(self.rng.uniform(0.35, 0.65)), 2)

            rows.append({
                "sku": f"SKU{i:06d}",
                "name": f"{cat_row['name']} Product {i}",
                "category_id": cat_row["category_id"],
                "category_name": cat_row["name"],
                "unit_of_measure": self.rng.choice(["each", "kg", "litre", "pack"], p=[0.5, 0.2, 0.15, 0.15]),
                "base_price": round(base_price, 2),
                "unit_cost": unit_cost,
                "weight_kg": round(float(self.rng.uniform(0.1, 10.0)), 2),
                "min_order_qty": int(self.rng.choice([1, 6, 12, 24], p=[0.5, 0.2, 0.2, 0.1])),
                "order_multiple": int(self.rng.choice([1, 6, 12], p=[0.6, 0.2, 0.2])),
                "lead_time_days": int(self.rng.integers(2, 21)),
                "is_active": True,
                # Demand profile
                "base_demand": float(self.rng.uniform(self.config.base_demand_min, self.config.base_demand_max)),
                "demand_volatility": float(self.rng.uniform(0.05, 0.4)),
                "is_seasonal": bool(self.rng.random() < 0.6),
                "is_promoted": bool(self.rng.random() < 0.4),
            })

        self.products = pd.DataFrame(rows)
        return self.products

    def generate_promotions(self) -> pd.DataFrame:
        if self.products is None:
            self.generate_products()

        rows = []
        for i in range(1, self.config.n_promotions + 1):
            promo_start = self.start_date + timedelta(days=int(self.rng.integers(0, self.config.days - 30)))
            duration = int(self.rng.integers(3, 21))
            promo_end = promo_start + timedelta(days=duration)

            # Choose affected products (1-10 SKUs)
            n_products = int(self.rng.integers(1, 10))
            affected_skus = self.products.sample(n=n_products, random_state=i)["sku"].tolist()

            rows.append({
                "promotion_id": f"PROMO{i:04d}",
                "code": f"PROMO{i:04d}",
                "name": f"Campaign {i}: {self.rng.choice(['Summer Sale', 'Weekend Deal', 'Clearance', 'Bundle Offer', 'Flash Sale'])}",
                "promotion_type": self.rng.choice(["discount", "bogo", "bundle"], p=[0.6, 0.2, 0.2]),
                "discount_pct": round(float(self.rng.uniform(0.05, 0.40)), 2),
                "start_date": promo_start.isoformat(),
                "end_date": promo_end.isoformat(),
                "affected_skus": json.dumps(affected_skus),
                "is_active": True,
            })

        self.promotions = pd.DataFrame(rows)
        return self.promotions

    # ── Sales generator ────────────────────────────────────────────────────

    def generate_sales(self) -> pd.DataFrame:
        """Generate daily sales transactions for all store-product combinations."""
        if self.stores is None:
            self.generate_stores()
        if self.products is None:
            self.generate_products()
        if self.promotions is None:
            self.generate_promotions()

        logger.info(
            f"Generating {self.config.days} days × {self.config.n_stores} stores × "
            f"{self.config.n_skus} SKUs (sampled)"
        )

        # Build a promotion lookup: (sku, date) -> discount_pct
        promo_lookup: Dict[str, Dict[date, float]] = {}
        for _, promo in self.promotions.iterrows():
            start = date.fromisoformat(promo["start_date"])
            end = date.fromisoformat(promo["end_date"])
            skus = json.loads(promo["affected_skus"])
            for sku in skus:
                if sku not in promo_lookup:
                    promo_lookup[sku] = {}
                d = start
                while d <= end:
                    promo_lookup[sku][d] = promo["discount_pct"]
                    d += timedelta(days=1)

        # Sample a subset of store-product pairs for performance
        # In production all pairs would be generated
        n_active_pairs = min(self.config.n_stores * self.config.n_skus, 2000)
        store_sample = self.stores.sample(
            n=min(self.config.n_stores, 20), replace=False, random_state=42
        )
        product_sample = self.products.sample(
            n=min(self.config.n_skus, 100), replace=False, random_state=42
        )

        rows = []
        transaction_id = 1

        for _, store in store_sample.iterrows():
            for _, product in product_sample.iterrows():
                # Store-product base demand varies by region and store type
                store_factor = {
                    "superstore": 1.3,
                    "neighborhood": 0.9,
                    "express": 0.5,
                }.get(store["store_type"], 1.0)

                base = product["base_demand"] * store_factor

                # Stockout periods (random)
                stockout_periods: set[date] = set()
                n_stockouts = int(self.rng.integers(0, 5))
                for _ in range(n_stockouts):
                    stockout_start = self.start_date + timedelta(days=int(self.rng.integers(0, self.config.days - 7)))
                    stockout_len = int(self.rng.integers(1, 8))
                    for j in range(stockout_len):
                        stockout_periods.add(stockout_start + timedelta(days=j))

                price = product["base_price"]

                for d in self.dates:
                    d_date = d.date()

                    # Skip stockout days
                    if d_date in stockout_periods:
                        continue

                    # Seasonal factor
                    seasonal = _demand_seasonal_factor(d_date, product["category_name"])

                    # Holiday effect
                    holiday_factor = 1.0
                    if d_date in self.holidays:
                        holiday_factor = 1.4

                    # Promotion
                    discount_pct = promo_lookup.get(product["sku"], {}).get(d_date, 0.0)
                    lift_min, lift_max = self.config.promotion_lift_range
                    promo_factor = 1 + discount_pct * float(self.rng.uniform(lift_min / 0.4, lift_max / 0.4)) if discount_pct > 0 else 1.0

                    # Price changes
                    if self.rng.random() < self.config.price_change_frequency:
                        price = round(product["base_price"] * float(self.rng.uniform(0.85, 1.15)), 2)

                    # Final demand
                    expected = base * seasonal * holiday_factor * promo_factor
                    noise = float(self.rng.normal(1.0, product["demand_volatility"]))
                    qty = max(0, int(np.round(expected * noise)))

                    if qty == 0:
                        continue

                    actual_price = price * (1 - discount_pct)

                    rows.append({
                        "transaction_id": f"TXN{transaction_id:010d}",
                        "product_sku": product["sku"],
                        "store_id": store["store_id"],
                        "transaction_date": d.isoformat(),
                        "quantity": qty,
                        "unit_price": round(actual_price, 2),
                        "discount_pct": round(discount_pct, 4),
                        "promotion_id": f"P{abs(hash(str((product['sku'], d_date))))%1000:04d}" if discount_pct > 0 else None,
                        "total_amount": round(qty * actual_price, 2),
                        "is_return": False,
                        "source": "pos",
                    })
                    transaction_id += 1

        sales_df = pd.DataFrame(rows)
        logger.info(f"Generated {len(sales_df):,} sales transactions")
        return sales_df

    def generate_inventory_snapshots(self) -> pd.DataFrame:
        """Generate current inventory levels for store-product pairs."""
        if self.stores is None:
            self.generate_stores()
        if self.products is None:
            self.generate_products()

        rows = []
        for _, store in self.stores.iterrows():
            for _, product in self.products.sample(n=min(len(self.products), 100), random_state=42).iterrows():
                safety_stock = int(product["base_demand"] * product["lead_time_days"] * 0.5)
                reorder_point = int(product["base_demand"] * product["lead_time_days"] * 1.2)
                max_stock = reorder_point * 4

                # Vary current inventory health
                health_scenario = self.rng.choice(["healthy", "low", "overstock"], p=[0.6, 0.25, 0.15])
                if health_scenario == "healthy":
                    qty = int(self.rng.integers(reorder_point + 1, max_stock))
                elif health_scenario == "low":
                    qty = int(self.rng.integers(0, reorder_point + 1))
                else:
                    qty = int(self.rng.integers(max_stock, max_stock * 2))

                rows.append({
                    "product_sku": product["sku"],
                    "store_id": store["store_id"],
                    "quantity_on_hand": qty,
                    "quantity_reserved": int(self.rng.integers(0, max(1, qty // 10))),
                    "quantity_on_order": int(self.rng.integers(0, reorder_point * 2)),
                    "reorder_point": reorder_point,
                    "safety_stock": safety_stock,
                    "max_stock": max_stock,
                    "unit_cost": product["unit_cost"],
                    "last_replenished_at": (date.today() - timedelta(days=int(self.rng.integers(0, 30)))).isoformat(),
                })

        return pd.DataFrame(rows)

    # ── Main generate and save ─────────────────────────────────────────────

    def generate_all(self) -> Dict[str, pd.DataFrame]:
        logger.info("Starting synthetic data generation...")
        datasets = {}

        datasets["stores"] = self.generate_stores()
        datasets["warehouses"] = self.generate_warehouses()
        datasets["categories"] = self.generate_categories()
        datasets["products"] = self.generate_products()
        datasets["promotions"] = self.generate_promotions()
        datasets["sales"] = self.generate_sales()
        datasets["inventory"] = self.generate_inventory_snapshots()

        self._save_all(datasets)
        self._print_summary(datasets)
        return datasets

    def _save_all(self, datasets: Dict[str, pd.DataFrame]) -> None:
        output = Path(self.config.output_dir)
        output.mkdir(parents=True, exist_ok=True)

        for name, df in datasets.items():
            path = output / f"{name}.csv"
            df.to_csv(path, index=False)
            logger.info(f"Saved {name}: {len(df):,} rows → {path}")

        # Save config
        config_path = output / "generation_config.json"
        config_dict = {k: v for k, v in vars(self.config).items() if not k.startswith("_")}
        config_dict["generated_at"] = datetime.now().isoformat()
        config_dict["start_date"] = self.config.start_date
        config_dict["end_date"] = self.end_date.isoformat()
        with open(config_path, "w") as f:
            json.dump(config_dict, f, indent=2, default=str)

    def _print_summary(self, datasets: Dict[str, pd.DataFrame]) -> None:
        print("\n" + "=" * 60)
        print("SYNTHETIC DATA GENERATION SUMMARY")
        print("=" * 60)
        for name, df in datasets.items():
            print(f"  {name:20s}: {len(df):>10,} rows, {len(df.columns):>3} columns")
        print(f"\n  Date range: {self.start_date} → {self.end_date}")
        print(f"  Output dir: {self.config.output_dir}")
        print("=" * 60)


# ── Database seeder ────────────────────────────────────────────────────────


def seed_database_from_csv(csv_dir: str = "./data/synthetic") -> None:
    """Load synthetic CSVs into PostgreSQL via psycopg2."""
    import psycopg2
    from pathlib import Path

    db_url = os.environ.get(
        "DATABASE_URL_SYNC",
        "postgresql://platform_user:platform_secret@localhost:5432/demand_platform",
    )

    csv_path = Path(csv_dir)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV directory not found: {csv_dir}")

    conn = psycopg2.connect(db_url)
    cur = conn.cursor()

    # Load stores
    stores_df = pd.read_csv(csv_path / "stores.csv")
    for _, row in stores_df.iterrows():
        cur.execute(
            """
            INSERT INTO stores (code, name, region, city, state, country, latitude, longitude, store_type, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (code) DO NOTHING
            """,
            (row["store_id"], row["name"], row["region"], row["city"],
             row.get("state", "US"), row["country"],
             row.get("latitude"), row.get("longitude"),
             row["store_type"], row["is_active"]),
        )

    # Load products (categories first)
    cats_df = pd.read_csv(csv_path / "categories.csv")
    cat_id_map: Dict[str, str] = {}
    for _, row in cats_df[cats_df["level"] == 1].iterrows():
        cur.execute(
            """
            INSERT INTO product_categories (code, name, level)
            VALUES (%s, %s, %s)
            ON CONFLICT (code) DO NOTHING
            RETURNING id
            """,
            (row["code"], row["name"], row["level"]),
        )
        result = cur.fetchone()
        if result:
            cat_id_map[row["category_id"]] = str(result[0])

    products_df = pd.read_csv(csv_path / "products.csv")
    for _, row in products_df.iterrows():
        cur.execute(
            """
            INSERT INTO products (sku, name, base_price, unit_cost, min_order_qty, order_multiple, lead_time_days, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (sku) DO NOTHING
            """,
            (row["sku"], row["name"], row["base_price"], row["unit_cost"],
             row["min_order_qty"], row["order_multiple"], row["lead_time_days"], row["is_active"]),
        )

    conn.commit()
    cur.close()
    conn.close()
    logger.info("Database seeded successfully")


# ── CLI ────────────────────────────────────────────────────────────────────


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Generate synthetic retail demand data")
    parser.add_argument("--stores", type=int, default=20)
    parser.add_argument("--skus", type=int, default=500)
    parser.add_argument("--days", type=int, default=730)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="./data/synthetic")
    parser.add_argument("--seed-db", action="store_true", help="Seed database after generation")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    config = GeneratorConfig(
        seed=args.seed,
        n_stores=args.stores,
        n_skus=args.skus,
        days=args.days,
        output_dir=args.output,
    )

    gen = SyntheticDataGenerator(config)
    datasets = gen.generate_all()

    if args.seed_db:
        seed_database_from_csv(args.output)
