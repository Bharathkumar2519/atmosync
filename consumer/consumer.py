"""Validate -> dedupe -> DLQ bad messages -> write good ones -> commit offsets.
Run: python -m consumer.consumer --sink jsonl"""
from __future__ import annotations

import argparse
import json
import logging
import signal
import time

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer

from common.kafka_utils import wait_for_kafka
from common.log import setup_logging
from common.settings import PROJECT_ROOT, kafka_settings
from consumer.dedupe import Deduplicator
from consumer.processing import BatchResult, RawMessage, classify_batch
from consumer.sinks import JsonlSink, Sink

logger = logging.getLogger("atmosync.consumer")


def persist(result: BatchResult, sink: Sink, dlq_producer: Producer, dlq_topic: str, attempts: int = 3) -> None:
    """DLQ first, then sink. Retries with backoff; raises if all attempts fail (offsets stay uncommitted)."""
    dlq_sent = not result.dlq
    for attempt in range(1, attempts + 1):
        try:
            if not dlq_sent:
                for rec in result.dlq:
                    dlq_producer.produce(dlq_topic, value=json.dumps(rec).encode("utf-8"))
                remaining = dlq_producer.flush(15)
                if remaining:
                    raise RuntimeError(f"{remaining} DLQ messages not delivered")
                dlq_sent = True
            if result.events:
                sink.write(result.events)
            return
        except Exception as exc:  # noqa: BLE001
            logger.error("Persist attempt %d/%d failed: %s", attempt, attempts, exc)
            if attempt == attempts:
                raise
            time.sleep(2 ** attempt)


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AtmoSync telemetry consumer")
    p.add_argument("--sink", choices=["jsonl", "snowflake"], default="jsonl")
    p.add_argument("--batch-size", type=int, default=100)
    p.add_argument("--batch-timeout", type=float, default=2.0)
    p.add_argument("--max-messages", type=int, default=0, help="stop after N messages (0 = unlimited)")
    p.add_argument("--idle-exit", type=float, default=0, help="exit after N idle seconds (0 = never)")
    return p.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    ks = kafka_settings()
    kconsumer = Consumer(
        {
            "bootstrap.servers": ks.bootstrap_servers,
            "group.id": ks.consumer_group,
            "client.id": "atmosync-loader",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "session.timeout.ms": 30000,
        }
    )
    dlq_producer = Producer(
        {"bootstrap.servers": ks.bootstrap_servers, "client.id": "atmosync-dlq", "enable.idempotence": True}
    )
    try:
        wait_for_kafka(kconsumer, ks.topic_telemetry)
    except ConnectionError as exc:
        logger.error("%s", exc)
        kconsumer.close()
        return 1

    if args.sink == "snowflake":
        from consumer.snowflake_sink import SnowflakeSink
        sink: Sink = SnowflakeSink()
    else:
        sink = JsonlSink(PROJECT_ROOT / "data" / "out" / "stage2_telemetry.jsonl")
    kconsumer.subscribe([ks.topic_telemetry])
    dedupe = Deduplicator()

    stop = {"flag": False}

    def _handler(signum, frame):
        stop["flag"] = True

    signal.signal(signal.SIGINT, _handler)
    signal.signal(signal.SIGTERM, _handler)

    total = good = bad = dups = 0
    last_activity = time.monotonic()
    exit_code = 0
    logger.info("Consuming %s as group '%s'", ks.topic_telemetry, ks.consumer_group)
    try:
        while not stop["flag"]:
            msgs = kconsumer.consume(num_messages=args.batch_size, timeout=args.batch_timeout)
            raw: list[RawMessage] = []
            for m in msgs:
                if m.error():
                    if m.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    logger.error("Kafka error: %s", m.error())
                    if m.error().fatal():
                        raise KafkaException(m.error())
                    continue
                raw.append(RawMessage(m.value(), m.topic(), m.partition(), m.offset()))

            if not raw:
                if args.idle_exit and time.monotonic() - last_activity > args.idle_exit:
                    logger.info("Idle for %.0fs, exiting", args.idle_exit)
                    break
                continue

            last_activity = time.monotonic()
            result = classify_batch(raw, dedupe)
            persist(result, sink, dlq_producer, ks.topic_dlq)
            dedupe.add_many(e.event_id for e in result.events)
            kconsumer.commit(asynchronous=False)

            total += len(raw)
            good += len(result.events)
            bad += len(result.dlq)
            dups += result.duplicates
            logger.info("batch consumed=%d valid=%d dlq=%d dup=%d | totals consumed=%d valid=%d dlq=%d dup=%d",
                        len(raw), len(result.events), len(result.dlq), result.duplicates, total, good, bad, dups)
            if args.max_messages and total >= args.max_messages:
                break
    except Exception as exc:  # noqa: BLE001
        logger.critical("Fatal error, offsets NOT committed for the failing batch: %s", exc)
        exit_code = 1
    finally:
        kconsumer.close()
        sink.close()
    return exit_code


def main(argv=None) -> int:
    setup_logging()
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())