from datetime import date

from scripts.generate_prices import generate_prices

END = date(2026, 12, 5)


def test_row_count_and_last_date():
    rows = generate_prices(END, 30, seed=1)
    assert len(rows) == 30 * 10 * 5
    assert max(r["price_date"] for r in rows) == END.isoformat()


def test_prices_positive_and_deterministic():
    a, b = generate_prices(END, 30, seed=1), generate_prices(END, 30, seed=1)
    assert a == b
    assert all(r["price_inr_per_kg"] > 0 for r in a)


def test_markets_differ_for_arbitrage():
    rows = [r for r in generate_prices(END, 5, seed=1) if r["commodity"] == "tomato" and r["price_date"] == END.isoformat()]
    prices = [r["price_inr_per_kg"] for r in rows]
    assert max(prices) - min(prices) > 1.0