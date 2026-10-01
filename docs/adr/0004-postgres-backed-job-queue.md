# ADR-0004: Postgres-backed job queue via `processing_run`

**Status:** Accepted (2026-10-01, confirmed by the project owner)

## Context
The API and worker need to hand off pipeline work (ADR-0001). We want one inspectable store, an audit
trail of every stage execution, and simple local development.

## Decision
A queued `processing_run` row is the job. Workers claim runs with row-level locking (the exact
technique, e.g. `FOR UPDATE SKIP LOCKED`, is confirmed in M3), execute one stage, and record a terminal
status. Retries create new attempts linked to the same task. The same row is the audit record.

## Consequences
- No extra infrastructure; jobs are visible and queryable with SQL; one transaction can enqueue work
  with the data change that requires it.
- Throughput is bounded by Postgres and polling latency; sufficient for the research workload.
- If a broker is needed later, `processing_run` remains the audit record and an ADR supersedes this one.

## Alternatives considered
- **Message broker or task queue service:** extra moving parts and a second source of truth for status.
- **In-process background threads in the API:** lost on restart, hard to observe, couples API lifetime
  to long work.
