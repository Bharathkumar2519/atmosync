"""Loads market and commodity reference data (single source of truth: data/seed/*.csv)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

from common.settings import PROJECT_ROOT

SEED_DIR = PROJECT_ROOT / "data" / "seed"


@dataclass(frozen=True)
class Market:
    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class CommoditySpec:
    name: str
    temp_min_c: float
    temp_max_c: float
    humidity_min_pct: float
    humidity_max_pct: float


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Missing reference file: {path}")
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def load_markets(path: Path | None = None) -> dict[str, Market]:
    out: dict[str, Market] = {}
    for r in _rows(path or SEED_DIR / "markets.csv"):
        out[r["market"]] = Market(r["market"], float(r["latitude"]), float(r["longitude"]))
    if len(out) < 2:
        raise ValueError("markets.csv needs at least 2 markets")
    return out


def load_commodity_specs(path: Path | None = None) -> dict[str, CommoditySpec]:
    out: dict[str, CommoditySpec] = {}
    for r in _rows(path or SEED_DIR / "commodity_specs.csv"):
        spec = CommoditySpec(
            r["commodity"],
            float(r["temp_min_c"]),
            float(r["temp_max_c"]),
            float(r["humidity_min_pct"]),
            float(r["humidity_max_pct"]),
        )
        if spec.temp_min_c >= spec.temp_max_c or spec.humidity_min_pct >= spec.humidity_max_pct:
            raise ValueError(f"Invalid range for {spec.name}")
        out[spec.name] = spec
    if not out:
        raise ValueError("commodity_specs.csv is empty")
    return out


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = radians(lat1), radians(lat2)
    dphi, dlmb = p2 - p1, radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(p1) * cos(p2) * sin(dlmb / 2) ** 2
    return 2 * r * asin(sqrt(a))