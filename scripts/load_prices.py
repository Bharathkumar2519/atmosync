"""Full-refresh load of data/seed/commodity_prices.csv into RAW.RAW_COMMODITY_PRICES.  Run: python -m scripts.load_prices"""
from __future__ import annotations

import csv
import sys
from datetime import date

from common.reference_data import SEED_DIR, load_commodity_specs, load_markets
from common.snowflake_conn import connect

INSERT_SQL = ("INSERT INTO RAW_COMMODITY_PRICES (PRICE_DATE, MARKET, COMMODITY, PRICE_INR_PER_KG, SOURCE) "
              "VALUES (%s, %s, %s, %s, 'SYNTHETIC')")


def read_rows(path) -> list[tuple]:
    markets, specs = load_markets(), load_commodity_specs()
    out = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for n, r in enumerate(csv.DictReader(fh), start=2):
            try:
                price = float(r["price_inr_per_kg"])
                d = date.fromisoformat(r["price_date"])
            except (KeyError, ValueError) as exc:
                raise ValueError(f"Bad row at line {n}: {exc}") from exc
            if price <= 0 or r["market"] not in markets or r["commodity"] not in specs:
                raise ValueError(f"Invalid row at line {n}: {r}")
            out.append((d, r["market"], r["commodity"], price))
    if not out:
        raise ValueError("commodity_prices.csv has no rows. Run: python -m scripts.generate_prices")
    return out


def main() -> int:
    path = SEED_DIR / "commodity_prices.csv"
    rows = read_rows(path)
    conn = connect()
    cur = conn.cursor()
    try:
        cur.execute("TRUNCATE TABLE RAW_COMMODITY_PRICES")
        for i in range(0, len(rows), 1000):
            cur.executemany(INSERT_SQL, rows[i:i + 1000])
        cur.execute("SELECT COUNT(*), MIN(PRICE_DATE), MAX(PRICE_DATE) FROM RAW_COMMODITY_PRICES")
        count, lo, hi = cur.fetchone()
        print(f"Loaded {count} SYNTHETIC price rows ({lo} to {hi})")
        return 0 if count == len(rows) else 1
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())