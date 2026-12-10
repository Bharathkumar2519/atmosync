"""Deletes ALL synthetic demo data: RAW.RAW_TELEMETRY, ALERTS.ALERT_STATE and ALERTS.ALERT_LOG.
Run: python -m scripts.reset_telemetry [--yes]
Do not run while the consumer or alert service is running."""
from __future__ import annotations

import argparse
import sys

from common.snowflake_conn import connect

TABLES = ["RAW.RAW_TELEMETRY", "ALERTS.ALERT_STATE", "ALERTS.ALERT_LOG"]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = p.parse_args()
    if not args.yes:
        answer = input("This deletes ALL rows in " + ", ".join(TABLES) + " (synthetic data). Type YES to continue: ")
        if answer.strip() != "YES":
            print("Cancelled")
            return 1
    conn = connect()
    cur = conn.cursor()
    try:
        for table in TABLES:
            cur.execute(f"TRUNCATE TABLE {table}")
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            print(f"{table} rows now: {cur.fetchone()[0]}")
    finally:
        cur.close()
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())