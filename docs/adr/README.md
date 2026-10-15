# Architecture Decision Records

Significant decisions are recorded here (AGENTS.md §11). One file per decision, numbered, never deleted:
a reversed decision gets a new ADR that supersedes the old one.

**Statuses:** `Proposed` (written, awaiting human confirmation) · `Accepted` · `Superseded by ADR-NNNN`.
Agents write ADRs as `Proposed`; an ADR becomes `Accepted` only when the project owner confirms it.
Later changes to an accepted ADR are recorded in a dated `Amendments` section, never by silent edits.

**Format:** Status · Context · Decision · Consequences · Alternatives considered.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-modular-monolith-with-worker.md) | Modular monolith with API and worker processes | Accepted |
| [0002](0002-fact-state-model-and-append-only-history.md) | Fact state model and append-only history | Accepted (amended 2026-10-01) |
| [0003](0003-ai-output-trust-boundary.md) | AI output trust boundary: application-located evidence | Accepted (amended 2026-10-01) |
| [0004](0004-postgres-backed-job-queue.md) | Postgres-backed job queue via `processing_run` | Accepted |
| [0005](0005-unassigned-documents-and-subject-assignment.md) | Unassigned documents and subject assignment | Accepted |
| [0006](0006-backend-python-and-fastapi.md) | Backend in Python with FastAPI | Accepted |
| [0007](0007-database-access-psycopg-plain-sql.md) | Database access with psycopg and plain SQL | Accepted |
| [0008](0008-sql-migrations-with-yoyo.md) | SQL-file migrations applied by yoyo-migrations | Accepted |
| [0009](0009-frontend-react-typescript-vite.md) | Frontend with React, TypeScript, Vite | Accepted (typeface amendment accepted 2026-10-13) |
| [0010](0010-code-first-openapi-contract.md) | Code-first OpenAPI contract with generated types | Accepted |
| [0011](0011-local-development-and-repository-layout.md) | Monorepo layout and project-local PostgreSQL | Accepted |
| [0012](0012-document-storage-content-addressed-local-files.md) | Document storage in a local, content-addressed directory | Accepted |
| [0013](0013-processing-runs-and-the-worker.md) | Processing runs, the worker, and how stages are handed to it | Accepted (dated pointer to ADR-0014 added 2026-10-13; two-phase-stage amendment of 2026-10-13 accepted 2026-10-14) |
| [0014](0014-ai-provider-interface-and-invocation-recording.md) | The AI provider interface, prompt registry, invocation recording, and evaluation harness | Accepted |
| [0015](0015-fact-storage-and-extraction-idempotency.md) | Fact storage, evidence, and idempotent extraction | Accepted (2026-10-14); amendment for M5b identity (written 2026-10-14) Accepted (2026-10-15) |
| [0016](0016-model-provider-and-secrets.md) | The first model provider, its configuration, and where document text goes | Accepted (2026-10-14) |
| [0017](0017-temporal-context-document-date-and-new-fact-types.md) | Temporal context, the document date, and the observation and medication statement fact types | Accepted (2026-10-15; written as Proposed 2026-10-14) |

ADR-0006 to ADR-0011 are the technology decisions made in M1. They were written as `Proposed` and
accepted by the project owner on 2026-10-03, after being checked against the implemented foundation
(see [`../milestones/M1.md`](../milestones/M1.md)). Their decisions were not changed.

ADR-0012 was written in M2 as `Proposed` and accepted by the project owner on 2026-10-03, after being checked
against the implementation: it records how original document bytes are stored, which ARCHITECTURE section 13 left
open for the ingestion milestone. Its decisions were not changed.

ADR-0013 was written in M3 as `Proposed` and accepted by the project owner on 2026-10-13, after being checked
against the implementation: it records how the worker claims runs, how attempts and failures are represented, and
how stages are handed to a generic worker, which ADR-0004 left to M3 (ADR-0004 carries a dated pointer to it; its
own decision is unchanged). Its decisions were not changed. It notes that the fixed 10-minute run lease suits only
stages shorter than that, which M5a (model calls) must revisit.

The typeface amendment to ADR-0009 (2026-10-03) was written as `Proposed` in M2 and accepted by the project owner
on 2026-10-13. The fonts had already shipped with M2, so accepting it changed no code.

ADR-0014 was written in M4 as `Proposed` and accepted by the project owner on 2026-10-13, on the condition that it
record a conflict it has with ADR-0013: ADR-0013's worker hands a stage handler the open transaction, so a handler
cannot call a model without breaking ADR-0014's rule that a model is never called inside a transaction. ADR-0014 now
records that conflict and makes resolving it (by an accepted amendment to ADR-0013 or a superseding ADR, designed and
tested) a requirement of M5a before any model-backed stage is implemented; ADR-0013 carries a dated pointer to it.
Its decisions were not changed. It also records that M4 selects no real provider. No ADR was `Proposed` at the close of M4.

M5a wrote ADR-0015, ADR-0016, and an amendment to ADR-0013 (two-phase stages, heartbeat, fencing, runtime guard), all as
`Proposed`, and the project owner accepted all three on 2026-10-14 after a review of their decision points. In ADR-0015 the
owner chose that a fact is one mention in one document version (option B); ADR-0016 gained a per-call wall-clock deadline at
the owner's request. ADR-0014's requirement (the ADR-0013 resolution accepted before a model-backed stage is relied on) is
met. No ADR was `Proposed` at the close of M5a.

M5b wrote ADR-0017 and an amendment to ADR-0015 (identity of the two new fact types), both as `Proposed` on 2026-10-14. The
project owner approved the M5b plan on 2026-10-14 (D1 the document date, D2 per-revision temporal context, D3 replay-only
closure); that approval was not acceptance of either document. On 2026-10-15 the owner instructed that both be accepted if
their text matched the implementation. Both were checked against the code, migrations 0013 and 0014, and the generated API
contract, and the five pinned condition identity hashes were recomputed with the M5a code. ADR-0017 was corrected before it
was accepted (the list is at its end), and the amendment of ADR-0015 was made more exact in three places. Both are
**Accepted (2026-10-15)**; their decisions are those the owner approved in the M5b plan. ADR-0017 defers how a time is
corrected to M6 and lists the M5b constraints that M6's migration will have to revisit. No ADR is `Proposed` now.
