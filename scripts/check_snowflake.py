"""Validates Snowflake connectivity and the objects Stage 3 needs.  Run: python -m scripts.check_snowflake"""
from __future__ import annotations

import sys

from common.snowflake_conn import connect, snowflake_config

def main() -> int:
    try:
        print("Connecting to account:", snowflake_config()["account"])
        conn = connect()
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL  could not connect: {exc}")
        return 1
    cur = conn.cursor()
    try:
        cur.execute("SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_DATABASE(), CURRENT_SCHEMA()")
        user, role, wh, db, schema = cur.fetchone()
        print(f"PASS  connected: user={user} role={role} warehouse={wh} database={db} schema={schema}")
        ok = True
        for table in ("RAW_TELEMETRY", "RAW_COMMODITY_PRICES"):
            try:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                print(f"PASS  {table} exists, rows={cur.fetchone()[0]}")
            except Exception as exc:  # noqa: BLE001
                ok = False
                print(f"FAIL  {table}: {exc}")
        return 0 if ok else 1
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())