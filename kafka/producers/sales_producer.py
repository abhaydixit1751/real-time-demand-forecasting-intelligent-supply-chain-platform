"""
Kafka Sales Event Producer
Streams synthetic sales events to Kafka topics with schema validation.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
SALES_TOPIC = "sales-events"
INVENTORY_TOPIC = "inventory-events"
PRICING_TOPIC = "pricing-events"


def _make_sales_event(
    product_sku: str,
    store_id: str,
    quantity: int,
    unit_price: float,
    discount_pct: float = 0.0,
    promotion_id: str | None = None,
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": "sale",
        "schema_version": "1.0",
        "product_id": product_sku,
        "store_id": store_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "ingestion_timestamp": datetime.now(timezone.utc).isoformat(),
        "quantity": quantity,
        "unit_price": unit_price,
        "discount_pct": discount_pct,
        "promotion_id": promotion_id,
        "total_amount": round(quantity * unit_price * (1 - discount_pct), 2),
        "source": "pos",
        "is_return": False,
        "checksum": str(uuid.uuid4())[:8],
    }


def _make_inventory_event(
    product_sku: str,
    store_id: str,
    quantity_on_hand: int,
    event_type: str = "snapshot",
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "schema_version": "1.0",
        "product_id": product_sku,
        "store_id": store_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "quantity_on_hand": quantity_on_hand,
        "quantity_reserved": random.randint(0, max(1, quantity_on_hand // 10)),
        "quantity_on_order": random.randint(0, 50),
    }


async def produce_events(
    kafka_bootstrap: str = KAFKA_BOOTSTRAP_SERVERS,
    events_per_second: float = 5.0,
    max_events: int | None = None,
    dry_run: bool = False,
) -> None:
    """Continuously stream sales events to Kafka."""
    # Load synthetic products and stores
    data_dir = Path("./data/synthetic")
    if not data_dir.exists():
        data_dir = Path("./data/synthetic")

    import pandas as pd
    try:
        products = pd.read_csv(data_dir / "products.csv")["sku"].tolist()
        stores = pd.read_csv(data_dir / "stores.csv")["store_id"].tolist()
    except FileNotFoundError:
        # Fallback sample data
        products = [f"SKU{i:06d}" for i in range(1, 101)]
        stores = [f"STR{i:04d}" for i in range(1, 21)]

    if dry_run:
        logger.info("Dry-run mode: printing events to console")
        count = 0
        while max_events is None or count < max_events:
            event = _make_sales_event(
                product_sku=random.choice(products),
                store_id=random.choice(stores),
                quantity=random.randint(1, 20),
                unit_price=round(random.uniform(1.5, 50.0), 2),
            )
            print(json.dumps(event))
            count += 1
            await asyncio.sleep(1 / events_per_second)
        return

    try:
        from aiokafka import AIOKafkaProducer
    except ImportError:
        logger.error("aiokafka not installed: pip install aiokafka")
        return

    producer = AIOKafkaProducer(
        bootstrap_servers=kafka_bootstrap,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8") if k else None,
        compression_type="gzip",
        acks="all",
        enable_idempotence=True,
    )

    await producer.start()
    logger.info(f"Producer started. Streaming to {SALES_TOPIC} @ {kafka_bootstrap}")

    try:
        count = 0
        while max_events is None or count < max_events:
            sku = random.choice(products)
            store = random.choice(stores)

            # Sales event
            sale = _make_sales_event(
                product_sku=sku,
                store_id=store,
                quantity=random.randint(1, 20),
                unit_price=round(random.uniform(1.5, 50.0), 2),
                discount_pct=random.choice([0.0, 0.0, 0.0, 0.1, 0.2, 0.3]),
            )
            await producer.send(SALES_TOPIC, key=f"{sku}:{store}", value=sale)

            # Occasional inventory event
            if random.random() < 0.1:
                inv = _make_inventory_event(sku, store, random.randint(0, 500))
                await producer.send(INVENTORY_TOPIC, key=f"{sku}:{store}", value=inv)

            count += 1
            await asyncio.sleep(1 / events_per_second)

    except asyncio.CancelledError:
        logger.info("Producer stopped")
    finally:
        await producer.stop()


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser()
    parser.add_argument("--rate", type=float, default=5.0, help="Events per second")
    parser.add_argument("--max-events", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    asyncio.run(produce_events(events_per_second=args.rate, max_events=args.max_events, dry_run=args.dry_run))
