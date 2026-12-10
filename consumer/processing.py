"""Pure, Kafka-free validation logic (easy to unit test)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from pydantic import ValidationError

from common.models import TelemetryEvent
from consumer.dedupe import Deduplicator


@dataclass(frozen=True)
class RawMessage:
    value: bytes | None
    topic: str
    partition: int
    offset: int


@dataclass
class BatchResult:
    events: list[TelemetryEvent] = field(default_factory=list)
    dlq: list[dict] = field(default_factory=list)
    duplicates: int = 0


def _reason(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err["loc"]) or "body"
            parts.append(f"{loc}: {err['msg']}")
        return "; ".join(parts)[:500]
    return f"{type(exc).__name__}: {exc}"[:500]


def build_dlq_record(msg: RawMessage, reason: str) -> dict:
    payload = "" if msg.value is None else msg.value.decode("utf-8", errors="replace")[:4000]
    return {
        "reason": reason,
        "source_topic": msg.topic,
        "source_partition": msg.partition,
        "source_offset": msg.offset,
        "failed_at": datetime.now(timezone.utc).isoformat(),
        "raw_payload": payload,
    }


def classify_batch(messages: list[RawMessage], dedupe: Deduplicator) -> BatchResult:
    result = BatchResult()
    in_batch: set[str] = set()
    for m in messages:
        if m.value is None:
            result.dlq.append(build_dlq_record(m, "empty message"))
            continue
        try:
            ev = TelemetryEvent.model_validate_json(m.value)
        except Exception as exc:  # noqa: BLE001 - any parse failure must go to the DLQ
            result.dlq.append(build_dlq_record(m, _reason(exc)))
            continue
        if ev.event_id in in_batch or dedupe.contains(ev.event_id):
            result.duplicates += 1
            continue
        in_batch.add(ev.event_id)
        result.events.append(ev)
    return result