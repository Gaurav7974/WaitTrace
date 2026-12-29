import os
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from waittrace import db
from waittrace.checks.locks import LocksCheck


def observe_wait(observer, worker_pid, owner_pid):
    deadline = time.monotonic() + 4
    check = LocksCheck()
    while time.monotonic() < deadline:
        for blocked, query_ms, wait_ms, _, blocker, *_ in check.run(observer, 100).rows:
            if blocked == worker_pid and blocker == owner_pid and wait_ms is not None:
                return query_ms, wait_ms
        time.sleep(0.02)
    pytest.fail("No timed worker-to-owner wait observed")


def test_lock_wait_excludes_earlier_work():
    dsn = os.getenv("WAITTRACE_TEST_DSN")
    if not dsn:
        pytest.skip("Set WAITTRACE_TEST_DSN to a disposable PostgreSQL 14+ database")
    with (
        db.connect(dsn) as observer,
        psycopg.connect(dsn) as owner,
        psycopg.connect(dsn, autocommit=True) as worker,
        ThreadPoolExecutor(1) as pool,
    ):
        assert observer.execute("SHOW transaction_read_only").fetchone() == ("on",)
        key = owner.info.backend_pid
        owner.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
        worker.execute("SET statement_timeout = '5s'")
        task = pool.submit(
            worker.execute,
            "WITH prep AS MATERIALIZED (SELECT pg_sleep(0.45)) "
            "SELECT pg_advisory_xact_lock(%s) FROM prep",
            (key,),
        )
        try:
            query_ms, wait_ms = observe_wait(observer, worker.info.backend_pid, key)
            print(f"Query {query_ms} ms; lock wait {wait_ms} ms")
            assert isinstance(wait_ms, float) and wait_ms >= 0
            assert query_ms - wait_ms >= 400
        finally:
            owner.rollback()
        task.result()
        assert not any(
            r[0] == worker.info.backend_pid
            for r in LocksCheck().run(observer, 100).rows
        )
