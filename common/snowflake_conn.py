"""Snowflake connection helper. Credentials come ONLY from environment variables (.env)."""
from __future__ import annotations

import os

REQUIRED = ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD")


def _normalize_account(raw: str) -> str:
    acc = raw.strip()
    for prefix in ("https://", "http://"):
        if acc.lower().startswith(prefix):
            acc = acc[len(prefix):]
    suffix = ".snowflakecomputing.com"
    if acc.lower().endswith(suffix):
        acc = acc[: -len(suffix)]
    return acc.rstrip("/")


def snowflake_config(schema: str | None = None) -> dict:
    from common import settings  # noqa: F401  (loads .env)

    missing = [k for k in REQUIRED if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing values in .env: " + ", ".join(missing))
    return {
        "account": _normalize_account(os.environ["SNOWFLAKE_ACCOUNT"]),
        "user": os.environ["SNOWFLAKE_USER"],
        "password": os.environ["SNOWFLAKE_PASSWORD"],
        "role": os.getenv("SNOWFLAKE_ROLE", "ATMOSYNC_ROLE"),
        "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "ATMOSYNC_WH"),
        "database": os.getenv("SNOWFLAKE_DATABASE", "ATMOSYNC"),
        "schema": schema or os.getenv("SNOWFLAKE_SCHEMA_RAW", "RAW"),
    }


def connect(schema: str | None = None):
    import snowflake.connector  # lazy: only needed when Snowflake is actually used

    return snowflake.connector.connect(
        **snowflake_config(schema),
        login_timeout=30,
        network_timeout=60,
        session_parameters={"TIMEZONE": "UTC", "QUERY_TAG": "atmosync"},
    )