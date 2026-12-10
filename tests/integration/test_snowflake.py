import uuid

import pytest

from common.models import TelemetryEvent
from consumer.snowflake_sink import SnowflakeSink

pytestmark = pytest.mark.integration


@pytest.fixture
def conn():
    from common.snowflake_conn import connect
    try:
        c = connect()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Snowflake not configured/reachable: {exc}")
    yield c
    c.close()


def test_sink_is_idempotent(conn, event_dict):
    event_dict["event_id"] = str(uuid.uuid4())
    ev = TelemetryEvent(**event_dict)
    sink = SnowflakeSink()
    try:
        sink.write([ev])
        sink.write([ev])  # re-delivery must NOT create a duplicate
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM RAW_TELEMETRY WHERE EVENT_ID = %s", (ev.event_id,))
        assert cur.fetchone()[0] == 1
    finally:
        sink.close()
        cur = conn.cursor()
        cur.execute("DELETE FROM RAW_TELEMETRY WHERE EVENT_ID = %s", (ev.event_id,))
        cur.close()