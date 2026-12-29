from __future__ import annotations

from typing import Any

from .base import Check, CheckResult, Severity, fetch_all

SQL = """
WITH waits AS (
    SELECT session.pid, session.query, session.query_start,
           locks.waitstart AS wait_start,
           clock_timestamp() AS observed_at,
           unnest(pg_blocking_pids(session.pid)) AS blocker_pid
    FROM pg_stat_activity session
    LEFT JOIN pg_locks locks ON locks.pid = session.pid AND NOT locks.granted
)
SELECT w.pid AS blocked_pid,
       w.observed_at - w.query_start AS query_age,
       w.observed_at - w.wait_start AS lock_wait,
       left(regexp_replace(w.query, '\\s+', ' ', 'g'), 60) AS blocked_query,
       w.blocker_pid, blocker.state,
       left(regexp_replace(COALESCE(blocker.query, ''), '\\s+', ' ', 'g'), 60) AS blocking_query
FROM waits w
LEFT JOIN pg_stat_activity blocker ON blocker.pid = w.blocker_pid
ORDER BY lock_wait DESC NULLS LAST, query_age DESC NULLS LAST
LIMIT %s
"""

ADVICE = (
    "Inspect the blocking transaction before intervening. An idle session can "
    "still hold locks. PID 0 indicates a prepared transaction."
)


def milliseconds(duration):
    return None if duration is None else round(duration.total_seconds() * 1000, 1)


# PostgreSQL versions before 14 do not expose the lock start time.
class LocksCheck(Check):
    slug = "locks"
    title = "Blocked sessions (locks)"

    def run(self, conn: Any, limit: int) -> CheckResult:
        sql = SQL
        if conn.info.server_version < 140000:
            sql = SQL.replace("locks.waitstart", "NULL::timestamptz")
        found = fetch_all(conn, sql, (limit,))
        if not found:
            return self._result(
                Severity.OK, "No session is blocked on a lock right now."
            )
        return self._result(
            Severity.CRITICAL,
            f"{len(found)} blocking relationship(s) shown. Missing wait time means unknown.",
            headers=(
                "Blocked PID",
                "Query ms",
                "Wait ms",
                "Blocked query",
                "Blocking PID",
                "Blocker state",
                "Blocking query",
            ),
            rows=[
                (pid, milliseconds(age), milliseconds(wait), *details)
                for pid, age, wait, *details in found
            ],
            advice=ADVICE,
        )
