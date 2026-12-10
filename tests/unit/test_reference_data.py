from common.reference_data import haversine_km, load_commodity_specs, load_markets


def test_markets_loaded():
    assert len(load_markets()) >= 8


def test_commodity_ranges_valid():
    for spec in load_commodity_specs().values():
        assert spec.temp_min_c < spec.temp_max_c
        assert spec.humidity_min_pct < spec.humidity_max_pct


def test_haversine_hyderabad_mumbai():
    m = load_markets()
    d = haversine_km(m["Hyderabad"].latitude, m["Hyderabad"].longitude,
                     m["Mumbai"].latitude, m["Mumbai"].longitude)
    assert 580 < d < 660