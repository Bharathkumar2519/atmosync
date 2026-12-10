import uuid

import pytest


@pytest.fixture
def event_dict() -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "container_id": "CNT-0001",
        "event_ts": "2026-12-05T10:00:00Z",
        "temperature_c": 11.5,
        "humidity_pct": 92.0,
        "vibration_g": 0.2,
        "latitude": 17.385,
        "longitude": 78.4867,
        "commodity": "tomato",
        "origin_market": "Hyderabad",
        "destination_market": "Mumbai",
    }