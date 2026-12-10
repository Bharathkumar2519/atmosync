"""Telemetry message contract shared by simulator, consumer, and later stages. All data is SYNTHETIC."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TelemetryEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    event_id: str
    container_id: str = Field(min_length=3, max_length=32)
    event_ts: datetime
    temperature_c: float = Field(ge=-30.0, le=60.0, allow_inf_nan=False)
    humidity_pct: float = Field(ge=0.0, le=100.0, allow_inf_nan=False)
    vibration_g: float = Field(ge=0.0, le=20.0, allow_inf_nan=False)
    latitude: float = Field(ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float = Field(ge=-180.0, le=180.0, allow_inf_nan=False)
    commodity: str = Field(min_length=1, max_length=64)
    origin_market: str = Field(min_length=1, max_length=64)
    destination_market: str = Field(min_length=1, max_length=64)

    @field_validator("event_id")
    @classmethod
    def _event_id_is_uuid(cls, v: str) -> str:
        try:
            uuid.UUID(v)
        except ValueError as exc:
            raise ValueError("event_id must be a UUID") from exc
        return v.lower()

    @field_validator("event_ts")
    @classmethod
    def _ts_has_timezone(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("event_ts must include a timezone")
        return v.astimezone(timezone.utc)