"""Polls MARTS.MART_CONTAINER_HEALTH and alerts on newly critical containers.
Run: python -m alerts.alert_service --once [--dry-run]"""
from __future__ import annotations

import argparse
import logging
import signal
import time
import uuid
from datetime import datetime, timezone

from alerts.config import AlertSettings, load_alert_settings
from alerts.logic import Snapshot, format_message, format_subject, should_alert
from alerts.notifiers import dispatch
from common.log import setup_logging
from common.snowflake_conn import connect

logger = logging.getLogger("atmosync.alerts")

HEALTH_SQL = """
SELECT h.container_id, h.commodity, h.destination_market, h.risk_status, h.risk_score,
       h.temperature_c, h.humidity_pct, h.quality_remaining_pct, h.hours_to_spoilage,
       h.transit_hours_remaining, r.alternative_market, r.net_benefit_inr
FROM MARTS.MART_CONTAINER_HEALTH h
LEFT JOIN MARTS.MART_ARBITRAGE_RECOMMENDATIONS r ON r.container_id = h.container_id
WHERE h.is_active
ORDER BY h.risk_score DESC
"""
STATE_SQL = "SELECT CONTAINER_ID, LAST_STATUS, LAST_ALERTED_AT FROM ALERTS.ALERT_STATE"
UPSERT_STATE_SQL = """
MERGE INTO ALERTS.ALERT_STATE t
USING (SELECT %s AS CONTAINER_ID, %s AS LAST_STATUS, %s AS LAST_ALERTED_AT) s
ON t.CONTAINER_ID = s.CONTAINER_ID
WHEN MATCHED THEN UPDATE SET LAST_STATUS = s.LAST_STATUS,
    LAST_ALERTED_AT = COALESCE(s.LAST_ALERTED_AT, t.LAST_ALERTED_AT), UPDATED_AT = CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN INSERT (CONTAINER_ID, LAST_STATUS, LAST_ALERTED_AT)
    VALUES (s.CONTAINER_ID, s.LAST_STATUS, s.LAST_ALERTED_AT)
"""
LOG_SQL = ("INSERT INTO ALERTS.ALERT_LOG (ALERT_ID, CONTAINER_ID, RISK_STATUS, RISK_SCORE, MESSAGE, CHANNELS, DELIVERY_OK) "
           "VALUES (%s, %s, %s, %s, %s, %s, %s)")


def _f(v):
    return None if v is None else float(v)


def fetch_snapshots(cur) -> list[Snapshot]:
    cur.execute(HEALTH_SQL)
    return [
        Snapshot(r[0], r[1], r[2], r[3], float(r[4]), float(r[5]), float(r[6]), float(r[7]),
                 float(r[8]), float(r[9]), r[10], _f(r[11]))
        for r in cur.fetchall()
    ]


def fetch_state(cur) -> dict:
    cur.execute(STATE_SQL)
    return {r[0]: (r[1], r[2]) for r in cur.fetchall()}


def poll_once(conn, cfg: AlertSettings, dry_run: bool = False, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC, matches TIMESTAMP_NTZ
    cur = conn.cursor()
    stats = {"active": 0, "alerting_status": 0, "sent": 0, "suppressed": 0, "failed": 0}
    try:
        snapshots = fetch_snapshots(cur)
        state = fetch_state(cur)
        stats["active"] = len(snapshots)
        for s in snapshots:
            prev_status, last_alerted = state.get(s.container_id, (None, None))
            in_alert_status = s.risk_status in cfg.statuses
            stats["alerting_status"] += int(in_alert_status)
            alerted_at = None
            if should_alert(s.risk_status, prev_status, last_alerted, now, cfg.statuses, cfg.renotify_minutes):
                if dry_run:
                    logger.info("[dry-run] would alert: %s %s", s.container_id, s.risk_status)
                    stats["sent"] += 1
                    continue
                subject, body = format_subject(s), format_message(s)
                channels, ok = dispatch(cfg, subject, body, payload={"container_id": s.container_id,
                                        "risk_status": s.risk_status, "risk_score": s.risk_score, "message": body})
                cur.execute(LOG_SQL, (str(uuid.uuid4()), s.container_id, s.risk_status, s.risk_score,
                                      body[:2000], ",".join(channels), ok))
                if not ok:
                    stats["failed"] += 1
                    continue  # keep old state so the next poll retries
                alerted_at = now
                stats["sent"] += 1
            elif in_alert_status:
                stats["suppressed"] += 1
            if not dry_run:
                cur.execute(UPSERT_STATE_SQL, (s.container_id, s.risk_status, alerted_at))
    finally:
        cur.close()
    return stats


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="AtmoSync high-risk container alert service")
    p.add_argument("--once", action="store_true", help="poll one time and exit")
    p.add_argument("--dry-run", action="store_true", help="show what would be sent; change nothing")
    args = p.parse_args(argv)
    setup_logging()
    cfg = load_alert_settings()
    stop = {"flag": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    logger.info("Alert service started: statuses=%s renotify=%d min, channels: slack=%s email=%s kafka=%s",
                cfg.statuses, cfg.renotify_minutes, bool(cfg.slack_webhook_url),
                bool(cfg.smtp_host and cfg.email_to), cfg.publish_to_kafka)
    conn = None
    while True:
        try:
            if conn is None:
                conn = connect()
            stats = poll_once(conn, cfg, dry_run=args.dry_run)
            logger.info("poll done: %s", stats)
        except Exception as exc:  # noqa: BLE001
            logger.error("Poll failed: %s", exc)
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
                conn = None
            if args.once:
                return 1
        if args.once or stop["flag"]:
            break
        for _ in range(cfg.poll_seconds):
            if stop["flag"]:
                break
            time.sleep(1)
        if stop["flag"]:
            break
    if conn is not None:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())