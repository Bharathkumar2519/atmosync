"""Alert delivery. Secrets (webhook URL, SMTP password) are never logged."""
from __future__ import annotations

import json
import logging
import smtplib
from email.message import EmailMessage

import requests

from alerts.config import AlertSettings

logger = logging.getLogger("atmosync.alerts.notify")


def send_slack(url: str, text: str, timeout: float = 10.0) -> None:
    resp = requests.post(url, json={"text": text}, timeout=timeout)
    resp.raise_for_status()


def send_email(cfg: AlertSettings, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.email_from
    msg["To"] = ", ".join(cfg.email_to)
    msg.set_content(body)
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if cfg.smtp_user and cfg.smtp_password:
            smtp.login(cfg.smtp_user, cfg.smtp_password)
        smtp.send_message(msg)


def publish_kafka(topic: str, payload: dict) -> None:
    from confluent_kafka import Producer

    from common.settings import kafka_settings

    p = Producer({"bootstrap.servers": kafka_settings().bootstrap_servers})
    p.produce(topic, value=json.dumps(payload).encode("utf-8"))
    if p.flush(10) != 0:
        raise RuntimeError("alert not delivered to Kafka")


def dispatch(cfg: AlertSettings, subject: str, body: str, payload: dict | None = None) -> tuple[list, bool]:
    """Returns (channels that delivered, ok). ok is False only if real channels were configured and ALL failed."""
    logger.warning("ALERT: %s\n%s", subject, body)
    delivered = ["console"]
    attempted = 0

    if cfg.slack_webhook_url:
        attempted += 1
        try:
            send_slack(cfg.slack_webhook_url, f"*{subject}*\n{body}")
            delivered.append("slack")
        except Exception as exc:  # noqa: BLE001  (message may contain the URL, so log the type only)
            logger.error("Slack delivery failed: %s", type(exc).__name__)

    if cfg.smtp_host and cfg.email_from and cfg.email_to:
        attempted += 1
        try:
            send_email(cfg, subject, body)
            delivered.append("email")
        except Exception as exc:  # noqa: BLE001
            logger.error("Email delivery failed: %s", type(exc).__name__)

    if cfg.publish_to_kafka:
        attempted += 1
        try:
            from common.settings import kafka_settings

            publish_kafka(kafka_settings().topic_alerts, payload or {"subject": subject, "body": body})
            delivered.append("kafka")
        except Exception as exc:  # noqa: BLE001
            logger.error("Kafka publish failed: %s", type(exc).__name__)

    ok = attempted == 0 or len(delivered) > 1
    return delivered, ok