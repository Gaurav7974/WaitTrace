# WaitTrace

**How much of a slow query was actually spent waiting for a lock?** A PostgreSQL statement can run for hundreds of milliseconds before another transaction blocks it. WaitTrace reports both clocks and identifies the blocker.

[Diagnostic SQL](src/pgtriage/checks/locks.py) · [Live regression](tests/test_live_lock.py) · [Incident walkthrough](evidence/design.md) · [20-second demo](evidence/demo.mp4)

![A statement aged 470.6 ms had been waiting for only 13.3 ms](evidence/summary.png)

## What changed

This extension of [pg-triage](https://github.com/Ruamms/pg-triage/tree/1c8afb1e0a10a7ac7689fd10d1054ae8d6a941ba) ([MIT](LICENSE)) keeps the upstream CLI, connection handling and other checks. The original lock check measured time since query start. The revised query separates statement age from current lock wait, ranks longer waits first and retains blockers without a visible session row.

| Field | Source | Meaning |
|---|---|---|
| Query ms | `pg_stat_activity.query_start` | Statement age, including prior work |
| Wait ms | `pg_locks.waitstart` on an ungranted lock | Time in the current wait, not cumulative time blocked |
| Blocking PID | `pg_blocking_pids()` | One row per reported relationship; PID 0 denotes a prepared transaction |

A missing timestamp means **unknown**, not zero. The JSON row now has seven columns. Consumers using positional indices should check the `headers` field. One snapshot cannot reconstruct previous waits.

## Start with one clock

```sql
SELECT pid, clock_timestamp() - waitstart AS lock_wait
FROM pg_locks
WHERE granted = false;
```

Each row is a lock request that has not yet been granted. The full check joins the session by `pid` to get its query start time. `pg_blocking_pids()` lists the sessions in the way, and `unnest()` turns that list into one row per blocker. Python converts both durations to milliseconds.

## Reproduce the finding

Use an activated Python virtual environment and a disposable PostgreSQL 14+ database. Install **from this checkout** to get the modified check. The package command remains `pgtriage`.

```sh
python -m pip install -e ".[dev]"
pgtriage --list-checks
```

The examples use a local database called `postgres` and assume authentication via a PostgreSQL password file or local settings. Adjust the user, database and port as needed.

PowerShell:

```powershell
$env:PG_TRIAGE_TEST_DSN = 'postgresql://postgres@localhost:5432/postgres'
python -m pytest -q -s tests/test_live_lock.py
```

Linux or macOS:

```sh
export PG_TRIAGE_TEST_DSN='postgresql://postgres@localhost:5432/postgres'
python -m pytest -q -s tests/test_live_lock.py
```

The worker spends 450 ms on other work before requesting an advisory lock. A read-only observer checks for a timing gap of at least 400 ms, verifies the owner PID and confirms rollback clears the wait. This corrects a measurement; it does not speed up the statement.

Run `python -m pytest -q` for the full suite. All 22 tests passed locally on PostgreSQL 18.4. Without `PG_TRIAGE_TEST_DSN`, the live test skips.

## Inspect a database

For a single read-only snapshot, run `pgtriage --host localhost -U postgres -d postgres -W --checks locks`. The CLI uses its own connection settings, not the test variable. Query snippets can contain sensitive values; review reports before sharing. [Upstream CLI reference](https://github.com/Ruamms/pg-triage/blob/1c8afb1e0a10a7ac7689fd10d1054ae8d6a941ba/README.md#usage).
