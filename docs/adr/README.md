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
| [0017](0017-temporal-context-document-date-and-new-fact-types.md) | Temporal context, the document date, and the observation and medication statement fact types | Accepted (2026-10-15; written as Proposed 2026-10-14); amendment of 2026-10-16 (M6: corrected times deferred again, a condition's JSON stays as accepted) written Proposed, Accepted (2026-10-20) |
| [0018](0018-human-verification-decisions-and-corrections.md) | Human verification: decisions, corrections as revisions, and what "verified" means | Accepted (2026-10-20; written as Proposed 2026-10-16; D1 to D6 resolved by the owner on 2026-10-20; D1 brought into the code the same day) |
| [0019](0019-browser-end-to-end-tests.md) | Browser end-to-end tests | **Proposed** (written 2026-10-16; deferred by the owner on 2026-10-20: not accepted, not rejected, installs nothing, not a requirement for M6) |
| [0020](0020-terminology-and-normalization.md) | Terminology and normalization: coding systems, mappings, and a stage that matches by rule before it asks a model | **Accepted for D1 to D4, with only the mechanisms and consequences they need (2026-10-21); D5 and the rest of the ADR not accepted, still Proposed** (written as Proposed 2026-10-20 in M7. The owner chose the terminology content that day, answered D1 to D5 on 2026-10-21 (D5 conditionally, not accepted), and decided to accept D1 to D4 only. Built and kept but not accepted: the privacy protections of the model call, the terminology digest and the refusal messages, and the reply checks beyond what D3 needs. Not accepted: D5, the UCUM licence and the 52 codes, which stay open: no legal review, no human review of the codes, no response from the Licensor, no public redistribution approved; and the choice of terminology content. The ADR's *Scope of the acceptance* lists what is pending) |
| [0021](0021-procedure-event-and-the-timeline.md) | Procedure and event facts, and the timeline | **Accepted (2026-10-22)**; written as Proposed the same day in M8. The owner accepted D1 to D6, with revised wording for D2, D3, D5, and D6 and two follow-ups (F1: a period with no stated end is treated as continuing after its start for the date filter; F2: the overview's axis has no label of its own). The acceptance says nothing about a real model: its tests use recorded and simulated answers |
| [0022](0022-provenance-explorer-and-integrity-checks.md) | The provenance explorer and the integrity checks | **Accepted (2026-10-23)**; written as Proposed on 2026-10-22 in M9. The owner approved the plan's decisions D1 to D5 on 2026-10-22 (not an acceptance) and accepted the ADR as a whole on 2026-10-23, after M9's final review and its documentation corrections: D5 hardening is deferred and gaps A to D are accepted as residual risks on the conditions in the ADR's *Amendments*. It does not say the database enforces them, and it does not close M9 |
| [0023](0023-synthetic-data-generator-and-evaluation-subjects.md) | The synthetic data generator, its answer key, and evaluation subjects | **Accepted (2026-10-23)**; written as Proposed the same day in M10. The owner answered the plan's three open questions (D1: the answer key is a versioned file, not a table; D2: evaluation subjects are kept out of four lists by default and their documents are never added to, moved, or given a new version; D3: volume is measured and reported, nothing changed) and, after the ADR was checked against the implementation, accepted it as a whole: D4 to D8 (the generator, the bounded trigger, `KeyOracle`, what `eval` scores, migration 0018) are covered. The review queue's linear cost and the timeline's cap of 500 are deferred. It does not say that a model reads these documents well, that CI has passed, or that 0018 is applied to the development database, and it changes no accepted ADR |
| [0024](0024-keyword-search-and-text-chunks.md) | Keyword search, text chunks, and the retrieval baseline | **Accepted (2026-10-24)**; written as Proposed the same day in M11. The owner answered the plan's five questions (PostgreSQL's built-in full-text search with the `simple` configuration; one named subject, with evaluation subjects searchable when named and no `purpose` parameter; the current revision's typed words of a fact; `GET /subjects/{id}/search`; a retrieval baseline made from the M10 answer keys), which authorised the work, and then accepted the ADR as a whole (D1 to D7, D3, D5, and D7 having been decided while building) with its documented limitations: ASCII-only case folding under the current locale, no Thai word segmentation, punctuation-dependent tokens, and passage links that open the latest parse without a parse-run identifier. It does not say that CI has passed, that migrations 0015 to 0019 are applied to the development database (it authorises no database operation), or that M11 is closed, and it changes no accepted ADR |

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
corrected to M6 and lists the M5b constraints that M6's migration will have to revisit.

M6 wrote ADR-0018 as `Proposed` on 2026-10-16 (decisions and corrections as revisions, the database rules that tie a fact's state
to its latest decision, concurrency and repeats, the review queue, the reviewer-feedback export, and a second deferral of
corrected times). The implementation (migration 0015, the `verification` module, and the review workspace) was found in the
working tree uncommitted and without an ADR when M6 was started, and the ADR was written from it and checked against it and its
tests. After the M6 closure review it was revised the same day: it said that `decision_number` as first built changed a condition's
JSON, which ADR-0017 had promised was unchanged; that the prompt is shown on the review item (name and version) and why not on a
fact; that nothing stops a person verifying their own correction; how the feedback export differs from `eval_case` rows; and it
listed six open decisions (D1 to D6) with their alternatives. A dated amendment was added to ADR-0017 recording the second deferral
of corrected times, and **ADR-0019** (browser end-to-end tests) was written as `Proposed` in the same pass.

On 2026-10-20 the project owner resolved ADR-0018's six decisions: **D1 = C** (the latest decision number is carried on the review
endpoints only, so a fact's JSON stays as ADR-0017 accepted it), **D2 = A** (the prompt's name and version on the review item only),
**D3 = (iii)** (no temporal correction in M6; a wrong time is remedied by rejecting the fact), **D4 = A** (a reviewer may verify their
own correction), **D5 = C** (reviewer feedback stays a file, with a loader planned for M17), and **D6 = A** (a verified fact is
reopened before it is corrected). **ADR-0018 and the ADR-0017 amendment are Accepted (2026-10-20).** Only D1 differed from the code
(the first build carried `decision_number` on every fact response); it was brought into line the same day, in a separate step: the
member is now on the review item only, the contract was regenerated, and `make check` passed. A decision record keeps its own number.
The owner also **deferred ADR-0019**. The statuses have no `Deferred`, so it stays `Proposed` (not accepted, not rejected), installs
nothing, and is not a requirement for M6. ADR-0019 was the only ADR that was `Proposed` at the close of M6.

The documents outside this directory that cite these ADRs (the roadmap, the M6 report, DATA-MODEL, ARCHITECTURE, AI-ARCHITECTURE,
EXTRACTION, EVALUATION) were written while the ADRs were `Proposed` and were brought up to these statuses on 2026-10-20. Their
dated history (the roadmap's 2026-10-16 change-log rows, the M6 report's account of that day) was kept as written, with dated notes
where a statement changed.

M7 wrote ADR-0020 as `Proposed` on 2026-10-20 (the terminology to load, the schema of coding systems and mappings, how a wording is matched,
the part a model may take and the checks on it, units, how a mapping is reviewed, and what asking again means). The roadmap says the
selection and licensing of the terminology subset is decided by ADR; the owner answered that one question before the work began
(a local sample of invented, plainly labelled codes, plus a UCUM subset of units; no licensed vocabulary in the repository), and the rest is
a design for the owner to accept. It listed five open decisions (D1 a mapping is not corrected; D2 a corrected fact is not remapped until
its version is normalized again; D3 a model is never asked about a unit; D4 a converted number is computed on reading and the table's
size; D5 the UCUM licence). **On 2026-10-21 the owner answered all five**: D1 to D4 are to stay as built (D1 with its limitation, that a
rejected mapping blocks its wording at that revision, stated plainly; D2 with the revision shown and earlier revisions told apart; D4
with source and target shown), and D5 was **answered conditionally, which is not an acceptance** (copyright notice and licence link added,
version label corrected to 2.2, provenance stated, the licence interpretation still unresolved, no public redistribution approved). **Those
answers are recorded in the ADR.** **Later the same day the owner decided to accept D1 to D4 only** and to keep D5 and its unresolved UCUM
questions separate, so ADR-0020 is **Accepted for D1 to D4, with only the mechanisms and consequences they need (2026-10-21)**. The criterion
is that a mechanism is accepted only if, without it, D1 to D4 would not work or would not be true as written. By it, what is accepted is: for
D1 and D2, the second target of `verification_decision`, the constraints that make a mapping unique per `(fact, revision, field)`, bound to its
revision, changed only in its state and only by a recorded decision, and a run identity that carries the wordings digest, so that asking again
after a fact changes is new work; for D3, that a unit is matched by rules and never reaches a model, with the one check of a reply that
discards a pair not in the list shown; for D4, the read-time conversion. **Built and kept, but not accepted:** the privacy protections of the
model call (still required by ADR-0016, the security baseline, and AGENTS.md), the terminology digest and the refusal messages (a run whose identity no longer holds is refused by ADR-0013's rule, not this ADR's), the other checks of a reply, and the other schema constraints. **Not accepted, and `Proposed`:** D5 (what decides whether the UCUM file
may be kept, shown, or shared), the choice of terminology content and the loader, the order of the review queue, and the golden evaluation. The
status line names both parts, and the ADR's *Scope of the acceptance* lists what is covered, what is built and kept, and what is pending. **This
is the first ADR accepted in part**: ADR-0014 was accepted whole, on the condition that it record a conflict with ADR-0013, and the amendments of
ADR-0013, ADR-0015, and ADR-0017 were accepted separately from their ADRs, but none of them left part of the same text `Proposed`. The statuses
above (`Proposed`, `Accepted`, `Superseded`) have no value for it; the status line says it in words, and the owner may want a rule for such a
case. Resolving D5, or accepting a part that is not accepted, will be a dated amendment or an ADR of its own. ADR-0019 is the only ADR that is
wholly `Proposed`.

M8 wrote ADR-0021 as `Proposed` on 2026-10-22 (the `procedure` and `event` fact kinds, their time, the `extract_facts` v2 prompt, and the
timeline's placement, order, filters, and interface) and the project owner **accepted it the same day**: all six decisions (D1 to D6), with revised
wording for D2, D3, D5, and D6, and two follow-ups (F1, F2), all recorded in the ADR. It changes no accepted ADR.

M9 wrote ADR-0022 as `Proposed` on 2026-10-22 (the read-only `provenance` module, the twenty-one integrity checks and what a report means, what M9 does not cover, how the
checks are run, and that constraint hardening is reported and not done). The project owner approved its five decisions that day and authorised the work to start
on them. M9's read-only final review (2026-10-23) found statements in the documentation that were wrong or overstated; they were corrected, a dated amendment recorded that D5 hardening is deferred and gaps A to D
are accepted as residual risks while the existing write paths remain the only supported ones, and **the owner then accepted the ADR as a whole on 2026-10-23**. It changes no accepted ADR.

M11 wrote ADR-0024 as `Proposed` on 2026-10-24 (PostgreSQL's built-in full-text search with the `simple` configuration, the `text_chunk` table and the `chunk` stage, which words of a fact are
searched, the query and the answer, and a retrieval baseline made from the M10 answer keys). The project owner answered the plan's five open questions on 2026-10-24 and authorised the work on them; that is not an
acceptance, and the ADR stayed `Proposed` until the owner **accepted it as a whole on 2026-10-24**, after M11 was built, documented, and checked, with its documented limitations (ASCII-only case folding in a database created
without a locale, no Thai word segmentation, punctuation-dependent tokens, passage links that open the latest parse). Its *Amendments* records the check against the implementation (three statements of detail clarified, no decision changed) and a second entry, approved by the owner on
2026-10-24, that supplements D5 by specifying the order of passages that tie on every earlier key: the order ends with the hash of the document's bytes and then the chunk's random id. That changes behavior only among
passages that tie (it has been in the code since commit `248b845`), and the order that the random id decides, between passages of documents with identical bytes, is deterministic for the stored rows but not guaranteed
to be reproducible across databases or chunk runs. The acceptance authorises no database operation and does not close M11, and neither does the approval of the amendment. ADR-0019 is the only ADR that is wholly
`Proposed`. It changes no accepted ADR.
