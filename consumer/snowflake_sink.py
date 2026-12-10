"""Idempotent Snowflake sink: batch -> temp table -> MERGE on EVENT_ID (re-delivered events never duplicate)."""
from __future__ import annotations

import logging

from common.models import TelemetryEvent

logger = logging.getLogger("atmosync.snowflake_sink")

COLUMNS = (
    "EVENT_ID", "CONTAINER_ID", "EVENT_TS", "TEMPERATURE_C", "HUMIDITY_PCT", "VIBRATION_G",
    "LATITUDE", "LONGITUDE", "COMMODITY", "ORIGIN_MARKET", "DESTINATION_MARKET",
)
CREATE_TEMP_SQL = "CREATE TEMPORARY TABLE IF NOT EXISTS TELEMETRY_BATCH LIKE RAW_TELEMETRY"
TRUNCATE_SQL = "TRUNCATE TABLE TELEMETRY_BATCH"
INSERT_SQL = (
    f"INSERT INTO TELEMETRY_BATCH ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join(['%s'] * len(COLUMNS))})"
)
MERGE_SQL = (
    "MERGE INTO RAW_TELEMETRY t USING TELEMETRY_BATCH s ON t.EVENT_ID = s.EVENT_ID "
    f"WHEN NOT MATCHED THEN INSERT ({', '.join(COLUMNS)}, INGESTED_AT) "
    f"VALUES ({', '.join('s.' + c for c in COLUMNS)}, s.INGESTED_AT)"
)


def _row(e: TelemetryEvent) -> tuple:
    return (
        e.event_id, e.container_id, e.event_ts.replace(tzinfo=None),  # naive UTC -> TIMESTAMP_NTZ
        e.temperature_c, e.humidity_pct, e.vibration_g, e.latitude, e.longitude,
        e.commodity, e.origin_market, e.destination_market,
    )


class SnowflakeSink:
    def __init__(self, connect_fn=None) -> None:
        if connect_fn is None:
            from common.snowflake_conn import connect as connect_fn
        self._connect_fn = connect_fn
        self._conn = None

    def _ensure(self):
        if self._conn is None:
            self._conn = self._connect_fn()
            cur = self._conn.cursor()
            try:
                cur.execute(CREATE_TEMP_SQL)
            finally:
                cur.close()
            logger.info("Connected to Snowflake")
        return self._conn

    def write(self, events: list[TelemetryEvent]) -> None:
        if not events:
            return
        rows = [_row(e) for e in events]
        try:
            conn = self._ensure()
            cur = conn.cursor()
            try:
                cur.execute(TRUNCATE_SQL)
                cur.executemany(INSERT_SQL, rows)
                cur.execute(MERGE_SQL)
            finally:
                cur.close()
            logger.info("Merged %d events into RAW_TELEMETRY", len(rows))
        except Exception:
            self.close()  # force a clean reconnect on the consumer's retry
            raise

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
            self._conn = None