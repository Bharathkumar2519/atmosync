from datetime import datetime, timedelta, timezone

from common.reference_data import load_commodity_specs
from simulator.container_sim import build_fleet

START = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)


def run(fleet, steps, dt=5.0):
    events = []
    for i in range(steps):
        now = START + timedelta(minutes=dt * i)
        for c in fleet:
            events.append(c.step(now, dt))
    return events


def test_deterministic_with_same_seed():
    a = run(build_fleet(3, seed=1), 200)
    b = run(build_fleet(3, seed=1), 200)
    strip = lambda e: e.model_dump(exclude={"event_id"})
    assert [strip(x) for x in a] == [strip(x) for x in b]


def test_events_valid_and_positions_in_india_box():
    for e in run(build_fleet(5, seed=3, fault_multiplier=5), 300):
        assert 5 < e.latitude < 40
        assert 65 < e.longitude < 95


def test_normal_operation_stays_near_setpoint():
    specs = load_commodity_specs()
    for e in run(build_fleet(3, seed=5, fault_multiplier=0), 500):
        s = specs[e.commodity]
        assert s.temp_min_c - 1.5 <= e.temperature_c <= s.temp_max_c + 1.5


def test_compressor_failure_raises_temperature():
    c = build_fleet(1, seed=7, fault_multiplier=0)[0]
    c.route_km = 1e9  # prevent trip rollover during the test
    spec = c.spec
    c.force_compressor_failure(40)
    last = None
    for i in range(40):
        last = c.step(START + timedelta(minutes=5 * i), 5.0)
    assert last.temperature_c > spec.temp_max_c + 2


def test_trip_rolls_over_after_arrival():
    c = build_fleet(1, seed=9, fault_multiplier=0)[0]
    c.progress_km = c.route_km - 1
    c.step(START, 5.0)
    assert c.arrived
    c.step(START + timedelta(minutes=5), 5.0)
    assert not c.arrived