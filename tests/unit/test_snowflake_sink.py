import json

import pytest

from common.models import TelemetryEvent
from consumer.snowflake_sink import SnowflakeSink


class FakeCursor:
    def __init__(self, log, fail_on=None):
        self.log, self.fail_on = log, fail_on

    def execute(self, sql, *a):
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("boom")
        self.log.append(("execute", sql.split()[0]))

    def executemany(self, sql, rows):
        self.log.append(("executemany", len(rows), rows[0][2].tzinfo))

    def close(self):
        pass


class FakeConn:
    def __init__(self, fail_on=None):
        self.log, self.closed, self.fail_on = [], False, fail_on

    def cursor(self):
        return FakeCursor(self.log, self.fail_on)

    def close(self):
        self.closed = True


def make_event(event_dict):
    return TelemetryEvent(**event_dict)


def test_write_sequence_and_naive_timestamp(event_dict):
    conn = FakeConn()
    sink = SnowflakeSink(connect_fn=lambda: conn)
    sink.write([make_event(event_dict)])
    steps = [s[0:2] for s in conn.log]
    assert steps == [("execute", "CREATE"), ("execute", "TRUNCATE"), ("executemany", 1), ("execute", "MERGE")]
    assert conn.log[2][2] is None  # tz stripped before binding to TIMESTAMP_NTZ


def test_empty_batch_does_not_connect():
    called = []
    sink = SnowflakeSink(connect_fn=lambda: called.append(1))
    sink.write([])
    assert not called


def test_failure_closes_connection_and_reraises(event_dict):
    conn = FakeConn(fail_on="MERGE")
    sink = SnowflakeSink(connect_fn=lambda: conn)
    with pytest.raises(RuntimeError):
        sink.write([make_event(event_dict)])
    assert conn.closed