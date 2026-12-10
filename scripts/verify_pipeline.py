"""End-to-end acceptance checks for a completed run.
Run: python -m scripts.verify_pipeline --expected-rows 600 --containers 10"""
from __future__ import annotations

import argparse
import sys

from common.snowflake_conn import connect


def one(cur, sql):
    cur.execute(sql)
    return cur.fetchone()


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--expected-rows", type=int, required=True)
    p.add_argument("--containers", type=int, required=True)
    a = p.parse_args(argv)

    conn = connect()
    cur = conn.cursor()
    results = []

    def check(name, ok, detail):
        results.append((name, bool(ok), detail))

    try:
        raw, raw_distinct = one(cur, "SELECT COUNT(*), COUNT(DISTINCT EVENT_ID) FROM RAW.RAW_TELEMETRY")
        check("raw rows equal expected", raw == a.expected_rows, f"{raw} (expected {a.expected_rows})")
        check("raw event_ids unique", raw == raw_distinct, f"{raw_distinct} distinct of {raw}")

        (stg,) = one(cur, "SELECT COUNT(*) FROM STAGING.STG_TELEMETRY")
        check("staging keeps every raw row", stg == raw, f"{stg} of {raw}")

        active, healthy, at_risk, critical = one(
            cur, "SELECT active_containers, healthy_containers, at_risk_containers, critical_containers "
                 "FROM MARTS.MART_EXECUTIVE_SUMMARY")
        check("summary active equals containers", active == a.containers, f"{active} (expected {a.containers})")
        check("healthy + at risk + critical = active", healthy + at_risk + critical == active,
              f"{healthy} + {at_risk} + {critical} vs {active}")

        qmin, qmax = one(cur, "SELECT MIN(quality_remaining_pct), MAX(quality_remaining_pct) "
                              "FROM INTERMEDIATE.INT_SPOILAGE_READINGS")
        check("quality stays between 0 and 100", qmin >= 0 and qmax <= 100, f"min {qmin:.1f}, max {qmax:.1f}")

        for table in ("MARTS.MART_CONTAINER_HEALTH", "MARTS.MART_TELEMETRY_TIMESERIES", "MARTS.MART_PRICE_COMPARISON"):
            (n,) = one(cur, f"SELECT COUNT(*) FROM {table}")
            check(f"{table} has data", n > 0, f"{n} rows")

        (n_reco,) = one(cur, "SELECT COUNT(*) FROM MARTS.MART_ARBITRAGE_RECOMMENDATIONS")
        check("arbitrage model ran", True, f"{n_reco} recommendations (can legitimately be 0)")
    finally:
        cur.close()
        conn.close()

    failed = False
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
        failed = failed or not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())