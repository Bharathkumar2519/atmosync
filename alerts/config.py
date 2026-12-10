"""Alert settings from environment variables (.env). Nothing secret is hardcoded."""
from __future__ import annotations

import os
from dataclasses import dataclass

from common import settings as _settings  # noqa: F401  (loads .env)


@dataclass(frozen=True)
class AlertSettings:
    statuses: tuple
    renotify_minutes: int
    poll_seconds: int
    slack_webhook_url: str | None
    smtp_host: str | None
    smtp_port: int
    smtp_user: str | None
    smtp_password: str | None
    email_from: str | None
    email_to: tuple
    publish_to_kafka: bool


def _opt(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def load_alert_settings() -> AlertSettings:
    statuses = tuple(s.strip().upper() for s in os.getenv("ALERT_STATUSES", "CRITICAL").split(",") if s.strip())
    if not statuses or set(statuses) - {"AT_RISK", "CRITICAL"}:
        raise ValueError("ALERT_STATUSES must be a comma list of AT_RISK and/or CRITICAL")
    email_to = tuple(a.strip() for a in os.getenv("ALERT_EMAIL_TO", "").split(",") if a.strip())
    return AlertSettings(
        statuses=statuses,
        renotify_minutes=int(os.getenv("ALERT_RENOTIFY_MINUTES", "120")),
        poll_seconds=int(os.getenv("ALERT_POLL_SECONDS", "30")),
        slack_webhook_url=_opt("ALERT_SLACK_WEBHOOK_URL"),
        smtp_host=_opt("SMTP_HOST"),
        smtp_port=int(os.getenv("SMTP_PORT", "587") or "587"),
        smtp_user=_opt("SMTP_USER"),
        smtp_password=_opt("SMTP_PASSWORD"),
        email_from=_opt("ALERT_EMAIL_FROM"),
        email_to=email_to,
        publish_to_kafka=os.getenv("ALERT_PUBLISH_TO_KAFKA", "false").strip().lower() == "true",
    )