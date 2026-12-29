# Incident report: the misleading timer

**Symptom:** a statement appears to have spent most of its life waiting for a database lock. The original calculation measured elapsed time since the statement began, including work before the lock request.

```mermaid
flowchart LR
    A[Session activity] --> Q[Query age]
    B[Ungranted locks] --> W[Current wait age]
    P[Blocking process IDs] --> M[Match worker to owner]
    Q --> R[Diagnostic row]
    W --> R
    M --> R
```

```mermaid
sequenceDiagram
    participant Owner
    participant Worker
    participant Observer
    Owner->>Owner: Take transaction advisory lock
    Worker->>Worker: Spend 450 ms on prior work
    Worker->>Owner: Request the same lock
    Observer->>Worker: Check both clocks and blocker PID
    Owner->>Owner: Roll back
    Worker-->>Observer: Statement finishes
    Observer->>Observer: Verify blocking relationship cleared
```

### Local observations

![Repeat run and rollback result](case.png)

|Run|Statement age|Current lock wait|
|---|---:|---:|
|First run|470.6 ms|13.3 ms|
|Repeat|479.3 ms|15.5 ms|

The [live regression](../tests/test_live_lock.py) checks for at least a 400 ms gap, the exact owner and the disappearance of the wait. The repeat run passed 22 tests in 1.04 seconds. Timing depends on sampling and scheduling. This is a measurement correction, not a reduction in lock time.

**Operator decision:** inspect the blocker and its transaction boundaries before intervening. A long statement age alone cannot justify terminating another session. Missing start times stay unknown. A snapshot cannot reconstruct earlier waits or the full history of a transaction. The test uses advisory locks, not a production incident.
