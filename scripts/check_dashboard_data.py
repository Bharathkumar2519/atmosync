"""Verifies the tables the Superset dashboard reads are readable by the read-only BI role and contain data.
Run: python -m scripts.check_dashboard_data"""
from __future__ import annotations

import os
import sys

from common import settings  # noqa: F401  (loads .env first)

os.environ["SNOWFLAKE_ROLE"] = "ATMOSYNC_BI_ROLE"

from common.snowflake_conn import connect  # noqa: E402

CHECKS = [
    ("MARTS.MART_EXECUTIVE_SUMMARY", 1, ["ACTIVE_CONTAINERS", "HEALTHY_CONTAINERS", "AT_RISK_CONTAINERS",
                                         "CRITICAL_CONTAINERS", "REROUTING_OPPORTUNITIES",
                                         "SPOILAGE_DRIVEN_BENEFIT_INR", "TOTAL_POTENTIAL_BENEFIT_INR"]),
    ("MARTS.MART_CONTAINER_HEALTH", 1, ["CONTAINER_ID", "COMMODITY", "RISK_STATUS", "RISK_SCORE", "TEMPERATURE_C",
                                        "HUMIDITY_PCT", "QUALITY_REMAINING_PCT", "HOURS_TO_SPOILAGE",
                                        "TRANSIT_HOURS_REMAINING", "IS_ACTIVE"]),
    ("MARTS.MART_TELEMETRY_TIMESERIES", 1, ["CONTAINER_ID", "EVENT_TS", "TEMPERATURE_C", "HUMIDITY_PCT"]),
    ("MARTS.MART_PRICE_COMPARISON", 1, ["COMMODITY", "MARKET", "PRICE_INR_PER_KG"]),
    ("MARTS.MART_ARBITRAGE_RECOMMENDATIONS", 0, ["CONTAINER_ID", "CURRENT_DESTINATION", "ALTERNATIVE_MARKET",
                                                 "NET_BENEFIT_INR"]),
    ("ALERTS.ALERT_LOG", 0, ["CREATED_AT", "CONTAINER_ID", "RISK_STATUS", "CHANNELS"]),
]


def run_checks() -> dict:
    conn = connect()
    cur = conn.cursor()
    results = {}
    try:
        for table, min_rows, columns in CHECKS:
            problems, rows = [], None
            try:
                cur.execute(f"SELECT * FROM {table} LIMIT 0")
                have = {d[0].upper() for d in cur.description}
                missing = [c for c in columns if c not in have]
                if missing:
                    problems.append(f"missing columns {missing}")
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                rows = cur.fetchone()[0]
                if rows < min_rows:
                    problems.append(f"expected at least {min_rows} rows, found {rows}")
            except Exception as exc:  # noqa: BLE001
                problems.append(f"query failed: {exc}")
            results[table] = (problems, rows)
    finally:
        cur.close()
        conn.close()
    return results


def main() -> int:
    results = run_checks()
    failed = False
    for table, (problems, rows) in results.items():
        if problems:
            failed = True
            print(f"FAIL  {table}: {'; '.join(problems)}")
        else:
            print(f"PASS  {table}: rows={rows}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())