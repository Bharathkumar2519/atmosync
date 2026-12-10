"""Generates SYNTHETIC daily commodity prices (INR/kg) per market. NOT real market data.

Assumptions: base price per commodity is a made-up round number; each (market, commodity) pair gets a fixed
price level factor in [0.80, 1.30]; a +/-8% 30-day seasonal wave; and a mean-reverting daily random walk.
Run: python -m scripts.generate_prices --days 90
"""
from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

from common.reference_data import SEED_DIR, load_commodity_specs, load_markets

BASE_PRICE_INR_PER_KG = {"tomato": 30.0, "banana": 40.0, "mango": 80.0, "grapes": 90.0, "strawberry": 250.0}
FIELDS = ["price_date", "market", "commodity", "price_inr_per_kg"]


def generate_prices(end_date: date, days: int, seed: int) -> list[dict]:
    markets, specs = load_markets(), load_commodity_specs()
    missing = [c for c in specs if c not in BASE_PRICE_INR_PER_KG]
    if missing:
        raise KeyError(f"No base price defined for: {missing}")
    rng = random.Random(seed)
    rows: list[dict] = []
    for commodity in sorted(specs):
        base = BASE_PRICE_INR_PER_KG[commodity]
        phase = rng.uniform(0, 2 * math.pi)
        for market in sorted(markets):
            level = rng.uniform(0.80, 1.30)
            dev = 0.0
            for i in range(days):
                d = end_date - timedelta(days=days - 1 - i)
                dev = 0.9 * dev + rng.gauss(0, 0.025)
                seasonal = 1 + 0.08 * math.sin(2 * math.pi * i / 30 + phase)
                price = max(1.0, base * level * seasonal * math.exp(dev))
                rows.append({"price_date": d.isoformat(), "market": market,
                             "commodity": commodity, "price_inr_per_kg": round(price, 2)})
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--end-date", type=date.fromisoformat, default=date.today())
    p.add_argument("--out", type=Path, default=SEED_DIR / "commodity_prices.csv")
    a = p.parse_args()
    rows = generate_prices(a.end_date, a.days, a.seed)
    write_csv(rows, a.out)
    print(f"Wrote {len(rows)} SYNTHETIC price rows to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())