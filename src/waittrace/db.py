from __future__ import annotations

import psycopg


def connect(
    conninfo: str,
    statement_timeout_s: int = 30,
    connect_timeout_s: int = 10,
) -> psycopg.Connection:
    conn = psycopg.connect(
        conninfo,
        connect_timeout=connect_timeout_s,
        application_name="waittrace",
        autocommit=True,
    )
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('default_transaction_read_only', 'on', false)")
        cur.execute(
            "SELECT set_config('statement_timeout', %s, false)",
            (f"{int(statement_timeout_s)}s",),
        )
    return conn


def describe_target(conn: psycopg.Connection) -> str:
    info = conn.info
    host = info.host or "localhost"
    return f"{info.user}@{host}:{info.port}/{info.dbname}"
