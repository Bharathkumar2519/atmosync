import pytest

pytestmark = pytest.mark.integration


def test_dashboard_tables_readable_by_bi_role():
    from scripts.check_dashboard_data import run_checks
    try:
        results = run_checks()
    except RuntimeError as exc:  # missing credentials in .env
        pytest.skip(str(exc))
    failures = {t: p for t, (p, _rows) in results.items() if p}
    assert not failures, failures