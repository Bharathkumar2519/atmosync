"""Streams synthetic telemetry to Kafka.  Run: python -m simulator.producer"""
from __future__ import annotations

import argparse
import json
import logging
import signal
import time
from datetime import datetime, timedelta, timezone

from confluent_kafka import Producer

from common.kafka_utils import wait_for_kafka
from common.log import setup_logging
from common.settings import kafka_settings, sim_settings
from simulator.container_sim import build_fleet

logger = logging.getLogger("atmosync.producer")


class DeliveryStats:
    def __init__(self) -> None:
        self.ok = 0
        self.failed = 0

    def callback(self, err, msg) -> None:
        if err is not None:
            self.failed += 1
            logger.error("Delivery failed: %s", err)
        else:
            self.ok += 1


def send(producer: Producer, topic: str, key: str, value: bytes, stats: DeliveryStats) -> None:
    try:
        producer.produce(topic, key=key, value=value, on_delivery=stats.callback)
    except BufferError:
        producer.poll(1.0)
        producer.produce(topic, key=key, value=value, on_delivery=stats.callback)


def parse_args(argv=None) -> argparse.Namespace:
    sim = sim_settings()
    p = argparse.ArgumentParser(description="AtmoSync synthetic IoT telemetry producer")
    p.add_argument("--containers", type=int, default=sim.num_containers)
    p.add_argument("--interval", type=float, default=sim.interval_seconds, help="real seconds between ticks")
    p.add_argument("--step-minutes", type=float, default=sim.step_minutes, help="simulated minutes per tick")
    p.add_argument("--seed", type=int, default=sim.seed)
    p.add_argument("--fault-multiplier", type=float, default=sim.fault_multiplier)
    p.add_argument("--max-ticks", type=int, default=0, help="0 = run until Ctrl+C")
    p.add_argument("--inject-bad", action="store_true", help="send 2 invalid messages to test the DLQ")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging()
    if args.containers < 1 or args.interval < 0 or args.step_minutes <= 0:
        logger.error("Invalid arguments")
        return 1

    ks = kafka_settings()
    producer = Producer(
        {
            "bootstrap.servers": ks.bootstrap_servers,
            "client.id": "atmosync-simulator",
            "enable.idempotence": True,
            "acks": "all",
            "linger.ms": 50,
            "delivery.timeout.ms": 30000,
        }
    )
    try:
        wait_for_kafka(producer, ks.topic_telemetry)
    except ConnectionError as exc:
        logger.error("%s", exc)
        return 1

    fleet = build_fleet(args.containers, args.seed, args.fault_multiplier)
    stats = DeliveryStats()
    stop = {"flag": False}

    def _handler(signum, frame):
        stop["flag"] = True

    signal.signal(signal.SIGINT, _handler)
    signal.signal(signal.SIGTERM, _handler)

    sim_start = datetime.now(timezone.utc).replace(microsecond=0)
    logger.info(
        "Starting SYNTHETIC telemetry: %d containers, %.1fs/tick real, %.1f sim-min/tick, topic=%s",
        args.containers, args.interval, args.step_minutes, ks.topic_telemetry,
    )

    tick = 0
    while not stop["flag"]:
        now = sim_start + timedelta(minutes=args.step_minutes * tick)
        last = None
        for c in fleet:
            ev = c.step(now, args.step_minutes)
            send(producer, ks.topic_telemetry, ev.container_id, ev.model_dump_json().encode("utf-8"), stats)
            last = ev
        if args.inject_bad and tick == 0 and last is not None:
            send(producer, ks.topic_telemetry, "bad", b"this is not json", stats)
            bad = last.model_dump(mode="json")
            bad["event_id"] = "00000000-0000-4000-8000-000000000001"
            bad["temperature_c"] = 999
            send(producer, ks.topic_telemetry, "bad", json.dumps(bad).encode("utf-8"), stats)
            logger.warning("Injected 2 invalid messages (expect them in the DLQ)")
        producer.poll(0)
        tick += 1
        if tick == 1 or tick % 10 == 0:
            down = [c.container_id for c in fleet if c.compressor_steps_left > 0]
            logger.info("tick=%d sim_time=%s delivered=%d failed=%d compressor_down=%s",
                        tick, now.isoformat(), stats.ok, stats.failed, down or "none")
        if args.max_ticks and tick >= args.max_ticks:
            break
        time.sleep(args.interval)

    remaining = producer.flush(15)
    logger.info("Stopped. delivered=%d failed=%d undelivered=%d", stats.ok, stats.failed, remaining)
    return 0 if stats.failed == 0 and remaining == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())