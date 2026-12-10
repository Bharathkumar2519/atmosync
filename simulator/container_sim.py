"""Synthetic reefer-container simulator. ALL OUTPUT IS SIMULATED, NOT REAL MEASUREMENT.

Model (documented assumptions):
- Cooling on: temperature relaxes to the setpoint (tau 25 min).
- Door open: relaxes toward ambient (tau 90 min).
- Compressor failure: relaxes toward ambient (tau 240 min).
- Ambient: 30 C + 6 C * sin(daily cycle), peak ~15:00 UTC (deliberately simplistic).
- Humidity: relaxes to the commodity setpoint, or to 65% when exposed.
- Vibration: ~N(0.18, 0.06) g normally; rare shocks of 1.5-4.0 g.
- Movement: straight line origin -> destination, road length = great-circle * 1.25, ~55 km/h.
"""
from __future__ import annotations

import math
import random
import uuid
from datetime import datetime

from common.models import TelemetryEvent
from common.reference_data import (
    CommoditySpec,
    Market,
    haversine_km,
    load_commodity_specs,
    load_markets,
)

ROAD_FACTOR = 1.25
AVG_SPEED_KMH = 55.0
SPEED_SD_KMH = 6.0
TAU_COOLING_MIN = 25.0
TAU_DOOR_MIN = 90.0
TAU_FAILURE_MIN = 240.0
TAU_HUMIDITY_MIN = 30.0
TAU_HUMIDITY_EXPOSED_MIN = 60.0
AMBIENT_HUMIDITY_PCT = 65.0
BASE_COMPRESSOR_FAIL_P = 0.004  # per 5-minute step
BASE_DOOR_OPEN_P = 0.02
BASE_SHOCK_P = 0.01


def ambient_temp_c(ts: datetime) -> float:
    hour = ts.hour + ts.minute / 60.0
    return 30.0 + 6.0 * math.sin(2 * math.pi * (hour - 9.0) / 24.0)


class ContainerSimulator:
    def __init__(
        self,
        container_id: str,
        markets: dict[str, Market],
        specs: dict[str, CommoditySpec],
        rng: random.Random,
        fault_multiplier: float = 1.0,
        randomize_progress: bool = True,
    ) -> None:
        self.container_id = container_id
        self._markets = markets
        self._market_names = sorted(markets)
        self._specs = specs
        self._commodity_names = sorted(specs)
        self.rng = rng
        self.fault_multiplier = fault_multiplier
        self.compressor_steps_left = 0
        self.door_steps_left = 0
        self._start_new_trip(initial=randomize_progress)

    def _start_new_trip(self, initial: bool) -> None:
        rng = self.rng
        self.commodity = rng.choice(self._commodity_names)
        self.spec = self._specs[self.commodity]
        self.origin, self.destination = rng.sample(self._market_names, 2)
        o, d = self._markets[self.origin], self._markets[self.destination]
        self.route_km = haversine_km(o.latitude, o.longitude, d.latitude, d.longitude) * ROAD_FACTOR
        self.progress_km = rng.uniform(0.0, 0.7 * self.route_km) if initial else 0.0
        self.temp_setpoint = (self.spec.temp_min_c + self.spec.temp_max_c) / 2 + rng.gauss(0, 0.3)
        self.hum_setpoint = (self.spec.humidity_min_pct + self.spec.humidity_max_pct) / 2
        self.temperature_c = self.temp_setpoint + rng.gauss(0, 0.2)
        self.humidity_pct = self.hum_setpoint + rng.gauss(0, 1.0)
        self.arrived = False

    def force_compressor_failure(self, steps: int) -> None:
        """Used by tests/demos to guarantee a failure scenario."""
        self.compressor_steps_left = steps

    def step(self, now: datetime, dt_minutes: float) -> TelemetryEvent:
        if self.arrived:
            self._start_new_trip(initial=False)
        rng = self.rng
        scale = dt_minutes / 5.0
        fm = self.fault_multiplier

        compressor_down = self.compressor_steps_left > 0
        if not compressor_down and rng.random() < BASE_COMPRESSOR_FAIL_P * fm * scale:
            self.compressor_steps_left = rng.randint(12, 36)
            compressor_down = True
        door_open = self.door_steps_left > 0
        if not door_open and rng.random() < BASE_DOOR_OPEN_P * fm * scale:
            self.door_steps_left = rng.randint(1, 3)
            door_open = True

        ambient = ambient_temp_c(now)
        if compressor_down:
            target, tau = ambient, TAU_FAILURE_MIN
            if door_open:
                tau = min(tau, TAU_DOOR_MIN)
        elif door_open:
            target, tau = ambient, TAU_DOOR_MIN
        else:
            target, tau = self.temp_setpoint, TAU_COOLING_MIN
        alpha = 1.0 - math.exp(-dt_minutes / tau)
        self.temperature_c += alpha * (target - self.temperature_c) + rng.gauss(0, 0.08)

        exposed = compressor_down or door_open
        h_target = AMBIENT_HUMIDITY_PCT if exposed else self.hum_setpoint
        h_tau = TAU_HUMIDITY_EXPOSED_MIN if exposed else TAU_HUMIDITY_MIN
        h_alpha = 1.0 - math.exp(-dt_minutes / h_tau)
        self.humidity_pct += h_alpha * (h_target - self.humidity_pct) + rng.gauss(0, 0.3)
        self.humidity_pct = min(100.0, max(0.0, self.humidity_pct))

        if rng.random() < BASE_SHOCK_P * min(fm, 3.0) * scale:
            vibration = rng.uniform(1.5, 4.0)
        else:
            vibration = max(0.0, rng.gauss(0.18, 0.06))

        speed = max(0.0, rng.gauss(AVG_SPEED_KMH, SPEED_SD_KMH))
        self.progress_km = min(self.route_km, self.progress_km + speed * dt_minutes / 60.0)
        frac = self.progress_km / self.route_km
        o, d = self._markets[self.origin], self._markets[self.destination]
        lat = o.latitude + frac * (d.latitude - o.latitude) + rng.gauss(0, 0.0005)
        lon = o.longitude + frac * (d.longitude - o.longitude) + rng.gauss(0, 0.0005)
        if self.progress_km >= self.route_km:
            self.arrived = True

        if self.compressor_steps_left > 0:
            self.compressor_steps_left -= 1
        if self.door_steps_left > 0:
            self.door_steps_left -= 1

        return TelemetryEvent(
            event_id=str(uuid.uuid4()),
            container_id=self.container_id,
            event_ts=now,
            temperature_c=round(self.temperature_c, 2),
            humidity_pct=round(self.humidity_pct, 2),
            vibration_g=round(vibration, 3),
            latitude=round(lat, 5),
            longitude=round(lon, 5),
            commodity=self.commodity,
            origin_market=self.origin,
            destination_market=self.destination,
        )


def build_fleet(n: int, seed: int, fault_multiplier: float = 1.0) -> list[ContainerSimulator]:
    markets, specs = load_markets(), load_commodity_specs()
    master = random.Random(seed)
    return [
        ContainerSimulator(
            f"CNT-{i + 1:04d}", markets, specs, random.Random(master.getrandbits(64)), fault_multiplier
        )
        for i in range(n)
    ]