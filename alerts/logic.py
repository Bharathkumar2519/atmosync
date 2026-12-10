from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Snapshot:
    container_id: str
    commodity: str
    destination_market: str
    risk_status: str
    risk_score: float
    temperature_c: float
    humidity_pct: float
    quality_remaining_pct: float
    hours_to_spoilage: float
    transit_hours_remaining: float
    alternative_market: str | None
    net_benefit_inr: float | None


def should_alert(status: str, prev_status: str | None, last_alerted_at: datetime | None,
                 now: datetime, alert_statuses: tuple, renotify_minutes: int) -> bool:
    """Alert on a transition INTO an alerting status, then at most once per renotify window."""
    if status not in alert_statuses:
        return False
    if prev_status not in alert_statuses:
        return True
    if last_alerted_at is None:
        return True
    return now - last_alerted_at >= timedelta(minutes=renotify_minutes)


def format_subject(s: Snapshot) -> str:
    return f"[AtmoSync] {s.risk_status}: container {s.container_id} ({s.commodity})"


def format_message(s: Snapshot) -> str:
    lines = [
        f"{s.risk_status} - container {s.container_id} carrying {s.commodity} to {s.destination_market}",
        f"Risk score {s.risk_score:.0f}/100 | temp {s.temperature_c:.1f} C | humidity {s.humidity_pct:.0f}% "
        f"| quality {s.quality_remaining_pct:.0f}%",
        f"Estimated time-to-spoilage {s.hours_to_spoilage:.1f} h vs {s.transit_hours_remaining:.1f} h transit remaining",
    ]
    if s.alternative_market and s.net_benefit_inr is not None:
        lines.append(f"Suggested reroute: {s.alternative_market}, estimated net benefit INR {s.net_benefit_inr:,.0f}")
    elif s.hours_to_spoilage >= s.transit_hours_remaining:
        lines.append("Expected to arrive before spoilage at the current rate; no reroute needed.")
    else:
        lines.append("No feasible reroute found within the remaining quality time.")
    lines.append("Data is SYNTHETIC / simulated, not a real-world measurement.")
    return "\n".join(lines) 