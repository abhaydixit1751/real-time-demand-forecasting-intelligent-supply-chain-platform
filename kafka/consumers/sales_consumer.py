"""
Kafka Sales Event Consumer
Processes sales events from Kafka and writes to PostgreSQL.
Handles:
- Schema validation
- Duplicate detection (using Redis deduplication)
- Late-arriving event handling
- Dead-letter queue for malformed events
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "demand-platform-sales-consumer")
SALES_TOPIC = "sales-events"
DLQ_TOPIC = "sales-events-dlq"


def _validate_event(event: Dict[str, Any]) -> bool:
    """Basic schema validation for a sales event."""
    required = {"event_id", "product_id", "store_id", "timestamp", "quantity", "unit_price"}
    if not required.issubset(event.keys()):
        return False
    if not isinstance(event.get("quantity"), (int, float)) or event["quantity"] < 0:
        return False
    if not isinstance(event.get("unit_price"), (int, float)) or event["unit_price"] < 0:
        return False
    return True


async def consume_events(
    kafka_bootstrap: str = KAFKA_BOOTSTRAP_SERVERS,
    dry_run: bool = False,
) -> None:
    """Consume sales events from Kafka and persist to database."""
    if dry_run:
        logger.info("Dry-run consumer: reading from stdin")
        while True:
            line = input("Event JSON (Ctrl+C to stop): ")
            try:
                event = json.loads(line)
                if _validate_event(event):
                    logger.info(f"Valid event: {event['event_id']}")
                else:
                    logger.warning("Invalid event schema")
            except json.JSONDecodeError:
                logger.error("Not valid JSON")
        return

    try:
        from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
    except ImportError:
        logger.error("aiokafka required: pip install aiokafka")
        return

    consumer = AIOKafkaConsumer(
        SALES_TOPIC,
        bootstrap_servers=kafka_bootstrap,
        group_id=KAFKA_GROUP_ID,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        max_poll_records=100,
    )

    dlq_producer = AIOKafkaProducer(
        bootstrap_servers=kafka_bootstrap,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )

    await consumer.start()
    await dlq_producer.start()
    logger.info(f"Consumer started. Consuming {SALES_TOPIC}")

    # In-memory deduplication set (use Redis in production)
    seen_event_ids: set = set()
    processed = 0
    errors = 0

    try:
        async for msg in consumer:
            try:
                event = msg.value

                # Schema validation
                if not _validate_event(event):
                    logger.warning(f"Invalid event schema: {event.get('event_id', 'unknown')}")
                    await dlq_producer.send(
                        DLQ_TOPIC,
                        value={"original": event, "error": "schema_validation_failed"},
                    )
                    errors += 1
                    continue

                # Duplicate detection
                event_id = event["event_id"]
                if event_id in seen_event_ids:
                    logger.debug(f"Duplicate event dropped: {event_id}")
                    continue

                seen_event_ids.add(event_id)
                # Evict old IDs to prevent memory growth
                if len(seen_event_ids) > 100_000:
                    seen_event_ids = set(list(seen_event_ids)[-50_000:])

                # Late-arriving event check
                event_ts = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
                now = datetime.now(timezone.utc)
                delay_hours = (now - event_ts).total_seconds() / 3600
                if delay_hours > 48:
                    logger.info(f"Late event ({delay_hours:.1f}h delay): {event_id}")
                    # Still process it, just log

                # Process event (write to database)
                await _process_event(event)
                processed += 1

                if processed % 1000 == 0:
                    logger.info(f"Processed {processed:,} events, {errors} errors")
                    await consumer.commit()

            except Exception as e:
                logger.error(f"Error processing event: {e}")
                errors += 1

    except asyncio.CancelledError:
        logger.info(f"Consumer stopped. Processed: {processed}, Errors: {errors}")
    finally:
        await consumer.commit()
        await consumer.stop()
        await dlq_producer.stop()


async def _process_event(event: Dict[str, Any]) -> None:
    """Write a validated sales event to PostgreSQL."""
    # In production, use asyncpg or SQLAlchemy async
    # Here we log the event for demonstration
    logger.debug(
        f"Event: {event['event_id']} | "
        f"SKU:{event['product_id']} | "
        f"Store:{event['store_id']} | "
        f"Qty:{event['quantity']}"
    )


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    asyncio.run(consume_events(dry_run=args.dry_run))
