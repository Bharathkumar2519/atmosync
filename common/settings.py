"""Environment-driven settings. Nothing secret is hardcoded; values come from .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def log_level() -> str:
    return os.getenv("LOG_LEVEL", "INFO").upper()


@dataclass(frozen=True)
class KafkaSettings:
    bootstrap_servers: str
    topic_telemetry: str
    topic_dlq: str
    topic_alerts: str
    consumer_group: str


@dataclass(frozen=True)
class SimSettings:
    num_containers: int
    interval_seconds: float
    seed: int
    step_minutes: float
    fault_multiplier: float


def kafka_settings() -> KafkaSettings:
    return KafkaSettings(
        bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        topic_telemetry=os.getenv("KAFKA_TOPIC_TELEMETRY", "atmosync.telemetry"),
        topic_dlq=os.getenv("KAFKA_TOPIC_DLQ", "atmosync.telemetry.dlq"),
        topic_alerts=os.getenv("KAFKA_TOPIC_ALERTS", "atmosync.alerts"),
        consumer_group=os.getenv("KAFKA_CONSUMER_GROUP", "atmosync-snowflake-loader"),
    )


def sim_settings() -> SimSettings:
    s = SimSettings(
        num_containers=int(os.getenv("SIM_NUM_CONTAINERS", "20")),
        interval_seconds=float(os.getenv("SIM_INTERVAL_SECONDS", "5")),
        seed=int(os.getenv("SIM_SEED", "42")),
        step_minutes=float(os.getenv("SIM_STEP_MINUTES", "5")),
        fault_multiplier=float(os.getenv("SIM_FAULT_MULTIPLIER", "1.0")),
    )
    if s.num_containers < 1 or s.interval_seconds < 0 or s.step_minutes <= 0 or s.fault_multiplier < 0:
        raise ValueError("Invalid SIM_* settings in .env (check containers, interval, step, fault multiplier)")
    return s