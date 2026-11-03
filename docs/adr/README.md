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
| [0014](0014-ai-provider-interface-and-invocation-recording.md) | The AI provider interface, prompt registry, invocation recording, and evaluation harness | Accepted; an amendment for M12 (embeddings through a separate `EmbeddingProvider`, 2026-10-25) was written **Proposed** and **accepted in part on 2026-10-26** (items 1, 2 without P-07 and P-08, 5, and 7 of its *Decision*); **on 2026-11-02** item 3 was accepted in part, items 4 and 6 as revised, the effects on other documents (with timing), and P-07; the bound of P-08, check (f)/P-14, and N-1 remain **Proposed** |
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
| [0025](0025-semantic-and-hybrid-retrieval.md) | Semantic and hybrid retrieval: embeddings, the `embed` stage, and fusion with keyword search | **Accepted in part (2026-11-02)**; written as Proposed on 2026-10-25 in M12. The owner accepted, as design intent, D1, D2 (with CD-1 to CD-5), D3 (except the sentence that a changed component version returns the existing run), D5, D6, D8, D10, D11, D12, and D14, and the parts of D7 and D9 not listed next. **Not accepted:** D4 (`SU`); D13 as a whole; in D7 the representation of the exact fused score; in D9 the placement of the P-12b fields, `passages.total` in hybrid mode, and the keyword half of hybrid. **Every parameter (P-ID), every gate item, P-14 to P-19, and E-1 remain Proposed or unresolved, except the values that the addenda list**; P-01 to P-06 may be built as adopted for drafting. It authorises no database operation, probe, N-1 run, evaluation, migration, commit, push, or change of infrastructure, and it changes no accepted ADR. **Addendum 2026-11-02:** P-07, P-13a, P-21a, P-21b (with A-7 = B1; the exclusion in D3 is lifted), and P-20 A were accepted later the same day. **Second addendum 2026-11-02 (after N-1 Gate 3):** P-09, P-12a, P-13b, P-13e, and P-13f were accepted; P-14 (`math.hypot` finite and in [1e-100, 1e100], at write and at read), P-16 (a fixed batch size defined in the implementation), and P-17 (M2) were decided; the placement of `coverage`, `embedder`, `test_only`, and semantic `passages.total` was decided; P-13d is not created; D4 as a section stays `SU`. **Later addenda 2026-11-02:** the S4 answers, and the S5 decisions D-01 to D-08 (P-10 and P-11 accepted as implementation parameters, not API parameters; the fused score, hybrid `passages.total`, `contributions`, the keyword half, the second positive-term check, an empty half, and marked words on hybrid hits decided; the items of D7 and D9 listed above as not accepted are, to that extent, decided). **Fifth addendum 2026-11-03:** the primary definition of relevance in D13 and O-3 is superseded by the Owner's EV-04 (the answer key is primary), and the polarity and experiencer report stays, read from the key only; D13 stays not accepted. **Sixth addendum 2026-11-03:** a literal mention is a descriptive count and not a relevance metric, probe T7 is a diagnostic only, and the final rules of the write guard, the stages of `eval retrieval`, the kept name of the confirmation variable, the separate `medatlas_test_` namespace of the test databases, and the precondition that the evaluation runs against an isolated database that no one else writes to (operator-enforced, not enforced by the code) are recorded (D14 is not edited). The record is in the ADR's *Acceptance record* |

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

M12 has not started. On 2026-10-25, after the owner had decided the open design questions of M12 in a planning record (`docs/reviews/M12-decisions.md`), ADR-0025 (semantic and hybrid retrieval) and an amendment to ADR-0014 (a separate `EmbeddingProvider`) were written as `Proposed`, to expose inconsistencies before any probe or implementation. **Nothing in ADR-0025 is accepted. On 2026-10-26 the owner accepted the amendment in part (items 1, 2 without P-07 and P-08, 5, and 7); the rest of it is still `Proposed`.**
Several parameters and sections are unresolved by design, the owner's route is to accept the ADR-0014 amendment first and ADR-0025 in part, and writing them authorises no database operation, probe, evaluation, implementation, or change of infrastructure. With ADR-0025, two ADRs are now wholly `Proposed` (ADR-0019 and ADR-0025); the sentence above that names ADR-0019 as the only one was true when
M11 closed. The accepted items of the amendment add to ADR-0014 and change none of its decisions; ADR-0025 changes no accepted ADR. Accepting part of the amendment completes only the first step of the owner's route and does not complete G-ADR.

**Update 2026-11-02.** The owner accepted ADR-0025 in part (the option called E2): the sections and the exclusions are in the row above and in the ADR's *Acceptance record*. With that, ADR-0019 is again the only ADR that is wholly `Proposed`, and G-ADR, as ADR-0025 defines it, is complete. The sentences of the paragraph above that say "Nothing in ADR-0025 is accepted", that two ADRs are wholly `Proposed`, that M12 has not started, and that G-ADR is not complete describe the position until that date. Items 3, 4, and 6 of the ADR-0014 amendment are still `Proposed`, and the amendment's own statements that ADR-0025 is Proposed describe 2026-10-26. The acceptance authorises no database operation, probe, N-1 run, evaluation, migration, commit, push, or change of infrastructure, dependencies, CI, or configuration.

**Update 2026-11-02 (later).** The owner decided the remaining prerequisites of S3: in the ADR-0014 amendment, item 3 was accepted in part (six checks), items 4 and 6 as revised, the effects row with timing, and P-07; in ADR-0025 an addendum accepts P-13a, P-21a, P-21b with A-7 = B1 (the exclusion in D3 is lifted), and P-20 A. ADR-0025 stays accepted in part: D4, D13, the fused-score representation of D7, the placement of the P-12b fields, hybrid `passages.total`, and the keyword half of hybrid are not accepted, and neither are P-08, P-14 to P-19, and E-1. The statements of the paragraphs above that items 3, 4, and 6 or P-07 are Proposed describe the position until that date. No decision of an earlier ADR changed.

**Update 2026-11-02 (after N-1 Gate 3).** N-1 Gate 3 was executed once (planning record 6.27: observations only). On the owner's decisions for S4 the ADR-0014 amendment gained a later acceptance record (P-14 decided, which defines check (f) of item 3) and ADR-0025 a second addendum (P-09, P-12a, P-13b, P-13e, P-13f accepted; P-14, P-16, P-17 decided; the placement of the P-12b fields `coverage`, `embedder`, and `test_only` and semantic `passages.total` decided). Still not accepted or unresolved: D4 as a section, D13, the fused-score representation of D7, `contributions`, hybrid `passages.total` and the keyword half of D9, P-08, P-10, P-11, P-15, P-18, P-19, E-1, and every `[gate]`. The statements of the paragraphs above that P-14, P-16, or P-17 are unresolved describe the position until that date. No decision of an earlier ADR changed.

**Update 2026-11-02 (S4).** The owner answered the remaining S4 questions (a search reply that fails the norm band is `503 embedder_unavailable`; `mode=hybrid` is a `422 validation_error` until S5; keyword mode does not emit the semantic-only fields; a bad stored vector is the generic `500` with no new public code) and granted a G-DB for S4 on the scope of the planning record (spent). ADR-0025 gained a third addendum recording these answers; S4 (search by meaning over HTTP, the web mode selector, the embed panel) is implemented and `make check` passes. Semantic retrieval is **not** reported complete: P-15, T4, T5, and T6 are open. No decision of an earlier ADR changed.

**Update 2026-11-02 (S5 decisions).** The owner accepted all eight S5 recommendations (planning record 6.30). ADR-0025 gained a fourth addendum: P-10 (RRF constant 60) and P-11 (list depth 100 per method) are accepted as implementation parameters, not API parameters, changed only by a dated ADR amendment and frozen before the S6 evaluation, which removes the contradiction between accepted D7 and SD-18; a hybrid fused score is the exact fraction converted to the nearest double without rounding; hybrid `passages.total` counts distinct passages placed within depth; hybrid hits carry `contributions` with each method's own rank and score; the keyword half is `passage_search_repo.search` extended with two columns; the positive-term check runs again at the start of the hybrid consistent read; an empty half does not change the mode; and only keyword-placed hybrid hits carry highlights. S5 is **not** started. The chain T4, T5, P-15 remains an open M12 closure item. No decision of an earlier ADR changed, and ADR-0014 needed no change.

**Update 2026-11-03 (S6 review).** The Owner resolved the conflict between EV-04 and O-3/ADR-0025 D13 (planning record 6.36, S-1): the answer key is the primary label for the primary retrieval metrics, a literal mention alone does not establish relevance, disagreements are reported, and the polarity and experiencer breakdowns of O-3 are kept wherever the answer key (or another approved annotation) supports them, never inferred from a mention. ADR-0025 gained a fifth addendum that says only this; D13 as a whole, its chance baseline and band, and the query set stay not accepted. The same instruction made the write guard of `eval retrieval` stricter than D14's wording ("unless an explicit override is set"): see the planning record (6.36, S-5), where it was surfaced. The Owner's third and fourth reviews (2026-11-03, planning records 6.37 and 6.38) settled it: the denied names have no override, the variable keeps its name, and the test databases keep their own namespace; the ADR's sixth addendum records that, and that a literal mention is a count only and probe T7 a diagnostic only. D14's text is not edited. No decision of an earlier ADR changed.

**Update 2026-11-03 (the Owner's remaining M12 decisions).** ADR-0025 gained a seventh addendum: P-15 was decided without a hard scan limit (the measured figures are recorded as measurements, not guarantees, to be revisited with a real model or a materially larger scale), P-18 and P-19 were accepted within their evidence (PostgreSQL 18.4), P-08 stays Proposed, E-1 stays unresolved, and migration 0020 is not authorised for the development database. Q2's numeric sub-item (a stated latency and memory budget) is open, so D6's sentence that the semantic and hybrid modes are not reported complete still stands. Planning record: `docs/reviews/M12-decisions.md` section 6.43.

**Update 2026-11-03 (Q2 = N3).** The Owner confirmed that no numeric performance budget is specified for M12 (no latency, passage-scope, peak-memory, or warning threshold; no hard scan limit; P-15 stands; the T5 figures are diagnostics of a synthetic workload and not guarantees; no warning mechanism is approved; no further K x 10 run is authorised). ADR-0025 gained an eighth addendum that amends D6 and W-1 accordingly: they are satisfied for M12 as a governance gate, no performance or scalability guarantee is claimed, and the budgets may be reconsidered when representative real-world workloads, provider behaviour, and operational requirements are available. The earlier update's statement that Q2's numeric sub-item is open is superseded. Planning record: `docs/reviews/M12-decisions.md` section 6.44.
