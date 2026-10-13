# ADR-0013: Processing runs, the worker, and how stages are handed to it

**Status:** Accepted (2026-10-13, confirmed by the project owner). Written as Proposed in M3 and accepted at the
close of M3, after being checked against the implementation; its decisions were not changed.

## Context
ADR-0004 decided that a queued `processing_run` row is the job, claimed with row-level locking, with retries
as new attempts linked to the same task. It left three things to M3, the first milestone with a worker: the
exact claiming technique, how attempts are linked, and (implicitly) how a generic worker runs stages it does
not know. ARCHITECTURE section 3.3 requires `processing` to depend only on `platform`, because the modules
that need work done call it to enqueue runs, so `processing` importing them would be a cycle. DATA-MODEL
section 6 listed "how retry attempts are linked" as open. M3 has one stage (`parse`), deterministic and
subject-independent, but every later stage (extract, normalize, chunk, embed, answer) will reuse this
machinery, so the decisions below are made once.

## Decision
- **Claim.** The worker claims the oldest queued run with one statement, `UPDATE ... WHERE id = (SELECT id ...
  ORDER BY queued_at, id LIMIT 1 FOR UPDATE SKIP LOCKED)`, in a short transaction that commits at once, so the
  run is visibly `running` to everyone else. `SKIP LOCKED` makes concurrent workers pass over a run another
  worker is claiming instead of waiting for it.
- **Execute and record.** The handler's work and the run's `succeeded` status are written in **one**
  transaction, so a stage's output and its success are committed together or not at all. A failure rolls the
  work back and is recorded in a separate transaction (`failed`, with an error code).
- **Attempts.** Every attempt is its own `processing_run` row. Attempt 1 has no predecessor; attempt *n* points
  at the failed attempt before it (`retry_of_run_id`, same document version, enforced by a composite foreign
  key and a check). A new *request* for work that failed is a new task (attempt 1), not a retry.
- **Bounded retry.** At most 3 attempts. A handler says whether a failure is worth retrying by raising a
  `StageError(code, retryable=...)`. Deterministic failures (the stored file does not match its hash, a size
  limit) are final. An unexpected exception and a lost worker are retried, because they may be transient.
- **The error is a code.** A failed run stores one code from a closed set (`source_unavailable`,
  `limit_exceeded`, `component_unavailable`, `worker_lost`, `internal_error`), enforced by the database. No
  message is stored, shown, or logged, so no document text can travel with an error. Logs record the exception
  class and stack frames only.
- **One live run per piece of work.** A partial unique index allows at most one queued, running, or succeeded
  run for the same (stage, document version, component name, component version). Asking again returns that run.
  Failed runs are history and do not block. Callers lock the owning row to serialise requests, so two requests
  cannot both decide to insert.
- **Component identity.** A run records the name and version of the component that will do the work, and the
  handler must find exactly that component. If the code no longer has it, the run fails with
  `component_unavailable`; it never runs a different version under the recorded label.
- **Lost workers.** A run that has been `running` for longer than a fixed lease (10 minutes) is failed as
  `worker_lost` and retried. Every worker does this check before it claims. A worker that is still alive but
  was given up on cannot commit: finishing its run affects no row, so its transaction is rolled back and its
  output disappears. A run that is actively writing holds a key-share lock on its row (through the foreign key
  from its output), so it is skipped by that check.
- **The database guards the lifecycle.** A trigger allows only `queued -> running -> succeeded | failed`,
  makes finished runs and a run's identity columns immutable, and refuses deletes. Timestamps that record when
  something happened use `clock_timestamp()`, not the transaction's `now()`, so `started_at` is never earlier
  than `queued_at` when a claim's transaction began before the run was committed.
- **`processing` is generic.** The worker takes a mapping from stage to handler. The entry point
  (`python -m medatlas worker`) is the only place that knows `parse` means the `document` module's parser;
  `document` calls `processing` to enqueue and track runs, and a test checks that `processing` imports only
  `platform`.
- **The worker process.** `python -m medatlas worker` (`make worker`) polls every 2 seconds when idle, and on
  SIGINT or SIGTERM finishes the run in progress and exits 0. An iteration that fails (for example the database
  is briefly down) is logged and the loop continues.
- **Only what is used.** Stages and statuses contain only the values M3 uses (`parse`; queued, running,
  succeeded, failed). `cancelled`, parent runs, and a validation summary column are added by the milestone that
  needs them.

## Consequences
- No new infrastructure; every run, attempt, and failure is visible with SQL. Throughput is bounded by polling
  (up to 2 seconds before an idle worker notices new work) and PostgreSQL, which is ample for this workload.
- A stage can run more than once for one request (a lost worker, a retry), so every stage must be safe to
  repeat. `parse` is deterministic and writes atomically. Later stages must be designed the same way.
- **The lease is a constant, valid only for stages shorter than it.** A stage that can legitimately run for
  longer (an extraction that makes model calls, M5a) needs a heartbeat or a per-stage lease; revisit this
  decision before one ships.
- A failed attempt is retried at the next poll with no backoff. For a transient fault this may fail again at
  once; a delay between attempts is not built.
- The 3-attempt limit, the 10-minute lease, and the 2-second poll are constants in the code, not settings.
- Workers on several machines would work with the same claim and lease rules, but only one machine has been
  tried.

## Alternatives considered
- **Plain `FOR UPDATE` without `SKIP LOCKED`.** Also never hands one run to two workers, but a worker queued
  behind another's claim waits, and when it wakes it returns nothing even though more runs are queued. A test
  holds one claim open and requires the second worker to get the next run immediately; it fails without
  `SKIP LOCKED`.
- **`LISTEN`/`NOTIFY` for instant wake-up.** One more moving part and a polling fallback anyway; two seconds is
  fine here.
- **One row per task with an attempt counter.** Simpler, but it overwrites the history of what each attempt
  did, which the audit trail should keep.
- **The worker importing the stage modules.** Simpler wiring, but a dependency cycle with the modules that
  enqueue, and it would make `processing` know about documents.
- **A task queue library or broker.** Rejected in ADR-0004.
- **A heartbeat column from the start.** More correct for long stages, but nothing in M3 needs it, and the
  roadmap forbids building for a later stage's needs.

## What would justify revisiting
A stage that outlives the lease, a measured need for lower latency or higher throughput, several worker
machines in production, or a need to cancel runs.

## Amendments
- **2026-10-13:** [ADR-0014](0014-ai-provider-interface-and-invocation-recording.md) (Accepted) rules that a model call
  is never made while a database transaction is open. This ADR's handler contract hands a stage handler the open
  transaction in which the run is then marked `succeeded`, so it cannot host a model call as written. The decisions
  above are unchanged and no code changed. Before any model-backed stage ships, M5a must design and test a resolution
  and record it as an amendment to this ADR (or a superseding ADR) accepted by the project owner; the requirements are
  in ADR-0014, "Design constraint for M5a".

## Amendments

### 2026-10-13: two-phase stages, a heartbeat, and a runtime guard (M5a) — Accepted 2026-10-14
**Status of this amendment:** Accepted (2026-10-14, confirmed by the project owner). Written as Proposed in M5a. It
resolves the conflict recorded in ADR-0014 (a handler runs inside the transaction in which its run becomes
`succeeded`, so it cannot call a model). The original decisions above are not edited.

**Decision.**
- A stage is either a single-phase handler (unchanged; short, no model call) or a **two-phase `Stage`**:
  `prepare(run, context) -> prepared` runs with **no transaction open** (read input in short transactions, call the
  model, validate, keep the proposals in memory); `commit(conn, run, prepared) -> StageOutcome` runs inside the
  worker's transaction, which also marks the run `succeeded` and stores the outcome counts. Output and success are
  committed together or not at all; a failure in either phase leaves no stage output.
- **Heartbeat.** `context.heartbeat()` stamps `processing_run.heartbeat_at` in its own transaction; a stage calls it
  before each slow step (each model call). The lease is measured from the last heartbeat (`coalesce(heartbeat_at,
  started_at)`), so it measures silence, not total time. The 10-minute value is unchanged. A heartbeat for a run
  that was already judged abandoned raises `RunAbandonedError`, and the worker discards the attempt.
- **Runtime guard.** `Database.transaction()` counts open transactions per context;
  `assert_no_transaction_open(action)` raises `TransactionOpenError`. `structured_output.generate` calls it before
  every model call, so the rule of ADR-0014 is enforced, not only intended.
- **Fencing.** The fence is the run row itself. Every state change (`heartbeat`, `succeeded`, `failed`) matches only a row
  that is still `running`, and a retry is a new row (attempt n+1), never a revival of the old one. A worker that was
  given up on therefore cannot commit: its `commit` runs in a transaction that rolls back when `mark_succeeded` finds the
  run no longer `running`. It learns this at its next heartbeat (so it wastes at most one model call) or at its commit.
- **Bounded steps.** The lease only means something if one step between heartbeats is shorter than it. A stage must
  bound its slow steps; the Anthropic adapter does so with a wall-clock deadline per call (ADR-0016), checked by a test
  against the 10-minute value.
- A run records the prompt version, provider, and model it was queued for (`processing_run` columns, DB-checked for
  `extract`); the stage refuses to run under a different one (`component_unavailable`).
- **Tested through the worker** (`tests/db/test_two_phase_worker.py`, `tests/db/test_extract_stage.py`): no model call
  inside a transaction, atomic commit and success, rollback on failure, abandoned-run discard, heartbeat.

**Limits, accepted.** The guard counts `Database.transaction()` in the calling context: it does not see a raw database
connection or a thread started inside a transaction. The worker finishes its current run before it stops, which can take
minutes for a large extraction. Two runs inserting overlapping facts in opposite orders can deadlock; the database aborts
one, which is retried.

**Consequences.** Two phases cost a stage some structure. A worker that dies during `prepare` leaves nothing but
invocation records (written in their own transactions). A stage's `commit` must re-check anything that can change
during a long `prepare` (the extract stage re-reads the document's subject under the document lock).

**Alternatives considered.** Holding a transaction across the model call (forbidden by ADR-0014); committing the
output in one transaction and marking `succeeded` in another (a crash between them leaves output with no success);
a per-stage lease (a heartbeat measures what actually matters).
