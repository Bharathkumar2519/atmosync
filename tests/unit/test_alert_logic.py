from datetime import datetime, timedelta

from alerts.logic import Snapshot, format_message, should_alert

NOW = datetime(2026, 12, 8, 12, 0, 0)
CRIT = ("CRITICAL",)


def snap(alt="Hyderabad", benefit=250000.0):
    return Snapshot("CNT-0001", "mango", "Ahmedabad", "CRITICAL", 100.0, 32.6, 70.0, 63.8, 10.4, 11.2, alt, benefit)


def test_no_alert_when_not_in_alert_status():
    assert not should_alert("HEALTHY", None, None, NOW, CRIT, 120)
    assert not should_alert("AT_RISK", None, None, NOW, CRIT, 120)


def test_alert_on_first_sight_of_critical():
    assert should_alert("CRITICAL", None, None, NOW, CRIT, 120)


def test_alert_on_transition_into_critical():
    assert should_alert("CRITICAL", "HEALTHY", NOW - timedelta(minutes=5), NOW, CRIT, 120)


def test_suppressed_inside_renotify_window():
    assert not should_alert("CRITICAL", "CRITICAL", NOW - timedelta(minutes=30), NOW, CRIT, 120)


def test_renotify_after_window():
    assert should_alert("CRITICAL", "CRITICAL", NOW - timedelta(minutes=121), NOW, CRIT, 120)


def test_alert_when_state_has_no_alert_time():
    assert should_alert("CRITICAL", "CRITICAL", None, NOW, CRIT, 120)


def test_message_mentions_reroute_and_synthetic():
    msg = format_message(snap())
    assert "Hyderabad" in msg and "250,000" in msg and "SYNTHETIC" in msg


def test_message_without_reroute():
    assert "No feasible reroute" in format_message(snap(alt=None, benefit=None))

def test_message_arrives_before_spoilage():
    s = Snapshot("CNT-0002", "grapes", "Mumbai", "CRITICAL", 75.0, 12.2, 73.0, 49.0, 17.8, 6.4, None, None)
    assert "no reroute needed" in format_message(s)