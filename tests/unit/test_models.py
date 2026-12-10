import pytest
from pydantic import ValidationError

from common.models import TelemetryEvent


def test_valid_event(event_dict):
    ev = TelemetryEvent(**event_dict)
    assert ev.event_ts.tzinfo is not None


def test_naive_timestamp_rejected(event_dict):
    event_dict["event_ts"] = "2026-12-05T10:00:00"
    with pytest.raises(ValidationError):
        TelemetryEvent(**event_dict)


@pytest.mark.parametrize(
    "field,value",
    [("temperature_c", 999), ("temperature_c", float("nan")), ("humidity_pct", 120),
     ("humidity_pct", -1), ("vibration_g", -0.1), ("latitude", 91), ("longitude", 181)],
)
def test_out_of_range_rejected(event_dict, field, value):
    event_dict[field] = value
    with pytest.raises(ValidationError):
        TelemetryEvent(**event_dict)


def test_bad_uuid_rejected(event_dict):
    event_dict["event_id"] = "not-a-uuid"
    with pytest.raises(ValidationError):
        TelemetryEvent(**event_dict)


def test_extra_field_rejected(event_dict):
    event_dict["surprise"] = 1
    with pytest.raises(ValidationError):
        TelemetryEvent(**event_dict)