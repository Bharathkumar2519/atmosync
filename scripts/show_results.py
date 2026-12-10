"""Prints the key dashboard tables as text.  Run: python -m scripts.show_results"""
from __future__ import annotations

from common.snowflake_conn import connect

QUERIES = {
    "EXECUTIVE SUMMARY": "SELECT * FROM MARTS.MART_EXECUTIVE_SUMMARY",
    "CONTAINER HEALTH (active containers)": """
        SELECT container_id, commodity, risk_status,
               ROUND(risk_score, 1) AS risk_score,
               ROUND(temperature_c, 1) AS temp_c,
               ROUND(quality_remaining_pct, 1) AS quality_pct,
               ROUND(hours_to_spoilage, 1) AS spoil_in_h,
               ROUND(transit_hours_remaining, 1) AS transit_h
        FROM MARTS.MART_CONTAINER_HEALTH
        WHERE is_active
        ORDER BY risk_score DESC""",
    "REROUTING RECOMMENDATIONS": """
        SELECT container_id, risk_status, current_destination, alternative_market,
               ROUND(net_benefit_inr) AS net_benefit_inr, is_spoilage_driven
        FROM MARTS.MART_ARBITRAGE_RECOMMENDATIONS
        ORDER BY net_benefit_inr DESC""",
}


def print_table(cur, sql: str) -> None:
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    widths = [max([len(c)] + [len(str(r[i])) for r in rows]) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
    for r in rows:
        print("  ".join(str(v).ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} rows)")


def main() -> int:
    conn = connect()
    cur = conn.cursor()
    try:
        for title, sql in QUERIES.items():
            print(f"\n=== {title} ===")
            print_table(cur, sql)
    finally:
        cur.close()
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())