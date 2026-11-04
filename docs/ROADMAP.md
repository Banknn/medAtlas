# MedAtlas: Roadmap

Milestone-driven plan from a minimal runnable application to the long-term platform. Product intent:
[`PROJECT.md`](PROJECT.md). Design: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`DATA-MODEL.md`](DATA-MODEL.md),
[`AI-ARCHITECTURE.md`](AI-ARCHITECTURE.md). Rules: [`/AGENTS.md`](../AGENTS.md).

**Status:** M1 to M12 are complete (see [`milestones/`](milestones/)). **M11 was closed by the project owner on 2026-10-24**, who accepted its documented residual risks, unresolved (see [`milestones/M11.md`](milestones/M11.md)). **M12 was closed by the project owner on 2026-11-03**, who accepted its documented non-blocking matters, unresolved (see [`milestones/M12.md`](milestones/M12.md)): the closure is governance completion, with no numeric performance budget and no production performance guarantee; everything after it is plan only, and M13 is not started. **The development phase has been on hold since 2026-11-04** (a project status, not a milestone, and not a claim that anything for production is done; no next milestone is authorised and no restart date is set; see section 8 and the change log, 2026-11-04).
This roadmap is a plan, not a spec: each milestone gets a
concise implementation plan at its start (AGENTS.md §3) and a report at its end
(`docs/milestones/<ID>.md`).

---

## 1. How to Use This Roadmap

- Milestone IDs (`M1`, `M2`, ...) are **stable**. If a milestone is inserted or split, existing IDs
  are not renumbered; use suffixes (`M5a`) or append new IDs, and record the change in §6.
- Work **one milestone at a time**, in dependency order. Do not start a milestone until all its
  dependencies are complete and their reports written.
- "Scope" is a **ceiling, not a floor**: an agent may implement less if a simpler solution suffices, never more.

### Applies to every milestone (not repeated below)

- Follows the Definition of Done in AGENTS.md §3, including lint/format, passing tests, verified
  migrations and constraints, loading/empty/error states, updated docs, and a milestone report.
- Ends in a **runnable, demonstrable application state** with the full test suite green.
- Uses **synthetic data only**; normal CI uses **no live LLM**.
- Records significant decisions as ADRs; updates ARCHITECTURE / DATA-MODEL / AI-ARCHITECTURE if the
  design changes (and flags the change in the report).
- Updates `docs/PLAYBOOK.md` (the user guide) when it adds, changes, or removes anything users see, and the
  report says either `Playbook updated` (with the sections) or `Playbook reviewed; no user-facing changes`.
- Does not build anything listed under that milestone's "Out of scope" or in §3.

---

## 2. Changes from the Suggested Sequence

The suggested list was a starting point; the architecture suggests these changes.

| Change | Reason |
|---|---|
| **AI foundation and a minimal evaluation harness (M4) come before extraction (M5).** | AI-ARCHITECTURE requires the provider interface, invocation recording, fake/replay providers, and evaluation before any AI feature ships. Extraction without them would be unmeasured. |
| **Evidence and provenance structures are built *with* extraction (M5), not later.** | Every `ai_extracted` fact requires an evidence span and run provenance (DATA-MODEL §3.6). Retrofitting is a data migration risk. The later "Evidence & Provenance" milestone (M9) becomes the **explorer and integrity tooling** over structures that already exist. |
| **Terminology & Normalization (M7) added.** | Core to PROJECT.md and AI-ARCHITECTURE §7; absent from the suggested list. |
| **Synthetic data generator (M10) moves earlier** than the suggested position. | Retrieval and evaluation need volume and ground truth. Early milestones use small hand-authored synthetic fixtures. |
| **Search split into keyword (M11) and semantic/hybrid (M12).** | Keyword retrieval is the baseline that makes semantic/hybrid measurable, and each half is independently testable. |
| **Grounded Q&A (M13) before the knowledge graph, temporal reasoning, and agent.** | Single-shot grounded answering is the foundation the agent builds on; the agent uses graph and temporal tools, so it comes after them. |
| **Evaluation & Red Team (M17) is an expansion**, not a first introduction. | The harness exists from M4, and each AI milestone ships its own evaluation. |
| **Access Control & Audit (M19) added** as a gate. | Required before any non-local deployment (ARCHITECTURE §12). The current user is resolved in one place from M2, so M19 changes how the actor is determined, not every endpoint. |
| **M5 split into M5a (conditions end to end) and M5b (observations, medications, temporal).** | The original M5 combined a new pipeline, evidence model, three fact types, temporal resolution, and a golden set. Proving the pipeline on one type first reduces risk. |

---

## 3. Anti-Early-Implementation Rules

Enforcement matters more than the plan. These rules bind every agent.

1. **Earliest-milestone table (below) is binding.** If a capability is not in the current milestone,
   it does not appear in code, schema, API, or UI, even as a stub.
2. **No speculative schema.** A migration may create only tables/columns/constraints that the current
   milestone's code uses. No "for later" columns, enum values, or placeholder tables. Enumerations
   (fact origins, fact types, run stages, relation kinds) contain only the values in use and grow by
   migration. (DATA-MODEL describes the destination; each milestone builds only its slice.)
3. **No placeholder modules, endpoints, routes, or navigation items** for later milestones. Empty
   layers and "coming soon" UI are not created.
4. **No dormant abstractions.** Interfaces are introduced when the first real second use exists, with
   the exception of the AI provider interface (M4), which is required by design.
5. **If a later capability is genuinely needed earlier,** do not build it silently. Write down why,
   propose a roadmap amendment (§6), and wait for approval. If it blocks the milestone, build the
   *smallest* version, document it as pulled forward, and record the debt.
6. **Review check.** Before finishing, the agent inspects the diff and confirms: no table, endpoint,
   module, route, or dependency exists that belongs to a later milestone.
7. **Deferred ideas go in the milestone report** under "Deferred work", not into code.

### Earliest milestone for each capability

| Capability | Earliest milestone |
|---|---|
| Project skeleton, migrations tooling, health endpoint, UI shell | M1 |
| Subjects, documents, versions, upload, blob storage, `app_user` (local) | M2 |
| Processing runs, job queue, worker, segments, document viewer | M3 |
| AI provider interface, fake/replay providers, prompt registry, invocation records, evaluation harness | M4 |
| Facts (condition), source spans, evidence links, extraction pipeline, re-extraction idempotency | M5a |
| Observation and medication facts, temporal fields and resolution | M5b |
| Document date (optional, with precision, recorded on a version at upload): the anchor for document-date-relative phrases | M5b (amendment of 2026-10-14) |
| Verification decisions, corrections, review UI | M6 |
| Terminology, concept mapping, normalization | M7 |
| Procedure and event facts, timeline | M8 |
| Provenance explorer, integrity checks | M9 |
| Synthetic data generator | M10 |
| Text chunks, keyword search | M11 |
| Embeddings, vector search, hybrid retrieval | M12 |
| Interpretations, grounded answers, information gaps | M13 |
| Fact relations, graph exploration | M14 |
| Temporal relations, inconsistency flags, expanded date resolution | M15 |
| Agent loop and tools | M16 |
| Regression gating, red-team suite, evaluation dashboards, live-eval tooling | M17 |
| FHIR import/export | M18 |
| Authentication, roles, audit events | M19 |
| Experiments / sandbox | M20 |

---

## 4. Milestone Map

```text
M1 Foundation
 └─ M2 Document Ingestion
     └─ M3 Document Parsing & Processing Runs
         └─ M4 AI Foundation & Evaluation Harness
             └─ M5a Extraction: Conditions ─ M5b Observations, Medications, Temporal
                 ├─ M6 Human Verification ──┬─ M7 Terminology & Normalization
                 │                          └─ M8 Medical Timeline ── M15 Temporal Reasoning
                 ├─ M9 Evidence & Provenance Explorer   (needs M5a; best after M6)
                 └─ M10 Synthetic Data Generator        (needs M4, M5)
M10 ─ M11 Keyword Search ─ M12 Semantic & Hybrid (recommended, not required, for M13)
M11 + M6 ─ M13 Grounded Q&A ─┐
M6 + M7 ─ M14 Knowledge Graph ─┼─ M16 Research Agent  (also uses M8 timeline; M15 optional)
M4..M16 ─ M17 AI Evaluation & Red Team
M5, M7 ─ M18 FHIR / Interoperability
M19 Access Control & Audit   (gate before any non-local deployment; may be pulled forward by amendment)
M17 ─ M20 Research Sandbox
```

Order of implementation: M1 → M2 → … → M20 numerically, except where §6 amends it.

---

## 5. Milestones

Format per milestone: **Objective · Value · Scope · Major areas · Database · Backend · Frontend · AI ·
Tests · Deliverables · Out of scope · Depends on.**

---

### M1: Foundation

*Status: complete (2026-10-01). See [`milestones/M1.md`](milestones/M1.md).*

- **Objective.** A minimal, runnable, tested application skeleton with a repeatable development workflow.
- **Value.** *Developer:* every later milestone starts from a working, linted, tested, documented base
  with one command per task. *User:* an application that opens and reports it is healthy.
- **Scope.** Repository layout, backend and web skeletons, PostgreSQL connectivity, migration tooling,
  health endpoint, UI shell, CI, local development setup, first ADRs.
- **Major areas.** `platform` module, `web/core`, `web/components`, `web/pages`, tooling, CI, docs.
- **Database.** Migration tool and an empty baseline migration proving apply-from-empty. **No domain tables.**
- **Backend.** Language/framework per ADR. `platform`: configuration, DB connection and transactions,
  HTTP setup, consistent error shape, request correlation IDs, safe logging helper, OpenAPI
  description served. `GET /api/v1/health` (including DB check). Layer layout conventions established
  with the health endpoint only.
- **Frontend.** Framework per ADR. Shell: routing, API client, i18n scaffolding (no hardcoded strings),
  date/number formatting utilities, theme, accessibility baseline, shared loading/empty/error
  components, a status page showing backend health, and the research-use-only notice.
- **AI.** None.
- **Tests.** Unit; migration applied from empty in CI; API/contract test for health against the OpenAPI
  description; frontend component tests for loading/error states; accessibility lint; a test that the
  safe logger does not emit a sentinel string.
- **Deliverables.** Running API + web + Postgres via documented commands; `.env.example`; compose file
  for Postgres; CI pipeline; ADRs (backend stack, frontend stack, migration tool, API contract
  approach, repository layout); `docs/milestones/M1.md`.
- **Out of scope.** Any domain table or module, authentication, file storage, worker/queue, AI code,
  any medical concept in UI.
- **Depends on.** None. **Human decision required first:** confirm the technology stack proposed in the
  ADRs (AGENTS.md: major technology choices are surfaced).

---

### M2: Medical Document Ingestion

*Status: complete (2026-10-03). See [`milestones/M2.md`](milestones/M2.md).*

- **Objective.** Store synthetic subjects and immutable, hash-addressed documents and versions.
- **Value.** *User:* upload and browse synthetic documents per subject. *Developer:* the immutable
  source layer all provenance later depends on.
- **Scope.** Subjects, documents, document versions, upload, original download, local `app_user`,
  hand-authored synthetic fixtures.
- **Major areas.** `subject`, `document` (with its storage code), `platform`; `web/modules/subjects`,
  `web/modules/documents`.
- **Database.** `app_user` (seeded local user), `synthetic_batch` (minimal: label/source for fixtures),
  `subject` (`is_synthetic` check constraint, `purpose`, optional recorded demographics with precision),
  `document` (subject nullable; `subject_state` of `unassigned` or `assigned`), `document_subject_assignment`
  (append-only history), `document_version` (hash, storage ref, media type, size; unique on document +
  hash).
- **Backend.** Subject create/list/get (always marked synthetic). Document upload (multipart, subject
  optional), assign and reassign endpoints following DATA-MODEL 3.2a (reassignment only while no derived
  data exists; reason required; history recorded), idempotent by content hash within a document,
  media-type allowlist and size limit, immutable blob storage on a local directory (concrete code, no
  interface until a second backend exists), the current user resolved in one `platform` request context
  (always the local user for now), list/get documents and versions, and download of the original bytes.
  Upload is synchronous; nothing is processed.
- **Frontend.** Subjects list/create; document list per subject plus an unassigned-documents list with an
  assign action; upload form with progress, validation and error states; version detail with metadata;
  persistent "synthetic data only" indicator.
- **AI.** None.
- **Tests.** DB tests that constraints reject non-synthetic subjects, duplicate (document, hash), and an
  `assigned` state without a subject; assignment history and reassignment rules;
  upload validation (type, size, empty file, path-traversal filenames); idempotent upload; stored bytes
  unchanged and hash verified on read; API contract tests; frontend empty/loading/error states.
- **Deliverables.** Working upload/browse flow; synthetic fixture set (small, hand-authored, with a
  README stating they are synthetic); migrations; `docs/milestones/M2.md`; DATA-MODEL updated if
  refined.
- **Out of scope.** Parsing, text extraction, `processing_run`, worker, segments, document-type
  verification, subject suggestion, "move and re-derive" for wrongly assigned documents, deletion,
  search, any AI, any facts.
- **Depends on.** M1.

---

### M3: Document Parsing & Processing Runs

*Status: complete (2026-10-13). See [`milestones/M3.md`](milestones/M3.md).*

- **Objective.** Introduce asynchronous processing and turn document versions into addressable segments.
- **Value.** *User:* read a parsed document with its structure. *Developer:* the job/run machinery and
  location model every pipeline stage reuses.
- **Scope.** `processing_run` and queue, worker process, deterministic `parse` stage for plain text and
  Markdown, segments with locations, document viewer.
- **Major areas.** `processing`, `document`, `platform`; worker entry point; `web/modules/documents`.
- **Database.** `processing_run` (stage, target, status, attempt, component version, timestamps,
  sanitized error, validation summary column reserved only if used), `segment` (kind, ordinal/path,
  text, parent, parse run). Queue claim via row locking per ADR.
- **Backend.** Worker loop (claim, execute, record terminal state, bounded retry). Parser interface
  with plain-text and Markdown implementations (structure: sections, paragraphs). Endpoints: start parse
  (`202` + run), get run(s), list segments. Re-parse with a new parser version creates a new segment set
  and keeps the old one. Text-based PDF support only if a small, ADR-approved library makes it trivial;
  otherwise deferred.
- **Frontend.** Document viewer showing structured segments; processing status with polling; failed-run
  state with a safe message; parse history for a version.
- **AI.** None.
- **Tests.** Parser golden tests over fixtures; concurrent-worker claim test (a run is executed once);
  retry/failure behavior with sanitized errors; re-parse retains old segments; logs contain no document
  text (sentinel test); API and frontend states.
- **Deliverables.** Runnable API + worker + web; parser documentation (segment kinds and path
  conventions); migrations; `docs/milestones/M3.md`.
- **Out of scope.** OCR and scanned documents, chunking, embeddings, any AI call, `source_span`,
  facts, searching, document-type classification.
- **Depends on.** M2.

---

### M4: AI Foundation & Evaluation Harness

*Status: complete (2026-10-13). See [`milestones/M4.md`](milestones/M4.md).*

- **Objective.** Build the safe, replaceable AI layer and the means to measure AI behavior, before any
  medical AI feature exists.
- **Value.** *Developer:* a provider-neutral interface, deterministic offline providers, recorded
  invocations, and an evaluation runner. *User:* none directly (developers inspect invocations with a command and SQL).
- **Scope.** `ai` module and a minimal `evaluation` module, exercised by a **developer-only smoke task**
  that contains no medical logic.
- **Major areas.** `ai`, `ai/client`, `evaluation`, `platform`. No frontend work.
- **Database.** `prompt_version`, `ai_invocation` (outcome, validation details without text, hashes,
  `payload_state`), `ai_invocation_payload` (raw output, `purged_at`, optional captured input),
  `eval_dataset`, `eval_case`, `eval_run`, `eval_result`.
- **Backend.** Provider interface (structured generation; embeddings declared but **not** used until
  M12); capability declaration; **fake** and **replay** providers; prompt registry with immutable
  versions and output schemas; structured-output helper (parse → schema-validate → bounded retry);
  invocation recorder; payload purge command and retention setting (DATA-MODEL 3.15); closed-world id
  checking utility; evaluation runner that scores structured-output
  validity on a toy dataset. One real provider adapter **only if** an ADR selects one; it is
  configuration-gated, excluded from CI, and not required to complete the milestone.
- **Frontend.** None. A developer command prints an invocation and its outcome; the user-facing
  provenance views arrive in M5a and M9.
- **AI.** Interface, validation, recording, and evaluation mechanics. **No extraction prompts, no
  medical schemas.**
- **Tests.** Provider contract tests that run against fake and replay (and live, when explicitly
  enabled); malformed/oversized/refused model output handling; replay determinism; retry limits; prompt
  immutability; purge clears payloads and leaves invocation metadata intact; rendered input is not stored
  unless capture is enabled; evaluation runner reproducibility; invocation records contain what AI-ARCHITECTURE §13
  requires.
  *Clarified 2026-10-13 (see §6): the last item is verified for the §13 questions that M4's own entities answer. The
  links through `processing_run`, `source_span`/`evidence_link`, and `verification_decision`/`fact` are verified by the
  milestones that introduce those entities (M5a, M6).*
- **Deliverables.** Documented provider interface; example recorded (synthetic) interactions; evaluation
  harness docs; provider ADR; migrations; `docs/milestones/M4.md`.
- **Out of scope.** Facts, extraction, source spans, medical prompts, embeddings, retrieval, agents,
  secondary-judge models, dashboards, regression gating.
- **Depends on.** M3 (processing runs).

---

### M5a: Structured Extraction: Conditions End to End

*Status: complete (2026-10-14). See [`milestones/M5a.md`](milestones/M5a.md).*

- **Objective.** Prove the full extraction pipeline on one fact type: validated, evidence-linked,
  unverified `condition` facts.
- **Value.** *User:* see conditions extracted from a document with the exact supporting passage and clear
  AI labels. *Developer:* the validated pipeline, evidence structures, and first golden evaluation, built
  on the smallest fact type before more are added.
- **Scope.** Fact type **condition** only; the full extraction pipeline (AI-ARCHITECTURE §5); evidence and
  provenance structures; assertion attributes (polarity, experiencer, modality) and certainty.
- **Major areas.** `extraction`, `fact`, `ai`, `processing`; `web/modules/facts`.
- **Database.** `fact` (type, assertion attributes, origin = `ai_extracted` only, verification state
  defaulting to `unverified`, certainty, original wording, creating run), `condition` detail table,
  `fact_revision` (revision 1 only), `source_span`, `evidence_link` (fact → span only). Check
  constraints for the origin/provenance rule and every rule the database can express (DATA-MODEL §3.6).
  Temporal columns are **not** added here (M5b).
- **Backend.** `extract` stage: input selection, prompt rendering from versioned prompts authored in
  `extraction`, model call via `ai`, parse, schema validation, application-side quote location and offset
  computation, domain validation (enums, subject consistency), per-proposal accept/reject, transactional
  persistence, validation summary on the run. **Re-extraction is idempotent** and never alters human
  decisions (DATA-MODEL §3.6). Extraction is refused for a document with no assigned subject. List/get
  facts API with origin/state/certainty always present.
- **Frontend.** Per-document facts view: value, origin and verification badges, certainty, the source
  passage highlighted in context; extraction trigger and run status; rejected-proposal counts. The shared
  provenance component family (origin, state, certainty, "view source") is created here.
- **AI.** Condition extraction prompt and schema (v1); all validation layers; **golden evaluation set**
  (hand-authored synthetic documents with ground truth: negation, hedging, family history,
  abbreviations, adversarial/injection cases) with precision/recall, assertion accuracy, quote-found
  rate, fabricated-citation rate.
- **Tests.** Unit tests for each validation layer; fabricated-quote and fabricated-id rejection;
  injection-in-document test; golden evaluation via replay provider in CI; DB tests that `ai_extracted`
  facts without evidence are rejected; idempotent re-extraction; transactional all-or-nothing
  persistence; API and frontend tests.
- **Deliverables.** End-to-end flow: upload → parse → extract → view conditions; initial evaluation
  report; prompt v1; migrations; DATA-MODEL and AI-ARCHITECTURE updated for refinements;
  `docs/milestones/M5a.md`.
- **Out of scope.** Observation and medication facts, temporal fields and resolution, verify/correct/
  reject, `verification_decision`, terminology, procedure and event facts, rule-based extractors,
  inferred facts, relations, search, interpretations.
- **Inherited from M4 (clarification of 2026-10-13, §6).** The `processing_run_id` link on `ai_invocation` (added by
  migration), the run-level validation summary, and the `domain_invalid` outcome. Before any model-backed stage
  ships, M5a must resolve the conflict between ADR-0013's handler contract (the handler runs inside the transaction
  that marks the run `succeeded`) and ADR-0014's rule that a model is never called inside a transaction, by an
  amendment to ADR-0013 or a superseding ADR that is designed, tested through the worker, and accepted by the
  project owner. It must also select the first real provider by ADR.
- **Depends on.** M4.

---

### M5b: Structured Extraction: Observations, Medications, Temporal Context

*Status: complete (2026-10-15). ADR-0017 and the ADR-0015 amendment were accepted on 2026-10-15. Pushed, and remote CI
passed, on 2026-10-15; migrations 0013 and 0014 were applied to the development database on 2026-10-16. See
[`milestones/M5b.md`](milestones/M5b.md). The plan was approved by the
project owner on 2026-10-14 with the amendments below (section 6). The text of this entry is the original; where the
amendments change it, they win.*

- **Amended 2026-10-14 (approved).** (D1) A version gains an optional **document date with precision**, recorded by the
  uploader and set when the version is inserted: the one explicit anchor for resolving document-date-relative phrases (smallest
  slice: two nullable columns, optional upload fields, display; no editing). (D2) **Temporal context is stored per revision** in
  a table `fact_temporal` (not as columns on `fact`, which is immutable), with the original phrase, resolver version, anchor, and
  its own evidence (a `context` link to a located quote); it exists only for observations and medication statements, so
  **conditions get no temporal context in M5b**. (D3) The milestone closes on replay only; the live-model evaluation is not run
  and no API key is needed. Decisions: [ADR-0017](adr/0017-temporal-context-document-date-and-new-fact-types.md) and an
  amendment to ADR-0015, both written as Proposed and **Accepted 2026-10-15**.
- **Objective.** Extend extraction to observations and medication statements, and add honest temporal
  context.
- **Value.** *User:* labs and medications alongside conditions, with dates and their uncertainty.
  *Developer:* typed-detail pattern and deterministic date resolution proven before verification builds on them.
- **Scope.** Fact types **observation, medication_statement**; temporal fields and deterministic
  resolution of absolute dates and document-date-relative phrases.
- **Major areas.** `extraction`, `fact`; `web/modules/facts`.
- **Database.** Typed detail tables for the two types; temporal columns on `fact` (phrase, bounds,
  precision, basis, temporal certainty); constraints for unit/value consistency where expressible.
- **Backend.** Extraction schemas and prompts v2 (new types and temporal phrases); deterministic temporal
  resolver (unknown stays unknown; never defaults to the document date); domain validation of units and
  values; facts API extended.
- **Frontend.** Facts view for the new types; temporal display using `core` formatting with precision;
  uncertainty indicators.
- **AI.** Prompt/schema v2; golden set extended (units, conflicting values, medication status wording,
  relative dates); **evaluation re-run to confirm no regression on conditions**.
- **Tests.** Resolver unit tests including precision and ambiguity edge cases; unit-handling tests;
  extended golden evaluation via replay; DB constraint tests for the new tables.
- **Deliverables.** Extended extraction; updated evaluation report; migrations;
  `docs/milestones/M5b.md`.
- **Out of scope.** Verification actions, concept mapping, procedure and event facts (M8), temporal
  relations between facts (M15), rule-based extractors, inferred facts.
- **Depends on.** M5a.

*References to "M5" elsewhere in this document mean M5a and M5b together.*

---

### M6: Human Verification

*Status: **CLOSED (2026-10-20)**: complete in code and documentation (2026-10-16); committed as `5dec012`, `5a32642`, and
`84a6b19`, pushed to `origin/main`, and remote CI passed (run 39424819111); migration 0015 was rehearsed on a restored copy of the
development database and passed, and is still not applied to the development database itself (section 6). On 2026-10-20 the
project owner resolved the open decisions: [ADR-0018](adr/0018-human-verification-decisions-and-corrections.md) (written as Proposed 2026-10-16) and the amendment to
ADR-0017 are **Accepted (2026-10-20)**, and [ADR-0019](adr/0019-browser-end-to-end-tests.md) (browser tests) stays **Proposed**,
deferred by the owner and not a requirement of M6 (section 6). See [`milestones/M6.md`](milestones/M6.md). Most of the implementation was found
uncommitted in the working tree, with no ADR, report, or documentation, when M6 was started, and was adopted, audited, tested, and
finished at the project owner's direction (section 6). The text of this entry is the original; where the refinements in section 6
change it, they win.*

- **Objective.** Let a reviewer verify, correct, or reject facts, with a full audit history.
- **Value.** *User:* a fast review workflow with source beside value. *Developer:* the only legitimate
  path to `verified`/`corrected`, enforced by the database.
- **Scope.** Review queue, decisions, corrections as revisions, rejection, reviewer-feedback capture.
- **Major areas.** `verification`, `fact`; `web/modules/verification`.
- **Database.** `verification_decision` (reviewer, decision, reason, resulting revision; target via
  explicit foreign keys with a check, fact only for now); `fact_revision` extended to correction
  revisions; constraints so `verified`/`corrected` require a decision and states agree with the latest
  decision.
- **Backend.** Queue endpoints (deterministic, explainable ordering, e.g., hedged or validation-warning
  first); decision endpoints (idempotent, concurrency-safe); `fact` service applies state transitions
  and writes revisions; default read paths exclude `rejected` (DATA-MODEL §4.4). Reviewer decisions
  export as evaluation cases.
- **Frontend.** Review workspace: queue, source passage beside extracted value, highlighted span,
  model/prompt/version info, keyboard shortcuts, correction form, undo/reopen, clear feedback,
  accessible and responsive; fact views updated for verification state.
- **AI.** None new; feedback becomes evaluation data (reviewer label, reason).
- **Tests.** State-machine tests including illegal transitions; DB tests that no path sets
  `verified` without a decision; concurrent reviewers; revision history preserves original AI content;
  default views exclude rejected; keyboard/accessibility tests; end-to-end review journey.
- **Deliverables.** Working review flow; reviewer-feedback → evaluation-case export; migrations;
  `docs/milestones/M6.md`.
- **Out of scope.** Roles/permissions, multi-reviewer consensus, mapping review (M7), document-attribute
  review, interpretation feedback, auto-verification of any kind, authentication.
- **Depends on.** M5a and M5b.

---

### M7: Terminology & Normalization

*Status: complete (2026-10-21). See [`milestones/M7.md`](milestones/M7.md). The project owner chose the terminology to
load on 2026-10-20 (a local sample of invented, plainly labelled codes plus a UCUM subset of units; no licensed vocabulary) and answered
the five open decisions on 2026-10-21 (D1 to D4 kept as built, D5 accepted conditionally); the design is written down in
[ADR-0020](adr/0020-terminology-and-normalization.md), which is **Proposed**, not accepted, and the UCUM licence interpretation is
unresolved. The text of this entry is the original; where the refinements in section 6 change it, they win.*

*Pointer, added 2026-10-21 after M7 closed (the text above is left as written): what this entry says about ADR-0020 being "Proposed" and
about D5 being "accepted conditionally" was true when written. Its current status is in the change-log row of 2026-10-21 "ADR-0020
accepted for D1 to D4 only" (section 6): D1 to D4 are accepted within the scope the ADR states, "accepted conditionally" for D5 meant
that D5 was answered conditionally, and D5 is not accepted.*

- **Objective.** Map extracted wording to standard concepts without replacing the original.
- **Value.** *User:* normalized terms and units, reviewable. *Developer:* a validated reference-data
  layer that blocks hallucinated codes.
- **Scope.** Terminology loading, deterministic normalization, AI-suggested candidates validated against
  loaded concepts, mapping review.
- **Major areas.** `terminology`, `extraction`, `verification`; `web/modules/terminology`.
- **Database.** `terminology_system`, `concept`, `concept_mapping`; `verification_decision` target
  extended to mappings.
- **Backend.** Loader for a small, license-safe terminology subset (selection and licensing by ADR);
  `normalize` stage: exact/rule matching, deterministic unit normalization, AI-suggested candidates
  with code validation; mapping endpoints; mapping review via M6 machinery.
- **Frontend.** Mappings displayed beside original wording; mapping review; concept lookup.
- **AI.** Candidate-suggestion prompt/schema; evaluation of mapping accuracy and invalid-code rate.
- **Tests.** Unknown AI-suggested code is discarded and counted; unit conversion tables; original
  wording retained; mapping state transitions; golden mapping evaluation via replay.
- **Deliverables.** Loaded sample terminology and loader docs; normalization in the pipeline;
  migrations; `docs/milestones/M7.md`.
- **Out of scope.** Embedding-based mapping, full licensed vocabularies, mapping hierarchies/graph
  traversal, FHIR code systems handling, terminology server integration.
- **Depends on.** M6.

---

### M8: Medical Timeline

*Status: complete (2026-10-22). See [`milestones/M8.md`](milestones/M8.md) for the commits, the push, and the CI result. The decisions it makes are
written down in [ADR-0021](adr/0021-procedure-event-and-the-timeline.md), **Accepted (2026-10-22)** by the project owner (all six decisions D1 to
D6, with revised wording for D2, D3, D5, and D6, and two follow-ups, F1 and F2). No plan approval was recorded for M8, which was started on the
roadmap entry below and the notes of section 8. Where section 6 (2026-10-22) refines the entry, it wins; the text of this entry is the original.*

- **Objective.** Show a subject's facts over time, honestly representing precision and uncertainty.
- **Value.** *User:* a longitudinal view across documents. *Developer:* the first read-side projection
  and the event/procedure fact types it needs.
- **Scope.** Add `procedure` and `event` fact types; timeline query and visualization.
- **Major areas.** `fact`, `extraction`, `timeline`; `web/modules/timeline`.
- **Database.** Typed detail tables for `procedure` and `event`. No timeline table (a query over facts).
- **Backend.** Extraction schema/prompt extended (v2) and re-evaluated; timeline service with filters
  (type, origin, verification state, date range); explicit handling of undated facts and imprecise dates.
- **Frontend.** Accessible timeline: precision-aware placement, uncertainty and state rendering,
  "undated" lane, filters (e.g., verified only), jump to source passage; locale/timezone-aware
  formatting from `core`.
- **AI.** Extraction v2 prompts; evaluation re-run to confirm no regression on existing types.
- **Tests.** Ordering and precision rules; undated handling; locale/timezone formatting; golden
  evaluation including new types; accessibility of the visualization (keyboard navigation, text
  alternatives).
- **Deliverables.** Timeline page; updated golden set; migrations; `docs/milestones/M8.md`.
- **Out of scope.** Temporal relations between facts, inconsistency detection, causal or clinical
  interpretation of ordering, cross-subject timelines, forecasting.
- **Depends on.** M6 (M7 recommended, not required).

---

### M9: Evidence & Provenance Explorer

*Status: complete and closed (2026-10-23). See [`milestones/M9.md`](milestones/M9.md) for the commits, the push, and the CI result. The decisions it makes are written down in
[ADR-0022](adr/0022-provenance-explorer-and-integrity-checks.md), **Accepted (2026-10-23)**: the project owner approved its decisions D1 to D5 on 2026-10-22 and authorised the work to start on them, and accepted the ADR as a whole on
2026-10-23, after M9's final review, with D5 hardening deferred. Where section 6 (2026-10-22 and 2026-10-23) refines the entry, it wins; the text of this entry is the original.*

- **Objective.** Make the evidence and provenance structures inspectable and verifiably intact.
- **Value.** *User:* see a fact's complete history in seconds (the success criterion in PROJECT.md §12).
  *Developer:* tooling that detects data-integrity violations.
- **Scope.** Read-side provenance views and integrity checks. No new fact-producing behavior.
- **Major areas.** `fact`, `document`, `processing`, `ai`; `web/modules/provenance`.
- **Database.** Only integrity views/queries and any constraint hardening discovered by the checks.
- **Backend.** Provenance service assembling the full chain (fact → revisions → decisions → evidence →
  span → segment → version → parse run; and the extraction run → invocation → prompt version);
  integrity checker (quote equals source substring, no orphans, provenance completeness, state/decision
  agreement), runnable on demand and in CI.
- **Frontend.** Provenance panel for any fact; evidence list with roles; data-health report.
- **AI.** None.
- **Tests.** Tampered-quote and orphaned-record fixtures are detected; completeness test over pipeline
  output; provenance API contract; UI states.
- **Deliverables.** Provenance explorer; integrity command and report; `docs/milestones/M9.md`.
- **Out of scope.** Audit events, authentication/access control, new fact types or relations, fact-to-fact
  evidence (inferred facts), exporting provenance in standard formats (M18).
- **Depends on.** M5 (best after M6).

---

### M10: Synthetic Medical Data

*Status: complete and closed (2026-10-23): committed, pushed, and the remote CI passed; the project owner approved closing it on 2026-10-23 and accepted its documented residual risks, which closing does not resolve. See [`milestones/M10.md`](milestones/M10.md) for the commits, the push, the CI results, and the closure. The decisions it makes are written down in
[ADR-0023](adr/0023-synthetic-data-generator-and-evaluation-subjects.md), **Accepted (2026-10-23)**: the project owner answered the three open questions of the plan on 2026-10-23 (the answer key is a versioned file and not a
table; evaluation subjects are kept out of four lists by default; volume is measured and reported, not changed), which authorised the work, and accepted the ADR as a whole later the same day, after it was checked against the
implementation. Where section 6 (2026-10-23) refines the entry, it wins; the text of this entry is the original.*

- **Objective.** Generate large, deterministic, ground-truth-labeled synthetic data.
- **Value.** *Developer:* volume and answer keys for evaluation, retrieval, and load testing without any
  real data. *User:* realistic demo subjects.
- **Scope.** Seeded generator producing subjects, underlying ground-truth histories, and rendered
  documents with controlled noise.
- **Major areas.** `synthetic`, `evaluation`, `subject`, `document`.
- **Database.** `synthetic_batch` extended (generator, version, seed, parameters, ground-truth flag);
  ground truth stored in evaluation tables; evaluation subjects use `purpose = evaluation`.
- **Backend.** Deterministic, template- and rule-based generator (fixed seed ⇒ identical output):
  underlying ground-truth facts and timelines rendered into varied document styles with abbreviations,
  negation, hedging, family history, unit variation, and layout noise. Command-line and admin API
  trigger. Names and values come from invented lists, not real datasets.
- **Frontend.** Minimal generation page (parameters, batch list); generated subjects flagged clearly.
- **AI.** None required (LLM-assisted rendering is deferred). Generated sets become evaluation datasets.
- **Tests.** Determinism by seed; ground truth consistent with rendered text; no ground truth reachable
  from `fact` tables or the pipeline's inputs; noise operators covered; generated documents flow through
  M3 and M5 end to end.
- **Deliverables.** Generator, generated golden datasets (versioned), documentation of noise operators
  and their limits ("realistic enough to exercise workflows", not a claim of clinical realism);
  `docs/milestones/M10.md`.
- **Out of scope.** LLM-generated documents, real-data-derived distributions, scanned/OCR rendering,
  FHIR synthetic bundles (M18), claims of clinical validity.
- **Depends on.** M4, M5 (M6 recommended).

---

### M11: Keyword Search

*Status: complete and closed (2026-10-24): committed, pushed, and the remote CI passed (the first CI run, on `2977715`, failed in the web job; the fix commit `248b845` passed, run 40014687313, and so did the documentation commits after it); the project owner approved closing it on 2026-10-24 and accepted its documented residual risks, which closing does not resolve. See [`milestones/M11.md`](milestones/M11.md) for the commits, the CI results, and the closure. The decisions it makes are written down in
[ADR-0024](adr/0024-keyword-search-and-text-chunks.md), **Accepted (2026-10-24)**: the owner's five answers of that day authorised the work, and the owner then accepted the ADR as a whole, with its documented limitations. Where section 6 (2026-10-24) refines the entry, it wins; the text of this
entry is the original.*

- **Objective.** Find documents and facts by keyword, with explainable, location-preserving results.
- **Value.** *User:* search across a subject's documents and facts. *Developer:* chunking and a
  measurable retrieval baseline.
- **Scope.** Deterministic chunking, full-text search, filters, retrieval evaluation.
- **Major areas.** `search`; `web/modules/search`.
- **Database.** `text_chunk` (segment mapping, offsets), full-text indexes.
- **Backend.** `chunk` stage; keyword retrieval over chunks and facts; filters (subject, document type,
  fact state, date); results include method, score, and chunk → segment → version mapping;
  default-view rule (`rejected` excluded); retrieval evaluation (recall@k, MRR) on M10 labeled queries.
- **Frontend.** Search page with filters, highlighted matches, "why matched", result-to-source
  navigation, empty/error states.
- **AI.** None. Retrieval evaluation harness extended.
- **Tests.** Chunk-to-span mapping correctness; filter behavior; result explanation; retrieval
  evaluation baseline recorded; query-injection safety.
- **Deliverables.** Search feature; baseline retrieval metrics; migrations; `docs/milestones/M11.md`.
- **Out of scope.** Embeddings, vector indexes, semantic or hybrid ranking, rerankers, answer
  generation, query rewriting by AI.
- **Depends on.** M10 (data volume), M5.

---

### M12: Semantic & Hybrid Retrieval

*Status: **closed by the project owner on 2026-11-03** (see [`milestones/M12.md`](milestones/M12.md), *Closure*). Implemented through S6, committed (`6559737`), pushed, and the remote CI passed on the re-run of its one failed job (a flaky M10 test that M12 did not touch; run 41591712064); the follow-up (probes T4, T6, and T5, the comparison report, and the fix of that M10 race) was done on the Owner's answers of 2026-11-03 and is recorded in the decision sheet, 6.42. On 2026-11-03 the Owner decided P-15 (no hard scan limit), accepted P-18 and P-19 (PostgreSQL 18.4), kept P-08 Proposed and E-1 unresolved, and did not authorise migration 0020 for the development database (decision sheet 6.43). On the same day the Owner confirmed **Q2 = N3** (no numeric performance budget is specified for M12), and ADR-0025's eighth addendum amended D6 and W-1: they are satisfied for M12 as a governance gate, with no budget and no performance guarantee (decision sheet 6.44). The Owner then approved the closure the same day, accepting the documented non-blocking matters (P-08 Proposed, E-1 unresolved, the draft amendment of the comparison specification, the two diagnostic `DISAGREE` cells, ADR-0025 accepted in part, the unreviewed Thai strings); the closure is not a production performance guarantee, not approval to apply migration 0020 to the development database, and not the start of M13. Embeddings are made by a fake, test-only embedder; no live model or network was used. See [`milestones/M12.md`](milestones/M12.md) and [`reviews/M12-decisions.md`](reviews/M12-decisions.md). Where this section's plan differs, the report wins.*

- **Objective.** Add embedding-based retrieval and deterministic hybrid fusion, measured against the
  keyword baseline.
- **Value.** *User:* find content by meaning. *Developer:* evidence of whether semantic retrieval
  actually helps.
- **Scope.** `embed` stage, vector storage/index, hybrid fusion, comparative evaluation.
- **Major areas.** `search`, `ai`; `web/modules/search`.
- **Database.** `embedding` (chunk, model identifier/version, dimension, vector; unique per chunk and
  model); vector index per ADR.
- **Backend.** Provider `embed` capability activated; embedding stage and rebuild on model change;
  vector and hybrid retrieval with deterministic fusion; retrieval results explain per-method
  contribution.
- **Frontend.** Mode selector (keyword / semantic / hybrid); per-result explanation.
- **AI.** Embedding models via the provider interface (fake/replay embeddings in CI).
- **Tests.** Deterministic fake embeddings for CI; model-change rebuild; fusion unit tests;
  comparative retrieval evaluation (keyword vs semantic vs hybrid); chunk-to-source integrity.
- **Deliverables.** Hybrid search; comparison report; vector-store ADR; migrations; `docs/milestones/M12.md`.
- **Out of scope.** Model-based rerankers, answer generation, query rewriting, cross-subject research
  retrieval, knowledge graph.
- **Depends on.** M11.

---

### M13: Grounded Question Answering

- **Objective.** Answer questions about a subject strictly from retrieved evidence, with verified citations
  and honest refusal.
- **Value.** *User:* labeled AI answers with checkable citations or a clear "insufficient evidence".
  *Developer:* the grounding-and-citation-verification mechanism.
- **Scope.** Single-shot, single-subject retrieval-then-answer; claim-level grounding; refusal policy.
- **Major areas.** `research`, `search`, `ai`, `fact`; `web/modules/research`.
- **Database.** `ai_interpretation`, interpretation claims with per-claim grounding status,
  `information_gap`, `evidence_link` extended to interpretation targets.
- **Backend.** Retrieve → grounded prompt → structured claims → deterministic citation checks
  (AI-ARCHITECTURE §8.3) → store as `ai_interpretation`; `insufficient_evidence` records an
  `information_gap`; deterministic clinical-advice refusal check; uses default-view rules for facts as
  evidence. Async via `processing_run` (`answer` stage).
- **Frontend.** Question page; answer rendered as AI interpretation with claim-level citations that open
  the source passage; unsupported claims visibly flagged; insufficient-evidence and declined states;
  research-use notice. No styling that resembles verified fact.
- **AI.** Answer prompt/schema; evaluation for citation validity, claim support, unanswerable
  questions, clinical-advice refusal, injection via retrieved text.
- **Tests.** Fabricated-id and fake-quote rejection; unanswerable questions yield insufficient
  evidence; refusal behavior; injection fixtures; evaluation via replay.
- **Deliverables.** Working Q&A; evaluation report; migrations; `docs/milestones/M13.md`.
- **Out of scope.** Multi-step or tool-using agents, cross-subject questions, knowledge graph use,
  temporal reasoning, converting claims into facts, any treatment/diagnosis behavior.
- **Depends on.** M11 and M6 (facts-as-evidence labeling). M12 (hybrid retrieval) is recommended for
  quality but not required; Q&A can start on keyword retrieval.

---

### M14: Medical Knowledge Graph

- **Objective.** Represent and explore **relationships stated in sources** between facts and concepts.
- **Value.** *User:* navigate how conditions, medications, observations, and events relate in a
  subject's record. *Developer:* a relational graph with the same provenance rules as facts.
- **Scope.** Fact relations extracted, validated, and verified; per-subject graph exploration.
- **Major areas.** `fact` (relations), `extraction`, `terminology`; `web/modules/graph`.
- **Database.** `fact_relation` (source fact, target fact, relation kind, origin, verification state,
  certainty, evidence), constraints mirroring fact rules; graph traversal via recursive SQL unless an
  ADR proves a graph store necessary.
- **Backend.** Relation extraction stage (relations must be *stated in the document*, with evidence);
  review via M6 machinery; neighborhood and path queries; default-view rules.
- **Frontend.** Graph/neighborhood exploration with provenance on every edge, accessible alternative
  (list/table) view, filters by state.
- **AI.** Relation extraction prompt/schema and evaluation (precision/recall on stated relations;
  rejection of world-knowledge relations not in the text).
- **Tests.** Relations without evidence rejected; no "inferred from world knowledge" edges; traversal
  correctness; evaluation via replay.
- **Deliverables.** Graph exploration; relation evaluation; ADR on graph storage; migrations;
  `docs/milestones/M14.md`.
- **Out of scope.** Dedicated graph database (unless ADR), ontology reasoning, clinical inference from
  medical knowledge (e.g., "drug X treats condition Y" not stated in the record), cross-subject graphs,
  external knowledge-base import.
- **Depends on.** M6, M7.

---

### M15: Temporal Reasoning

- **Objective.** Compute and expose temporal relationships and inconsistencies deterministically.
- **Value.** *User:* see ordering, overlaps, and flagged date conflicts. *Developer:* a tested temporal
  engine rather than model arithmetic.
- **Scope.** Expanded relative-date resolution, interval relations, inconsistency flags.
- **Major areas.** `fact`/`timeline`, `extraction`; `web/modules/timeline`.
- **Database.** Temporal relation kinds in `fact_relation` (or a justified separate table), flag
  storage for detected inconsistencies.
- **Backend.** Deterministic resolver for relative expressions anchored to explicit reference points;
  interval relation computation (before/after/overlaps/during/ongoing); inconsistency detection (flags
  only, with evidence); AI may propose temporal links from text, validated deterministically.
- **Frontend.** Relations overlay on the timeline; inconsistencies panel with evidence; explanation of
  how each time was resolved.
- **AI.** Temporal-link proposal prompt; temporal evaluation set.
- **Tests.** Property-style tests of interval relations; resolver unit tests including ambiguity and
  timezone/precision edge cases; inconsistency fixtures; evaluation via replay.
- **Deliverables.** Temporal engine and docs; evaluation report; migrations; `docs/milestones/M15.md`.
- **Out of scope.** Clinical significance of timing, causal inference, prognosis or forecasting,
  automatic correction of conflicting data.
- **Depends on.** M8, M14.

---

### M16: Evidence-Grounded Research Agent

- **Objective.** A bounded, fully traced agent that answers multi-step research questions using
  read-only tools.
- **Value.** *User:* deeper questions answered with the same grounding guarantees. *Developer:* a safe
  agent loop whose power is limited by code.
- **Scope.** Explicit orchestration, read-only tools, budgets, traces, human gates.
- **Major areas.** `research`, `ai`, `search`, `fact`, `timeline`, graph; `web/modules/research`.
- **Database.** Tool-call and step trace records (under one `processing_run`); agent configuration
  limits recorded per run.
- **Backend.** Application-controlled loop; allow-listed tools (search, fetch segment, fetch facts,
  graph neighborhood, timeline query, concept lookup) with validated arguments; hard step/time/token
  limits; outputs are `ai_interpretation` plus **proposals** that follow the normal validate →
  unverified → human path; the agent cannot verify, correct, reject, or delete.
- **Frontend.** Run view showing plan, tool calls, evidence gathered, stop reason; approve/discard
  proposals; budget indicators.
- **AI.** Agent prompts; evaluation of tool-use correctness, budget adherence, groundedness, and
  injection resistance.
- **Tests.** Budget enforcement in code; disallowed-tool and invalid-argument rejection; injection via
  tool results cannot expand capabilities; trace completeness; deterministic replay of agent runs.
- **Deliverables.** Agent feature; trace documentation; evaluation report; `docs/milestones/M16.md`.
- **Out of scope.** Write/mutate tools, autonomous verification, external web or API access,
  multi-agent systems, long-term agent memory, cross-subject research without an explicit design, any
  treatment/diagnosis behavior.
- **Depends on.** M13 and M14, plus the M8 timeline query (used as a tool). M15 temporal reasoning is
  optional: if present it is exposed as an additional read-only tool.

---

### M17: AI Evaluation & Red Team

- **Objective.** Mature evaluation into a regression gate and a systematic adversarial program.
- **Value.** *Developer:* changes to prompts, schemas, models, or pipelines are measured and gated.
  *Researcher:* comparable results over time.
- **Scope.** Regression thresholds in CI, expanded red-team suite, comparison dashboards, live-eval
  tooling, calibration reporting.
- **Major areas.** `evaluation`; `web/modules/evaluation`.
- **Database.** Extensions to evaluation tables only (thresholds, tags, run comparisons) as needed.
- **Backend.** Threshold-based regression gate over recorded evaluation runs; adversarial suites
  (prompt injection, fabricated citations, clinical-advice requests, cross-subject leakage, malformed
  output); explicitly invoked live-model evaluation command; calibration and cost/latency reports;
  optional, clearly labeled secondary LLM judge.
- **Frontend.** Run comparison, failure browser with source context, trend views.
- **AI.** Evaluation of every AI capability that exists, including M16.
- **Tests.** Gate fails on seeded regressions; adversarial suites are deterministic in CI; evaluation
  results reproducible from recorded runs.
- **Deliverables.** CI regression gate; red-team suite and report; evaluation dashboards; docs;
  `docs/milestones/M17.md`.
- **Out of scope.** New product capabilities, training or fine-tuning models, using judge models as
  the sole measure, making live-model evaluation part of required CI.
- **Depends on.** M4–M16 (the capabilities it evaluates).

---

### M18: FHIR / Interoperability

- **Objective.** Map between MedAtlas facts and FHIR resources, preserving provenance.
- **Value.** *Interoperability engineer:* export and import of synthetic bundles with round-trip tests.
- **Scope.** Export facts as FHIR resources; import synthetic FHIR bundles as `origin = imported`.
- **Major areas.** `interop`, `fact`, `terminology`; `web/modules/interop`.
- **Database.** Import-run recording (via `processing_run` stage `import`), external identifier mapping.
- **Backend.** Documented mappings (condition, observation, medication statement, procedure, encounter);
  FHIR Provenance representation of origin and verification; validation of incoming bundles; imported
  facts keep source system identifiers and follow the same state rules (never auto-`verified`). The
  internal model is not reshaped to fit FHIR.
- **Frontend.** Import/export pages with validation report and state indicators.
- **AI.** None required.
- **Tests.** Round-trip tests on synthetic bundles; invalid-bundle rejection; mapping loss reporting;
  provenance preserved in export.
- **Deliverables.** Mapping documentation; FHIR ADR; synthetic example bundles; `docs/milestones/M18.md`.
- **Out of scope.** Live FHIR server integration, SMART/OAuth flows, terminology server, bulk data APIs,
  real patient data import.
- **Depends on.** M7, M8 (and the fact types being mapped).

---

### M19: Access Control & Audit

- **Objective.** Authentication, roles, and audit so a non-local deployment is possible.
- **Value.** *Operator:* safe multi-user use. **Gate:** required before any deployment beyond a
  single local user (ARCHITECTURE §12).
- **Scope.** Authentication, roles, authorization at controllers, audit events, protection of raw model
  I/O and documents.
- **Major areas.** `platform`, controllers across modules, `app_user` extension; `web/core` auth.
- **Database.** `app_user` extended (credentials/identity per ADR, roles), `audit_event`.
- **Backend.** Authentication and session handling per ADR; role checks (e.g., admin, researcher,
  reviewer); audit of exports and role changes; if a raw-model-output inspection endpoint is wanted, it
  is added here, role-protected and audited (none exists before this milestone); rate limiting basics;
  secure defaults.
- **Frontend.** Sign-in/out, role-aware navigation, access-denied states.
- **AI.** None.
- **Tests.** Authorization tests on every endpoint (deny by default); audit completeness; session
  handling; any raw-output access is restricted and audited.
- **Deliverables.** Authenticated application; security ADR and threat-model notes; `docs/milestones/M19.md`.
- **Out of scope.** Multi-tenancy, per-subject ACLs (unless an ADR requires), SSO federation (unless
  ADR), compliance certification claims.
- **Depends on.** M1 (technically); schedule before any shared deployment. **May be pulled forward by a
  roadmap amendment (§6).**

---

### M20: Research Sandbox

- **Objective.** Reproducible experiments comparing pipeline configurations on evaluation data.
- **Value.** *AI/ML engineer:* test models, prompts, chunking, and retrieval settings safely and
  compare results.
- **Scope.** Experiment definitions, isolated execution on evaluation datasets, comparison reporting.
- **Major areas.** `evaluation`, `ai`, `search`, `extraction`; `web/modules/sandbox`.
- **Database.** `experiment` (configuration snapshot, dataset, status) and links to evaluation runs.
- **Backend.** Experiment configuration limited to supported, versioned parameters (model, prompt
  version, chunking, retrieval settings); execution only against evaluation datasets and
  `purpose = evaluation` subjects; reproducibility via recorded configuration; comparison reports.
- **Frontend.** Experiment builder (constrained forms), run status, side-by-side comparison with
  evidence of failures.
- **AI.** Uses existing capabilities; no new AI behavior.
- **Tests.** Isolation (experiments cannot touch research data), reproducibility, configuration
  validation, comparison correctness.
- **Deliverables.** Sandbox feature; docs; `docs/milestones/M20.md`.
- **Out of scope.** Arbitrary user-supplied code execution, notebooks, model training or fine-tuning,
  running experiments on non-evaluation data, uploading external datasets.
- **Depends on.** M17.

---

## 6. Changing This Roadmap

- Roadmap changes are made **explicitly**, by editing this file with a dated entry below, never by
  building ahead.
- Pulling a capability forward requires: a stated reason, the smallest viable slice, the effect on
  dependent milestones, and human approval.
- Splitting or inserting milestones uses suffixes (`M5a`); IDs are not reused or renumbered.
- A milestone's report records scope actually delivered; undelivered scope returns to the roadmap as
  deferred work.

**Change log**

| Date | Change |
|---|---|
| 2026-10-01 | Initial roadmap (M1–M20). |
| 2026-10-01 | M1 completed. Technology stack decided in ADR-0006 to ADR-0011. |
| 2026-10-01 | ADR-0005 accepted. |
| 2026-10-01 | ADR-0001 to ADR-0004 accepted. Resolved open questions: inferred-fact producers, human-entered facts start unverified, unassigned-document lifecycle (M2 gains assignment history), raw AI input/output retention (M4 gains payload table and purge). |
| 2026-10-01 | Architecture review: split M5 into M5a/M5b; removed M4 frontend; M2 gains single actor context and no storage interface; relaxed M13 (M12 optional) and M16 (M15 optional) dependencies; enumerations grow by migration. |
| 2026-10-03 | ADR-0006 to ADR-0011 accepted after checking them against the M1 implementation; no technical decision changed. |
| 2026-10-03 | M2 completed. Document storage decided in ADR-0012 (written as Proposed; accepted the same day, see below). Identical bytes uploaded as a new document create a new document (ADR-0005 remedy); within one document they are idempotent. No scope added or removed. |
| 2026-10-03 | ADR-0012 (document storage) accepted after checking it against the M2 implementation; no technical decision changed. |
| 2026-10-03 | Thai UI and a TH/EN language switch (Thai by default) added at the project owner's request, pulled forward from section 7 ("multi-language UI"). Smallest slice: translated UI strings and the switch; documents, the API, and date and number formatting are unchanged. No milestone depends on it. |
| 2026-10-03 | Visual refresh of the whole interface at the project owner's request: side-bar shell, new tokens and components, lists and a history timeline instead of wide tables, form panels opened from the page header, and an IBM Plex typeface (ADR-0009 amendment, **Proposed**). No behaviour, API, or data change; no milestone depends on it. |
| 2026-10-03 | `docs/PLAYBOOK.md` added: a user guide to the application as implemented through M2. From now on every milestone updates it when users see something different, and its report says whether it did (the "Playbook gate" in the milestone skill, mirrored in section 1). No application, API, or data change. |
| 2026-10-13 | M3 completed. The claiming technique and attempt representation that ADR-0004 left to M3 are written up in ADR-0013 (written as Proposed; accepted the same day, see below). Text-based PDF parsing was not built (no ADR-approved library) and is listed in section 7. No scope added or removed. |
| 2026-10-13 | ADR-0013 (processing runs and the worker) and the typeface amendment to ADR-0009 (IBM Plex, already shipped in M2) accepted by the project owner at the close of M3, after checking them against the implementation; no technical decision changed. |
| 2026-10-13 | M4 completed. ADR-0014 (the AI provider interface, prompt registry, invocation recording, and evaluation harness) was accepted by the project owner the same day, on condition that it record its conflict with ADR-0013's worker-handler contract and the design constraint that places on M5a (see the next entry). **Work explicitly deferred out of M4**, not built and not removed from the plan: (1) the run link, `ai_invocation.processing_run_id`, to M5a; (2) the document-location link (`fact`, `source_span`, `evidence_link`), to M5a; (3) the verification link (`verification_decision`, to M6; `fact_revision` and fact state, to M5a); (4) the run-level validation summary on `processing_run`, to M5a. Also built smaller than the scope's ceiling: no real provider adapter (optional in the roadmap; selecting one is an ADR at M5a) and embeddings as a declared capability flag only, with no `embed` method (M12). |
| 2026-10-13 | **Clarification of M4's test line** "invocation records contain what AI-ARCHITECTURE §13 requires", approved by the project owner. It is verified for the §13 questions whose answer lives in an entity M4 builds (`ai_invocation`, `prompt_version`, `ai_invocation_payload`): which model and provider; which prompt and version; what was provided as input; what the model returned; when and how long; and, per call, whether it passed validation and which layer rejected it. The other questions are answered through entities that the earliest-milestone table (§3) assigns to later milestones, so each link is verified by the milestone that introduces the entity, not by M4: which extraction method (the run link) and the run-level validation summary, M5a; which document and location, M5a; verified or corrected and by whom, M6 (with `fact_revision`, M5a); current state, M5a. The criterion is not lowered or dropped: `tests/db/test_provenance_conformance.py` holds the map of all ten questions, checked against §13, so a question cannot be added or forgotten without a test failing. M5a inherits the run link and the run-level summary (see its entry) and must resolve the ADR-0013/ADR-0014 transaction conflict before any model-backed stage ships. |
| 2026-10-13 | M5a implemented. Refinements recorded here, none adding scope: (1) `fact` has no `original_wording` column; the original wording is revision 1 of the fact and its evidence quote. (2) The extract endpoint lives in the `extraction` module, not `document`, so the two modules do not depend on each other (ARCHITECTURE §4). (3) `document` now depends on `fact` for one call, the reassignment check (the standing obligation of M2). (4) The model provider is the Anthropic Messages API through a standard-library adapter, built without an API key and never run against the real service (ADR-0016, Proposed). (5) The golden evaluation scores a hand-authored replay, so it tests the validation and scoring code, not a model. The ADR-0013 amendment (two-phase stages), ADR-0015, and ADR-0016 were written as Proposed and accepted on 2026-10-14 (next row). |
| 2026-10-14 | M5a closure review, decisions by the project owner. (1) **The ADR-0013 amendment, ADR-0015, and ADR-0016 are Accepted.** (2) **Fact identity (ADR-0015, option B):** a fact is one mention in one document version; the same wording at several places in a version is one fact with every place as evidence, and another document or a later version has its own fact. This replaced the first-built rule (wording-based, subject-wide), which merged separate visits and rejected a repeat within a document. It changes code and tests, not the schema. (3) **Adapter deadline (ADR-0016):** a 300-second wall-clock deadline per model call, retries included. (4) Migrations 0010 to 0012 were applied to the development database (see `milestones/M5a.md`). |
| 2026-10-14 | M5a completed and committed as `8056b78` (on top of `510efc5`). Status marked complete here and in the README; the report is `milestones/M5a.md`. Push and CI are not recorded here. |
| 2026-10-14 | M5a documentation closure committed as `e06aba9` and pushed; CI on `e06aba9` (which also covers `8056b78`) passed. |
| 2026-10-14 | **M5b plan approved by the project owner, with three amendments.** (D1) **Document date pulled forward into M5b:** an optional document date with precision, recorded by the uploader and stored on `document_version` when the version is inserted, as the only anchor for document-date-relative phrases. Reason: the roadmap asks M5b to resolve such phrases, no document date existed, and the earliest-milestone table did not list one. Smallest slice: two nullable columns with checks, optional upload fields, display, the seed manifest for the fixtures; no editing, no use of the upload time, and no date read by a model. Existing versions have none. (D2) **Refinement of M5b's Database line:** temporal context is a table `fact_temporal`, one row per revision, for observations and medication statements only, instead of "temporal columns on `fact`", because `fact` is immutable and a correction (M6) is a revision. Conditions get no temporal context in M5b (smaller than the roadmap's ceiling; it leaves every shipped condition untouched). The temporal phrase has its own evidence: the evidence role `context` is used for the first time, for that purpose only. (D3) Closure on replay only: no live provider, no key. ADR-0017 and the ADR-0015 amendment were written as **Proposed**. |
| 2026-10-15 | **M5b implemented**, not committed. Refinements recorded here, none adding scope beyond the 2026-10-14 amendments: (1) a medication statement stores `status_text`, the words that state its status, and a status without those words is never stored (the roadmap's "status as stated", made checkable); an unstated status is null. (2) The model quotes a time (`time.quote`) and names the date words inside it (`time.expression`); a time the note does not contain rejects the whole proposal, and a time stated in another input group is `time_unknown_segment`. (3) The temporal basis vocabulary is `stated_date`, `relative_to_document_date`, `unresolved` (which also covers "relative to another event" until M15), and `not_stated`; precision is `year`, `month`, `day` (time of day is dropped). (4) One combined prompt `extract_facts` v1 and component `extract_facts` replace `extract_conditions`; a new extraction of an M5a version is a new run beside the old one. (5) The facts list gained an optional `fact_type` filter. (6) A condition's identity key is unchanged byte for byte, pinned by literal hashes; the new types' keys include the time expression (ADR-0015 amendment, accepted 2026-10-15). (7) Golden set v2 (29 notes) is new, v1 is kept unchanged as the baseline, and the conditions M5a measured are held to M5a's numbers through the new pipeline. (8) The live evaluation was not run (D3, replay-only). Migrations 0013 and 0014 were verified from empty and on a scratch copy of the populated development database, and are **not applied to the development database** (the owner decides, as at M5a). |
| 2026-10-15 | **M5b ADRs finalised, documentation corrected; no scope change.** On the project owner's instruction, ADR-0017 and the ADR-0015 amendment were checked against the code, migrations 0013 and 0014, and the generated API contract, and **accepted**. ADR-0017 was corrected first (prefixes are `on`, `in`, `as of`, `dated`, `since`, not `from`; time of day is dropped only after a full-day date; certainty is only lowered; the phrase is the model's wording checked against its quote after normalisation; the unchanged condition schema is separated from the wider contract change; the split between what the database and what application code enforces; and **the correction of a time is deferred to M6**, with the M5b constraints a new migration will have to revisit). The five pinned condition identity hashes were recomputed with the M5a code and are unchanged. The M5b report was corrected: the gate date, the "word for word" claim about the prompt, the anchor-alignment wording, the log-line count, the flaky-test account, and a disclosure that a replay evaluation wrote append-only `ai_invocation` rows to the development database (still at `0012_fact`; no document, subject, run, or fact changed). |
| 2026-10-15 | M5b completed and committed as `08dfd06` (implementation, on top of `c33e4fc`, the ADR acceptance, which is on top of `e06aba9`). Status marked complete here and in the README; the report is `milestones/M5b.md`. Not pushed: the result of CI is not recorded here (the local equivalent is in the report). Migrations 0013 and 0014 are not applied to the development database. |
| 2026-10-16 | **M5b closed; no scope change.** The M5b commits (`c33e4fc`, `08dfd06`, `e84707d`) and a test-only fix of an intermittently failing web test (`6288c8c`; a test-isolation cause in `VersionViewer.test.tsx`, not an application defect) were pushed on 2026-10-15, and GitHub Actions run 38755861831 passed on `6288c8c` (backend 1595 passed and 2 deselected live-provider tests, web 303 passed). Migrations 0013 and 0014 were applied to the development database on 2026-10-16, after a backup that was listed but not restored; the ledger has 14 migrations, the replay-evaluation rows and every other count are unchanged, and `/api/v1/health` and `/api/v1/documents` returned 200. This supersedes the "not pushed" and "not applied" statements of the two rows above. Two user-interface items stay open as follow-ups, not blockers: the 19 px upload-form overflow at 375 px (M2) and the wording **As the document says:** on the facts page. M6 is not started. |
| 2026-10-16 | **M6 started on an existing uncommitted implementation; adopted by the project owner's decision.** The working tree already held migration 0015, a `verification` module, a review workspace, backend tests, and changes to `fact` and the web app (not committed, no ADR-0018 although the code cited it, no report, no documentation, no web tests for the review module). The owner chose to adopt and finish it rather than audit only or start again. Nothing of it was discarded or rewritten. |
| 2026-10-16 | **M6 completed (not committed).** Refinements recorded here; two are smaller than the roadmap's ceiling and three go beyond its text. (1) **A time is not corrected in M6** (smaller): a correction changes the four assertion attributes and the typed content of the fact's own kind, never the time or the quoted words, and `fact_temporal` is limited by a check to revision 1; a wrong time has one remedy, rejecting the fact. This defers ADR-0017's "corrected times" a second time and leaves its five M5b constraints untouched (ADR-0018, Proposed). (2) **Reviewer decisions export as a JSON file**, `python -m medatlas review export`, not as rows in `eval_case`, which have no expected output (smaller than "export as evaluation cases" if read as tables; nothing reads the file back before M17). (3) **`include_rejected`**, an opt-in query parameter and a checkbox on the facts page, so the default view can hide rejected facts and still show them (beyond the text). (4) **The wording of a time's `phrase` was relabelled** on the facts page, from **As the document says:** to **Date words, as the model gave them:** (and the unresolved form), closing one of the two M5b follow-ups (beyond the text; a user-facing wording change the owner had left open). (5) **`GET /review/facts`, `GET /review/facts/{id}`, `GET /facts/{id}/history`, and `POST /facts/{id}/decisions`** with `expected_decision_number` for concurrency, and the shared fact display moved to `web/src/components/fact/` so two modules can show a fact. The 0015 migration is **not applied to the development database** (the owner decides, as for M5a and M5b). ADR-0018 is **Proposed**. |
| 2026-10-16 | **M6 closure review and remediation; no scope added.** A read-only review found the M6 report's counts wrong in four places, the roadmap's "model/prompt/version" requirement only partly met, the "end-to-end review journey" only partly met, a stale sentence on the extraction panel, an undocumented contract change, and a browser walkthrough that cannot be re-run from the repository. Remediation: (1) **the review item now names the prompt** (name and version of the producing run's prompt, which the database already guaranteed for every fact; no migration; not on a fact, so a fact's JSON is not changed again); (2) **the extraction panel no longer says "Nothing here is confirmed"** above a list that can show a Verified fact (English and Thai; the Thai is unreviewed); (3) **repo-runnable tests**: `test_review_journey.py` (the journey at the API) and `contrast.test.ts` (colour contrast of every pair, light and dark), plus tests that pin the prompt is the run's prompt and that a reviewer can verify their own correction; (4) **ADR-0018 revised** (still Proposed): it now records that `decision_number` breaks ADR-0017's "a condition's JSON is unchanged" and relaxed its pinning test, the second deferral of corrected times, self-verification, and how the feedback export differs from `eval_case`, and lists **six open decisions (D1 to D6)** for the owner; a dated **Proposed** amendment was added to ADR-0017; (5) **ADR-0019 (Proposed)** proposes browser end-to-end tests (Playwright Test, one script, one CI job) and installs nothing, so the old "49 of 49" walkthrough is recorded as **not reproducible from the repository**; (6) the report's counts were corrected from the files. Nothing was committed, staged, or pushed, and migration 0015 was not applied. |
| 2026-10-20 | **M6 decisions resolved by the project owner; no scope change.** (1) **ADR-0018 is Accepted** and **ADR-0017's amendment is Accepted**, with the owner's answers to the six open decisions: **D1 = C** (the number of a fact's latest decision is carried on the review endpoints only, so a fact's JSON stays as ADR-0017 accepted it), **D2 = A** (the prompt's name and version on the review item only), **D3 = (iii)** (no temporal correction in M6; a wrong time is remedied by rejecting the fact; no storage design for corrected times is chosen or promised), **D4 = A** (a reviewer may verify their own correction under the current workflow), **D5 = C** (reviewer feedback stays a file; see the loader entry below), and **D6 = A** (a verified fact is reopened before it is corrected). (2) **ADR-0019 is deferred, not accepted:** the ADR statuses have no `Deferred`, so it stays `Proposed`; Playwright is not adopted, nothing was installed, and browser tests are not an M6 requirement. This **supersedes**, from this date, the statements in the three 2026-10-16 rows above and in the M6 entry that ADR-0018, the ADR-0017 amendment, or ADR-0019 awaits the owner, and the statement that every fact response carries `decision_number`; those rows are kept as the record of that day. |
| 2026-10-20 | **D1 brought into the code; no scope change.** `decision_number` was removed from the three fact response types and is now a required, nullable member of the review item (`ReviewItemResponse`) only; a decision record keeps its own number. `openapi/openapi.json` and the web types were regenerated (`make api-spec`) and differ from before only by that move and its descriptions; the web reads the number from the review item, and the pinning test of a condition's members is restored to exactly the M5a members. No migration, no development-database operation, and nothing committed or pushed. `make check` passed (backend 1,769 passed and 2 deselected; web 419 passed); the report is `milestones/M6.md`, *Update of 2026-10-20*. M6 remains uncommitted, and migration 0015 is still not applied to the development database. |
| 2026-10-20 | **Planned for M17, not built: a loader for the reviewer-feedback file (ADR-0018, D5 = C).** M6 exports the facts a person settled to a JSON file (`python -m medatlas review export`) that nothing reads back. M17 is where a loader would turn such a file into an immutable evaluation-dataset version, and where the design the evaluation tables lack (an expected-output representation, label provenance, that each export becomes a new immutable version, how a long segment becomes a case; ADR-0018 lists them) belongs. This is recorded as a plan: M17's entry in section 5 and the earliest-milestone table in section 3 are **unchanged**, no table, code, endpoint, or schema is added now, and M17's own plan must pick the loader up or say why not. |
| 2026-10-20 | **M6 backup and restore rehearsal of migration 0015 executed; passed; no scope change.** A sealed backup of the development database (custom-format dump 136,374 bytes, SHA-256 `1c9c32c82946f64d39c39d40fdbeef175a27c090cfff57703074a6b68462e4a1`; 11-blob storage archive, SHA-256 `5b4b7d7ad793a9d8e6200b256b2a9f16fd8f3f21384090bfe97a4572ab238c68`; manifest of ten files, SHA-256 `6c33dbbb6f69ff2a321116c6b3a07a326e24d73d82d302566656d198a9505225`; kept in the git-ignored `.local/backups/m6-0015-20261020-170739`) was restored into a scratch database on the project-local cluster, which was proved equal to the development database (ledger, every table's rows, schema); 0015 was then applied to that scratch database only and every post-migration assertion passed (ledger 14 + 1, one new table, original data unchanged, new objects on their own tables, `fact_verification_state_check` allowing exactly `corrected, rejected, unverified, verified`); the scratch database was dropped after its recorded identity matched, and the development database was unchanged throughout (still `0014`). Limits, stated plainly: the development database has no fact rows, so the rehearsal could not exercise 0015 on facts (the automated upgrade test does); the rehearsal script is not in the repository. Details: `milestones/M6.md`, *Closure of 2026-10-20*. |
| 2026-10-20 | **Owner decisions at M6 closure; no scope change.** The M6 extras stay (`include_rejected`, the relabelled time wording, the shared fact display in `components/fact/`, the rewritten extraction-panel sentence). Further review of the Thai strings is not a condition for closing M6. Browser automation (ADR-0019) stays deferred. The development database is **not** migrated by the closure: `make migrate` remains the owner's step. Commits, the push, and the CI result are recorded in a later entry. |
| 2026-10-20 | **M6 committed in three commits, on top of `7577e15`; not yet pushed when this row was written.** `5dec012` (ADR-0018 and the ADR-0017 amendment accepted, ADR-0019 deferred, the ADR index), `5a32642` (implementation, tests, and generated contracts: migration 0015, the `verification` module, the review workspace, the `components/fact/` move; 110 paths, eight of them recorded by Git as renames), and the documentation commit that contains this row (the M6 report, the roadmap, README, ARCHITECTURE, DATA-MODEL, AI-ARCHITECTURE, EXTRACTION, EVALUATION, PLAYBOOK). `make check` was not repeated at closure: no implementation file changed after its last passing run (backend 1,769 passed with 2 live-provider tests deselected, web 419 passed, build and drift checks passed); the CI workflow runs the same checks on the pushed commits. |
| 2026-10-20 | **M6 pushed, remote CI passed; M6 closed; no scope change.** `git fetch` showed `origin/main` at `6288c8c` with no commits of its own, so `git push origin main` (no force) fast-forwarded it to `84a6b19`, carrying `7577e15` (the M5b record that was waiting locally), `5dec012`, `5a32642`, and `84a6b19`. GitHub Actions run 39424819111 on `84a6b19` passed (completed 2026-10-20 12:50 UTC): backend job 13 of 13 steps, with ruff, format check, mypy, and pytest 1,769 passed with 2 deselected; web job 14 of 14 steps, with biome, tsc, vitest 419 passed in 31 files, build, and the OpenAPI drift check (the CI log's own numbers). This supersedes "not yet pushed" in the entry above. What M6 leaves: migration 0015 is **not applied to the development database** (`0014`; `make migrate` is the owner's step, after a fresh backup if that database has changed since the 2026-10-20 backup); ADR-0019 (browser tests) is deferred and `Proposed`; the Thai strings added in M5b and M6 are unreviewed (an open follow-up, not a blocker); the rehearsal script is outside the repository. M7 has not been started. |
| 2026-10-20 | **M7 started; the owner chose the terminology to load; no scope change.** The M7 entry says the terminology subset is selected, and its licence settled, by ADR, and no decision was recorded. The owner was asked and chose **a local sample plus UCUM units** over a real public subset in the repository or owner-supplied files outside it: the repository ships a loader, a local system of codes invented for MedAtlas (plainly labelled "not a standard"), and a subset of UCUM unit codes with our own display names; **no licensed vocabulary (SNOMED CT, LOINC, RxNorm, ICD) is in the repository, and none may be added from memory.** The rest of the design was written as ADR-0020 (Proposed). The UCUM licence could not be checked when this was written and is an open decision for the owner (ADR-0020, D5). |
| 2026-10-21 | **M7 implemented (not committed); refinements recorded here, two smaller than the roadmap's ceiling and four beyond its text.** (1) **A mapping is not corrected** (smaller): a reviewer verifies, rejects, or reopens it; a wrong concept is rejected and the wording stays unmapped (D1). (2) **A model is asked only about conditions, measurement names, and medicines; a unit is matched by rules only** (smaller, D3). (3) **`concept_term`** is a fourth table (the roadmap lists three): a concept's display text, code, and synonyms with the form each is compared by, so the database can keep "a term names one concept per system and kind". (4) **Unit conversion is computed on reading** from a fixed, exact table of 36 UCUM units, within one dimension, and never stored (DATA-MODEL 3.6 rule 6); mass is never converted to amount concentration. (5) **The `normalize` run's component version carries a digest of the terminology in use**, so asking again after a system is loaded is a new run that maps what is still unmapped, rather than returning the old one. (6) **The default replay provider serves two recordings files** (`ReplayProvider.from_files`), so the six seeded documents' wordings can be matched in the demonstration; a configured file replaces both. Also built: `make terminology`, `make eval-mapping` (48 invented wordings; pipeline numbers on recorded replies, not a model). `verification_decision` gained its second target (migration 0016; fact decisions unchanged, a populated 0015 database upgrades without changing a row); no fact response or schema changed. **Migrations 0015 and 0016 are not applied to the development database** (the owner's step). ADR-0020 is **Proposed** with open decisions D1 to D5. `make check` passed on the final code (backend 2,054 passed and 2 deselected; web 466 passed in 34 files); the report is `milestones/M7.md`. |
| 2026-10-21 | **M7: the owner's answers to D1 to D5 applied; no scope change; ADR-0020 stays Proposed.** The owner kept D1 (a mapping is not corrected; the limitation that a rejected mapping blocks its wording at that revision, with a new fact revision as the only way to a new mapping, is to be stated plainly), D2 (a mapping stays with its revision; the screens must tell an earlier revision from the current), D3 (no model touches a unit), and D4 (conversion at read time, source and target shown, never stored), and accepted D5 **conditionally** *[clarified 2026-10-21, later: "accepted" here meant answered; D5 is not accepted: see the row "ADR-0020 accepted for D1 to D4 only" below]* (copyright notice and licence link; version label corrected to the table read, UCUM 2.2; provenance stated; the licence interpretation unresolved; no public redistribution approved; no legal approval claimed). Changes beyond documentation: `ucum-2.1-s1.json` became `ucum-2.2-s1.json` (version `2.2-s1`) with a `license_note` carrying the notice; a mapping carries `current_revision_number` and the screens mark an **earlier revision**; a conversion carries `source_value` and `source_unit` and is **absent for a rejected unit mapping** (a defect: a rejected unit still produced a number); every unit factor is checked by a second derivation from SI prefixes; the dead `unit` entry in the model prompt's table was removed and the model's scope pinned by tests; the reject form states the limitation. **A defect in the first pass's design was found by running the app:** the component version of a `normalize` run carried the terminology digest only, so "Match again" after a fact was corrected returned the old run and the new words were never mapped; it now also carries a digest of the wordings it would read (an amendment of ADR-0020 *What asking again means*, no schema change). Migration 0016 was not edited. The screens were walked in a real browser (Chromium via Playwright, against the running API, worker, and web server, on a scratch database that was dropped after its identity was checked). `make check` passed (backend 2,103 passed and 2 deselected; web 469 passed in 34 files). The development database was not migrated. Open for the owner: accepting ADR-0020, the UCUM licence question, a person's review of the 52 codes, Thai review, and `make migrate` after a fresh backup. |
| 2026-10-21 | **M7 committed in four commits, pushed, remote CI passed; M7 closed; no scope change.** `git fetch` showed `origin/main` at `778fd65` with no commits of its own, so `git push origin main` (no force) fast-forwarded it to `d54a1a7`, carrying `f16c218` (ADR-0020 with the owner's answers, still Proposed, and the terminology documents), `e831c3f` (backend and migration 0016), `344f318` (the screens), and `d54a1a7` (the M7 report, the Playbook, this roadmap). GitHub Actions run 39544305127 on `d54a1a7` passed (completed 2026-10-21 04:35 UTC): backend job 13 of 13 steps, with ruff, the format check, mypy, and pytest 2,103 passed with 2 deselected; web job 14 of 14 steps, with biome, tsc, vitest 469 passed in 34 files, the build, and the OpenAPI drift check (the CI log's own numbers). What M7 leaves: **ADR-0020 is Proposed**, not accepted, and the UCUM licence interpretation is unresolved (no public redistribution approved); migrations **0015 and 0016 are not applied to the development database** (still at `0014`; `make migrate` is the owner's step, after a fresh backup, then `make terminology`); ADR-0019 is deferred and Proposed; the Thai strings added in M5b, M6, and M7 are unreviewed; the rehearsal, recordings, mutation, and browser scripts are outside the repository. M8 has not been started. |
| 2026-10-21 | **ADR-0020 accepted for D1 to D4 only, with the mechanisms and consequences they need; D5 and the rest stay Proposed; M7 stays closed; no scope change.** After M7 closed, the project owner decided that [ADR-0020](adr/0020-terminology-and-normalization.md) is accepted for **D1 to D4** (a mapping is verified, rejected, or reopened and not corrected, with its limitation stated; a mapping stays with its revision; no model touches a unit; a converted number is computed on reading and never stored) **and only what they need**, by the owner's criterion that a mechanism is accepted only if, without it, D1 to D4 would not work or would not be true as written: what D1 and D2 need of the schema (the second target of `verification_decision`, a mapping unique per `(fact, revision, field)` and bound to its revision, changed only in its state and only by a recorded decision), a run identity that carries the wordings digest so that asking again after a fact changes is new work, that a unit is matched by rules and never reaches a model, and the one check of a reply that discards a pair not in the list shown. **Built and kept, but not accepted:** the privacy protections of the model call (still required by ADR-0016, the security baseline, and AGENTS.md), the terminology digest and the refusal messages (that a run whose identity no longer holds is refused is the rule of ADR-0013, accepted, not a decision of this ADR), the other checks of a reply, and the other schema constraints. **Not accepted, still Proposed:** D5 (the UCUM licence posture and the 52 codes; D5 was answered conditionally on 2026-10-21, which is not an acceptance, and the rows above that say "accepted conditionally" mean that) and the rest of the ADR (the choice of terminology content and the loader, the order of the review queue, the golden evaluation); the ADR's *Scope of the acceptance* lists them, with the borderline readings it had to make. **Still pending, none of it done:** the UCUM licensing and redistribution question, a person's review of all 52 concepts, native Thai review, validation of a real model's behaviour, the Licensor's response, and a qualified legal review. Public redistribution of UCUM content is not approved and no legal clearance is claimed. This entry supersedes the words "ADR-0020 is Proposed" in the M7 entry (section 5) and in the note on the next milestone (section 8), and in the rows above, which were true when written and are left as written. M7's status (complete and closed) is unchanged; the development database was not migrated (still at `0014`) and no terminology was loaded. M8 has not been started. |
| 2026-10-22 | **Post-M7 housekeeping: backup and restore-check tooling added and validated on scratch databases; no scope change; M7 stays closed; M8 not started.** At the owner's request, `scripts/db.sh backup` and `restore-check` (`scripts/db-backup.sh`) were added, with `backend/tests/db/test_db_backup_script.py` (72 tests) and the runbook [`runbooks/dev-db-m7-migration.md`](runbooks/dev-db-m7-migration.md) for bringing the development database to M7. In a run authorized for scratch databases only, on macOS with PostgreSQL 18.4 client tools and server, all 72 tests passed against the project-local cluster, a manual smoke test of both commands passed, and the tool-related blocks of the runbook (sections 0, 2, 3, and the read-only block of 4) were rehearsed on a scratch stand-in with the Expected text matching; `medatlas` was not connected to and its catalog identity was unchanged. **Not validated:** the full runbook, the development-database migration and the terminology load (no `make migrate`, `make terminology`, or `post_checks` was run, and the runbook's status stays *not executed, and not authorized*), Linux, and CI (the 18 tests that need PostgreSQL 18 client tools are expected to be skipped there; installing them in CI is a deferred decision). The development database is still at `0014`. This is not an entry condition of M8, whose dependencies (M6, with M7 recommended) are complete; M8's own migrations will follow `0016`, so the runbook's counts (16 migrations, "applied 2") describe the state before M8 and need revising if the development database is migrated after it. |
| 2026-10-22 | **M8 implemented (not committed); refinements recorded here, four smaller than the roadmap's ceiling and two beyond its text; ADR-0021 is Proposed.** (1) **A condition has no time** (smaller; D1 of ADR-0021): conditions are off the timeline's line with the reason `not_read`; condition onset is still deferred. (2) **A time is not corrected** (smaller; D2): ADR-0018's D3 stands and no storage design was chosen, so a wrong time has one remedy, rejecting the fact. (3) **Procedure and event content is the document's words only** (smaller; D3): no body site, no event kind, no location; whether a procedure was done or is planned is the revision's `modality`. (4) **No origin filter** (smaller; D5): `ai_extracted` is the only origin. (5) **A list cut at 500 with `total` and `truncated`, no cursor** (D5): order is by time, so an offset cursor would skip or repeat. (6) **`extract_facts` v2 and component version "2"** (beyond the text of "extraction v2 prompts"; D6): one prompt, five kinds; every recording was re-keyed, golden set v3 holds v2's 29 notes unchanged plus 13 new ones, and the M5a and M5b numbers are held to the digit by tests. Also built: migration `0017_procedure_event` (the two typed tables; the type checks of `fact` and `fact_temporal` widened; the commit-time checks of migrations 0014 and 0015 replaced, not edited), `GET /api/v1/subjects/{id}/timeline`, the `timeline` module (a read, no table), the timeline page with an overview that is a pointer aid and a list that is the full reading, and the review and facts screens for the two kinds. Migrations 0015, 0016, and 0017 are **not applied to the development database** (still `0014`; the owner's step). `make check` passed on the final code (see the report); the report is `milestones/M8.md`. Not committed or pushed; M9 has not been started. |
| 2026-10-22 | **ADR-0021 accepted by the project owner; two follow-ups applied; no scope change.** The owner accepted D1 to D6, with revised wording: D2 (the correction form says the time stays as it was read, not that the interface says what a corrected fact's time is), D3 (extracted content is the document's words; a reviewer's correction is the reviewer's own words), D5 (the cap of 500 stays, and pagination is to be reviewed when M10 brings data in volume), and D6 (when the model gives the same proposal the fact is corroborated; when an attribute differs a new fact may appear beside the existing one, not an edit of it; the tests use recorded answers and do not establish real-model behavior). **F1:** a period with no stated end is treated as continuing after its start for the date filter, because the document does not say it ended; the filter's hint (Thai and English), the API's description, ADR-0021, and the Playbook say so, and the marks and entries still say "no end stated". **F2:** the overview's axis no longer carries a label naming its ends to the day, which no document dated. Four tests were added for D6 (`test_reextraction_across_prompt_versions.py`) and three web tests and one contract assertion for F1 and F2. This supersedes "ADR-0021 is Proposed" in the row above and in the M8 report as first written. The development database is still at `0014`. |
| 2026-10-22 | **M8 committed in four commits, pushed, remote CI passed; M8 closed; no scope change.** `git fetch` showed `origin/main` at `c9d8b6e` with no commits of its own, so `git push origin main` (no force) fast-forwarded it to `fa1b309`, carrying `8b305c1` (ADR-0021 accepted), `2d8b8aa` (the implementation: migration 0017, the backend, the web, the fixtures, the tests, and the regenerated contract), and `fa1b309` (the report and the documentation); a fourth, documentation-only commit records this. GitHub Actions run 39718708036 on `fa1b309` passed (created 2026-10-22 03:46:42 UTC, last updated 03:51:38 UTC): backend job 13 of 13 steps, with ruff, the format check, mypy, and pytest 2281 passed, 18 skipped (the backup-tool tests that need PostgreSQL 18 client tools; a skipped test has not passed), and 2 deselected; web job 14 of 14 steps, with biome, tsc, vitest 559 passed in 39 files, the build, and the OpenAPI drift check (the CI log's own numbers). This supersedes "not committed" in the M8 row above. What M8 leaves: migrations **0015, 0016, and 0017 are not applied to the development database** (`0014`; `make migrate` is the owner's step, after a fresh backup, then `make terminology`; the M7 runbook needs revising for 0017 first); ADR-0019 is deferred and `Proposed`; the Thai strings added in M5b to M8 are unreviewed by a native reader; the live evaluation has never been run. M9 has not been started. |
| 2026-10-22 | **M9 implemented (not committed); ADR-0022 is Proposed; no migration; two refinements beyond the roadmap's text, one reported gap list.** The owner approved D1 to D5 of the plan: (D1) a read-only `provenance` module that calls the services of `fact`, `document`, `processing`, `ai`, and `verification` (a boundary test limits its imports and says no module depends on it, and the test that said no module may import `verification` now names `provenance` as the one reader); (D2) **21 integrity checks** in four families (quote, references, completeness, state), each reporting the rows it examined, the whole count of its violations, and a capped listing of ids, a check that cannot run being `not_run` and never a pass; (D3) concept mappings and the stored bytes of a document stay out, and the report lists what it does not cover; (D4) `python -m medatlas integrity check` and `make integrity` (exit 0, 1, 2), `GET /facts/{id}/provenance` and `GET /integrity`, both read-only, synchronous, and `no-store`, the second refused with `503 schema_out_of_date`; (D5) **no migration and no constraint change**. Also built: the pages `/facts/:id/provenance` and `/data-health`, a link from every fact display, a Data health item in the menu, and the shared history list. **Beyond the text of the entry:** (1) the API shows a *record* of the model calls that were given the passage a fact cites (outcome, reason codes, tokens, latency, payload state), never a payload, an input, a hash, or a prompt's text, which required **narrowing the M4 contract guard `tests/api/test_ai_privacy.py` with the owner's approval** (two allowed names, one schema); (2) `ai` gained two read-only functions. **Gaps the checks found, reported and not fixed (D5):** `payload_state` can disagree with its payload row in both directions and a span nothing cites can be inserted, both proven against a real database with the application's own role; and, from reading migrations, four rules only code holds (DATA-MODEL section 6). The development database is **still at `0014`** (migrations 0015 to 0017 unapplied), so `make integrity` against it exits 2 until the owner migrates it. M10 has not been started. |
| 2026-10-23 | **M9 documentation corrected after the read-only final review; D5 hardening deferred; no code, test, schema, or scope change; ADR-0022 stays Proposed.** The review found statements that were wrong or overstated. This row corrects the 2026-10-22 row above, which is kept as written. (1) The change is **76 files** (37 tracked, 2 of them deletions, and 39 untracked), not 72. (2) The two gaps called "proven against a real database with the application's own role" rest on inspection of the migrations and, for two of the six inconsistent payload-state pairs, on a committed M4 test written for another purpose, because the probe was temporary and was not retained; ADR-0014 had already recorded the `payload_state` limitation. (3) The statement that a recorded call's agreement with the evidence "cannot be a constraint" is withdrawn: a check at evidence insertion is technically feasible, and it is not proposed because `input_ids` is opaque to the `ai` module and a trigger would couple `fact` to `ai`, so `evidence_call` stays detection. (4) A future check that a fact's producing run succeeded cannot run at fact insert (the facts are written before the run is marked `succeeded`, in one transaction) and would have to be validated at commit, as a proposal for design review. (5) Two limitations are stated: the provenance explorer is not one snapshot, and the 30-second statement timeout applies to each SQL query, not to a check or a request. **D5 hardening is deferred**, on the owner's instruction: no migration or constraint is written or approved, and the gaps are accepted as residual risks for the M9 scope while the existing write paths remain the only supported ones, to be revisited before a second fact-writing path is introduced. That is not a claim that the database enforces them, and it is not an acceptance of ADR-0022. M9 is not closed, nothing is committed, and M10 has not been started. |
| 2026-10-23 | **ADR-0022 accepted by the project owner; M9 committed locally in three commits; not pushed, CI not run, M9 not closed; no scope change.** After the read-only final review and the documentation corrections above, the owner accepted ADR-0022 as a whole, deferred D5 hardening (no migration 0018 is part of M9), accepted gaps A to D as documented residual risks on the conditions in the ADR's *Amendments* (the existing write paths stay the only supported ones; revisit before a second fact-writing path), kept ADR-0019 deferred, and did not authorise any migration of the development database (still at `0014`). The text of the ADR was read against the repository before its status changed, and two sentences of the earlier correction were made exact: the payload state against its payload row is six of nine pairs, not four, and a committed M4 test reaches two of them and was written for another purpose. The work is in three local commits on top of `e96c0f1`: the implementation (`feat`), the documentation (`docs`), and this acceptance (`docs`); no force, no history rewrite. Run without any database when the commits were prepared: ruff, ruff format, mypy, the OpenAPI drift checks, 766 backend tests that need no database, biome, tsc, and 606 web tests; **not re-run:** the backend tests that need a database (they passed on 2026-10-22: 2373 passed, 2 deselected), `pnpm build`, `make check` as a whole, and CI. The push, the CI result, and closing M9 are the owner's steps and are not recorded here. M10 has not been started. |
| 2026-10-23 | **M9 pushed, remote CI passed; M9 closed; no scope change.** `git fetch` showed `origin/main` at `e96c0f1` with no commits of its own, so `git push origin main` (no force) fast-forwarded it to `c9f1067`, carrying `cc4b8a0` (the implementation), `503d045` (the report and the documentation), and `c9f1067` (the acceptance of ADR-0022); a fourth, documentation-only commit records this. GitHub Actions run 39830050652 on `c9f1067` (created 2026-10-22 18:17:35 UTC, last updated 18:26:24 UTC) passed: backend job 13 of 13 steps, with ruff, the format check, mypy, and pytest 2355 passed, 18 skipped (all in `tests/db/test_db_backup_script.py`, the tests that need PostgreSQL 18 client tools; a skipped test has not passed; none is an M9 test), and 2 deselected; web job 14 of 14 steps, with Biome, `tsc`, Vitest 606 passed in 42 files, the build, and the generated-types check (the CI log's own numbers). CI did not run separately on the first two commits. The project owner approved closing M9 on 2026-10-23. **What M9 leaves, unchanged by closing:** ADR-0022 is Accepted and D5 hardening is deferred, so gaps A to D (DATA-MODEL section 6) remain residual risks that the checks only detect afterwards, on condition that the existing write paths stay the only supported ones; migrations 0015, 0016, and 0017 are not applied to the development database (still `0014`), so the integrity checker refuses it until the owner migrates it; ADR-0019 is deferred and `Proposed`; nothing has been validated with a real model; the checker's running time at large volume is unmeasured; the 179 new Thai strings are unreviewed by a native reader. M10 has not been started. |
| 2026-10-23 | **M10 implemented (not committed); ADR-0023 is Proposed (accepted later the same day, next row); migration 0018; three owner answers applied, two of them smaller than the roadmap's text, and four refinements beyond it.** The owner answered the plan's three open questions: **(D1) the answer key is a versioned dataset file, not a table** (smaller than "ground truth stored in evaluation tables", which would have designed the expected-output tables ADR-0018 gave to M17: the key is a golden file in the shape M5 to M8 use, read by the existing evaluation, and `synthetic_batch` records only its hash); **(D2) `purpose = evaluation`**, kept out of four lists by default (`GET /subjects`, `/documents`, `/review/facts`, `/review/mappings` take `purpose`, default `research`), and nothing else filtered; **(D3) volume is measured and reported only**, with no change to M8 or M9. **Built:** a pure, deterministic generator (own integer random source, one stream per subject and document; template- and rule-based; invented lists; a history per subject; four kinds of document; eight noise operators at four levels; every date drawn back from a fixed day so that a set never depends on the clock; generator `template` version 1); `synthetic_batch` extended (generator, version, seed, parameters as columns, purpose, key hash) and `subject.purpose` accepting `evaluation` (migration `0018_synthetic_generator`, no table); `python -m medatlas synthetic generate|dataset`, `make synthetic`, `make eval-synthetic`; `POST/GET /synthetic/batches` (synchronous, at most 25 subjects of 8 documents, idempotent, resumable per subject); the page **Synthetic data**, the batch filter and the **Evaluation subject** mark on **Subjects**; two committed generated datasets (24 documents each, clean and noisy). **Beyond the text of the entry:** (1) a document cannot be uploaded for, assigned to, or moved from an evaluation subject except by its generator (`409 evaluation_subject`), so the key stays true of what is stored; (2) `KeyOracle` and `eval extraction --oracle`: **a perfect reader of the key, which is not a model**, needed to run generated documents through the real stages and to show that the key and the pipeline agree (every score is 1.000 and means no more than that); (3) `GET /synthetic/batches` and `/{id}` (the roadmap names only a trigger); (4) a subject may have up to 50 documents (command line), so that a timeline can exceed its cap of 500. **Findings (reported, not fixed):** at 194,004 facts the integrity checker took 1.1 s from the command line and 0.83 s through the API with all 21 checks passed, so the full scan is not a problem at that volume; the timeline's cap of 500 is reached by a generated subject of 50 documents (571 and 607 facts: the answer says `truncated`); and **the review queue is linear in the number of facts** (0.46 s to 0.69 s for a page of 100 at 194,004 facts, 45 to 70 ms at 20,910), whatever the purpose asked for, so hiding evaluation subjects does not make a research reviewer's queue cheaper (M6's query, not changed). The development database is **still at `0014`** (migrations 0015 to 0018 unapplied). `make check` equivalents passed (see the report); the live evaluation has still never been run, and nothing here measures a model. Not committed or pushed; M11 has not been started. |
| 2026-10-23 | **ADR-0023 accepted by the project owner; a document of an evaluation subject never gets a new version; the volume findings are deferred; the development database is not migrated; M10 not committed; no scope change.** The owner decided four things after M10 was built. **(1)** ADR-0023 is accepted **as a whole** (D1 to D8) after it was checked against the implementation, the migration, the tests, the contract, the page, and the documents; the check corrected two statements of the ADR (the command that reads a key with `--oracle`, and "about 570 to 610 facts" for a 50-document subject, which was two subjects measured at 571 and 607) and found one gap. **(2)** The **review queue's linear cost and the timeline's cap of 500 are deferred** (D3 stands: measured and reported, nothing changed); the numbers and the conditions they were measured under (one laptop, one run each, the application and the database on one machine, facts written by a perfect reader of the key) are recorded in the M10 report and are not a performance guarantee; M6's query, M8's cap, and M9's checker are unchanged. **(3)** **A document of an evaluation subject never gets a new version**, not even bytes it already has: the gap was that `POST /documents/{id}/versions` was not refused (uploading for, assigning to, and moving from an evaluation subject already were); `ingestion_service.add_version` now answers `409 evaluation_document_immutable`, the generator's first versions are unaffected (they are written through another function), the document page offers no "New version" or assignment control for such a document, and tests cover the refusal, the unchanged behaviour of every other document, and the first load. The rule is held by service code, not by the database, and no integrity check looks for a breach: a residual risk of the kind ADR-0022 accepted. **(4)** The **development database is not migrated** (still `0014`; migrations 0015 to 0018 wait for a passing CI run and a separate approval). This supersedes "ADR-0023 is Proposed" and "a new version can still be added" in the rows and sections above and in the M10 report as first written. Nothing is committed or pushed, CI has not run, and M11 has not been started. |
| 2026-10-23 | **M10 pushed, remote CI passed; the owner's condition for closing M10 is met; no scope change.** `git ls-remote origin refs/heads/main` answered `2c55e1c2c8dc5c20f71888c3e50208f6d3613bd5` (read before the checks and again immediately before the push), so `git push origin main:main` (no force) fast-forwarded it to `af3fb4c70f430252fafd94a0d4a4ccffd37852dc` (`2c55e1c..af3fb4c`), carrying `ccc47e18059aafdc02724a2830e05b30aabf1fcd` (the implementation, 83 files) and `af3fb4c` (the report, ADR-0023 as Accepted, and the documentation, 11 files); a third, documentation-only commit records this. `make check` was re-run as one command on the exact commit before the push, because a comment in `hooks.ts` had been moved after the earlier full run (exit 0; backend 2669 passed, 2 deselected, 0 skipped; web 632 passed in 44 files). GitHub Actions run 39922581581 on `af3fb4c` (created 2026-10-23 08:08:41 UTC, last updated 08:14:22 UTC) passed: backend job 13 of 13 steps, with ruff, the format check, mypy, and pytest 2651 passed, 18 skipped (all in `tests/db/test_db_backup_script.py`, the tests that need PostgreSQL 18 client tools; a skipped test has not passed; none is an M10 test), and 2 deselected; web job 14 of 14 steps, with Biome, `tsc`, Vitest 632 passed in 44 files, the build, and the generated-types check (the CI log's own numbers). CI ran once, on the last of the two commits. The pinned hashes of the generator and the two committed datasets held on the CI runner as well as on the author's machine (two environments, not a proof for every platform). **What this does not change:** ADR-0023 stays Accepted; the development database is still at `0014` (migrations 0015 to 0018 are not applied; `make migrate` waits for a separate approval of the owner); a document of an evaluation subject is kept from new versions by service code alone, not by the database, and no integrity check looks for a breach; the review queue's linear cost and the timeline's cap of 500 are deferred and unchanged; nothing measures a model (the perfect reader's 1.000 means only that the key and the pipeline agree, and the live evaluation has never been run); ADR-0019 is deferred and `Proposed`; the 54 new Thai strings are unreviewed by a native reader. This supersedes "not committed" and "CI has not run" in the two M10 rows above and in the M10 report as first written. M11 has not been started. |
| 2026-10-23 | **M10: the record commit pushed, its CI passed; no scope change.** The third M10 commit, `1c5c0948ba3604c580a2d67093a9675f81db0985` (`docs: record M10 push and CI`; `docs/ROADMAP.md` and `docs/milestones/M10.md` only), was pushed without force (`af3fb4c..1c5c094`), and GitHub Actions run 39930239153 on it (created 09:12:57 UTC, last updated 09:18:33 UTC) passed: backend job 13 of 13 steps, with pytest 2651 passed, 18 skipped (all in `tests/db/test_db_backup_script.py`, the tests that need PostgreSQL 18 client tools; a skipped test has not passed), and 2 deselected; web job 14 of 14 steps, with Vitest 632 passed in 44 files (the CI log's own numbers). The local `make check` was run on `af3fb4c`, not on `1c5c094`, which differs from it in those two documents only. **Unchanged by this:** ADR-0023 is Accepted; the development database was not accessed and is recorded at `0014` (migrations 0015 to 0018 are not applied by anything done here; `make migrate` waits for a separate approval of the owner); the evaluation-document rules are held by service code alone; the review queue's cost and the timeline's cap of 500 stay deferred; real model quality has not been evaluated (the perfect reader's 1.000 shows only that the key and the pipeline agree); the 54 new Thai strings are unreviewed. This row is technical evidence for the owner's condition for closing M10 and is not an approval to close it, which is the owner's decision. M11 has not been started. |
| 2026-10-23 | **M10 closed by the project owner; the documented residual risks accepted, not resolved; no scope change.** The owner approved formal closure of M10 on 2026-10-23 and accepted its documented limitations and residual risks; the M10 report records it (*Closure*). The CI evidence: runs 39922581581 on `af3fb4c`, 39930239153 on `1c5c0948ba3604c580a2d67093a9675f81db0985`, and 39951542257 on `49dc48be6bea02f3ce1bb392c889b63e5a18c915` (created 12:12:07 UTC, last updated 12:18:16 UTC) are all `completed` with conclusion `success`; in the last, the backend job ran 13 of 13 steps with pytest 2651 passed, 18 skipped (all in `tests/db/test_db_backup_script.py`, which need PostgreSQL 18 client tools; a skipped test has not passed) and 2 deselected, and the web job ran 14 of 14 steps with Vitest 632 passed in 44 files (the CI log's own numbers); the local `make check` was run on `af3fb4c` only. **Closing resolves none of these, and all stay:** the evaluation-document rules are held by service code alone (no database constraint, no integrity check); real model quality has not been evaluated (the perfect reader's 1.000 shows only that the key and the pipeline agree); the review queue's cost and the timeline's cap of 500 stay deferred, and the measurements are not a guarantee; the development database was not accessed here and is recorded at `0014`, migrations 0015 to 0018 are not applied, 0018 has been tested only on throwaway databases, and migrating needs a separate approval that this closure does not give; the 54 new Thai strings are unreviewed; ADR-0019 is deferred and `Proposed`. This supersedes "not an approval to close it" in the row above and in the M10 report's update. The CI of the commit that holds this row is not recorded. M11 has not been started. |
| 2026-10-24 | **M11 implemented (not committed, not pushed, not closed); ADR-0024 is Proposed; migration 0019; the owner's five answers applied, one refinement of the entry's text, and three additions beyond it.** The owner answered the plan's five open questions on 2026-10-24: **(1) the retrieval evaluation's labelled queries are derived from the M10 answer keys** (this is the refinement: the entry reads "recall@k, MRR on M10 labeled queries", and **M10 delivered answer keys, not labelled queries**; M10's entry listed none, and nothing claims it did), so the queries are the keys' own words and the numbers are an exact-keyword baseline over invented text, not evidence about real records; **(2) PostgreSQL's built-in full-text search**, with no embeddings, vector index, hybrid or semantic ranking, reranker, answer generation, or AI query rewriting; **(3) a search is of one explicitly selected subject** (so "subject" in the entry's filter list is the scope, not a filter), evaluation subjects are searchable when selected, there is no public `purpose` parameter and no cross-subject leakage; **(4) the searched words of a fact are those of its current revision only** (condition text; an observation's name, value, unit, reference range, and flag; a medication statement's substance, dose, route, frequency, and status text; a procedure's and an event's text), a rejected fact only when the state filter names it, and every hit carries state, certainty, and polarity; **(5) `GET /api/v1/subjects/{subject_id}/search`**, no cross-subject endpoint, no menu item, a Search entry on the subject page, the retrieval evaluation an internal service. **Built:** `text_chunk` and the `chunk` stage (migration `0019_text_chunk`: one table, five full-text indexes, the stage `chunk`, two uniqueness constraints); the `search` module (chunker, stage, passage and fact search, highlights as ranges, filters, two lists never merged); `python -m medatlas eval retrieval` and `make eval-retrieval`; the page **Search**, the **Search** panel on a version, and the `?segment=` link. **Beyond the text of the entry (three):** (a) `POST /documents/{d}/versions/{v}/chunk` and a panel on the version page, because the entry names a stage and no way to ask for it (a person asks, as for extraction); (b) a reassignment guard, `409 document_has_chunks`, which DATA-MODEL 3.2 required of the milestone that introduces chunks; (c) `text_chunk` constraints the entry does not list (the text is the segment's text at its offsets, immutable, composite foreign keys to the run, the version, and the parse). **Smaller than the entry's text:** a list is cut at a limit with `total` and `truncated`, and there is no cursor. **Verified (2026-10-24):** `make check` as one command, exit 0 (backend 2,843 passed, 2 deselected, the two `live` tests; web 701 passed in 50 files, the final run after the CI fixes of the row below; the first run counted 2,836 and 692; the contract and the generated types in sync); the migration from empty (19 applied, a second run none) and, by a new test, on a database at 0018 holding data; a scratch run of the API, the worker, and a real browser (43 checks, English and Thai at 375 px, dark mode), whose screenshots found two defects that were fixed; **baseline** (both committed datasets): 41 and 55 queries, recall@1 1.000, recall@5 0.995 and 0.996, recall@10 1.000, MRR 1.000; at 11,075 chunks and 17,330 facts a search of one subject had medians of 1.5 to 4.1 ms and 95th percentiles of at most 4.4 ms (one laptop; not a guarantee). **Found and documented, not fixed:** the `simple` configuration folds only ASCII letters in a database created without a locale, does not cut Thai into words, and reads punctuation as it does (ADR-0024, *Open decisions* 3); a passage's link opens the latest parse. **Open:** ADR-0024 is `Proposed` and no part of it is accepted; nothing is committed, pushed, or on CI; the development database is **still at `0014`** (migrations 0015 to 0019 are unapplied; the owner's 2026-10-23 decision stands, and nothing in M11 gives the approval); the 99 new Thai strings are unreviewed. M12 has not been started. |
| 2026-10-24 | **ADR-0024 accepted by the project owner; no scope change; no database operation authorised.** The owner accepted ADR-0024 (keyword search, text chunks, and the retrieval baseline) as a whole (D1 to D7), on the basis of the M11 report, with its documented limitations: the `simple` configuration (no stemming, no stop words, no synonyms), ASCII-only case folding under the database's current locale, no Thai word segmentation, punctuation-dependent token boundaries, and passage links that open the latest successful parse without a parse-run identifier. The ADR was read in full and checked against the implementation first: **no decision changed**, and three statements of detail were clarified in its *Amendments* (an empty or over-long phrase is refused `422 validation_error` through the API, and `invalid_query` is the refusal of a phrase with no positive term; the index test plans a lookup by the repository's own expression, not the complete production query; the measured 95th percentiles were 1.6 to 4.4 ms and the medians 1.5 to 4.1 ms). The status was changed in the ADR and the ADR index, and the places that gave it as `Proposed` were brought up to it. This supersedes "ADR-0024 is `Proposed`" in the row above, in the M11 entry's status, in section 8, and in the M11 report as first written. **Unchanged:** M11 is **not closed** and is not committed, pushed, or on CI; the development database is **still at `0014`** and **the acceptance authorises no database operation** (the 2026-10-23 decision stands: migrations 0015 to 0019 wait for a passing CI run and a separate approval); whether to change the language limits is still open (a new decision); the 99 new Thai strings are unreviewed; M12 has not been started. |
| 2026-10-24 | **M11 committed and pushed; its first CI run failed; two targeted fixes await CI; no scope change.** The owner authorised the commit, the push, and a CI run. M11 was committed as `2977715a8a95681b6302e76f86b1403bf963c04e` (105 files) and pushed as a fast-forward (`4e5a37d..2977715`). **GitHub Actions run 40006928342 on it failed:** the backend job passed 13 of 13 steps (pytest 2,818 passed, 18 skipped, 2 deselected; the 18 skips are all in `tests/db/test_db_backup_script.py`, which need PostgreSQL 18 client tools, and a skipped test has not passed); the web job failed at `pnpm test` with 694 passed and 2 failed, both tests of the new `?segment=` deep link in `VersionViewer.test.tsx` (lint and typecheck passed; build and `check:api` were skipped). **Cause and fix:** the effect that reads on to a linked passage depended on seeing the "loading the next page" state and stopped after the second page when a response came back before it was shown (reproduced locally by delaying React Query's notifications), and it also looped without end against a page that fails to load (64 requests in 400 ms; an existing defect); the fix asks once for each count of loaded pages, with five tests that fail on the old effect. **A second finding, fixed in the same change:** passages of documents loaded together can tie on every key of their order (they share a `created_at`), so a different planner setting returned a different order (6 of 11 queries the author chose, searched over all 12 subjects at once, on 12 distinct `created_at` values for 48 documents, under five settings that include settings affecting scans, not only joins; the 23 tied groups counted were query-specific, summed over those queries, not 23 distinct groups in the dataset), which contradicted ADR-0024 D5's "the same data gives the same order" for ties; the order now ends with the hash of the document's bytes and the chunk's id, with seven test cases, six of which were observed to fail against the old query when they were written (not reproducible from the current code); the retrieval baseline is unchanged (recall@5 0.995 and 0.996) and the order of facts was already complete. No schema, migration, or contract changed, and no rule of what is matched or how it is scored changed (only the order among passages that tie on every earlier key changed; it is now determined by the stored rows, and where such passages come from documents with identical bytes the chunk's random id decides, which is not guaranteed to be reproducible across databases or chunk runs); ADR-0024 is not changed (a clarifying amendment to its "natural key" has been proposed to the owner and is not applied). **Verified locally:** `make check` as one command, exit 0 (backend 2,843 passed, 2 deselected; web 701 passed in 50 files). **The commit that carries the fixes has not yet been through CI, and nothing here claims it passes.** This supersedes "not committed, pushed, or on CI" in the two rows above and in section 8, and the first run's counts in the M11 row. **Unchanged:** ADR-0024 is Accepted; M11 is **not closed**; the development database is still at `0014` and was not touched; M12 has not been started. |
| 2026-10-24 | **M11: the fix commit passed CI; M11 remains open; no scope change.** The two targeted fixes of the row above are in commit `248b845f4bb45ce4946a1f09cd5b320e42bf41f4` (6 files), pushed as a fast-forward (`2977715..248b845`). **GitHub Actions run 40014687313 on that exact SHA concluded `success`** (created 2026-10-23 19:51:21 UTC, which is 2026-10-24 02:51:21 in the author's machine's local time (UTC+7); completed 19:56:27 UTC, 02:56:27 in the author's machine's local time (UTC+7)): the **backend job** passed 13 of 13 steps (ruff, the format check, mypy, and pytest **2,825 passed, 18 skipped, 2 deselected**; the 18 skips are all in `tests/db/test_db_backup_script.py`, whose tests need `psql`, `pg_dump`, and `pg_restore` of PostgreSQL 18, which CI does not install; **a skipped test has not passed in CI**, and none is an M11 test; of the 72 tests in that file CI ran 54); the **web job** passed 14 of 14 steps (Biome, `tsc`, Vitest **701 passed in 50 files**, the build, and the generated-types check). The tests that failed in the first run passed. **The first run is unchanged as recorded in the row above: run 40006928342 on `2977715` failed, and CI did not pass on the first attempt.** A local `make check` on the author's machine (exit 0; backend 2,843 passed, 2 deselected, on a machine that has the PostgreSQL 18 client tools CI lacks; web 701 passed in 50 files; its log is kept outside the repository) was run on the same files before the commit; it is a local result, not a CI result. The CI result of the commit that holds this record is not recorded here. This supersedes "two targeted fixes await CI" and "has not yet been through CI" in the row above, and "a fix awaits CI" in the M11 entry and in section 8, as first written. **Unchanged:** M11 is **not closed** and awaits the owner's final review and closure decision; ADR-0024 is Accepted; the development database is still at `0014` and was not touched (a passing CI run is one of the owner's two conditions for migrating it, and the separate approval has not been given); M12 has not been started. |
| 2026-10-24 | **M11: the CI run on the documentation commit passed; M11 remains open; no scope change.** GitHub Actions run 40016985561 on commit `0c496f460f80c4bfcc9cbf5ddab5e19d6f86a206` (`docs: record the M11 CI result`, two documents) concluded `success` (created 2026-10-23 20:09:09 UTC, which is 2026-10-24 03:09:09 in the author's machine's local time (UTC+7); completed 20:17:50 UTC, 03:17:50 in the author's machine's local time (UTC+7)): the backend job passed 13 of 13 steps (pytest 2,825 passed, 18 skipped, 2 deselected; the 18 skips are all in `tests/db/test_db_backup_script.py`, whose tests need `psql`, `pg_dump`, and `pg_restore` of PostgreSQL 18, which CI does not install; a skipped test has not passed in CI, and none is an M11 test; of the 72 tests in that file CI ran 54) and the web job 14 of 14 steps (Vitest 701 passed in 50 files). The failed run 40006928342 on `2977715` stays on the record, and run 40014687313 on `248b845` remains the run of the code. This supersedes "The CI result of the commit that holds this record is not recorded here" in the row above. A proposed clarification of ADR-0024 D5 (the order of passages that tie) has been prepared for the owner and is **not applied**; ADR-0024 is unchanged. **Unchanged:** M11 is **not closed** and awaits the owner's final review and closure decision, with the acceptance of its documented limitations and residual risks; ADR-0024 is Accepted; the development database is still at `0014` and was not touched, and migrating it needs a separate approval; `medatlas_m11_run` is kept for now (a temporary state, not a retention policy; the files of its documents are in a scratch directory outside the repository that no decision keeps) and three `medatlas_test_*` databases, which M11 did not make, were not touched, and no database is dropped without the owner's explicit authorisation; M12 has not been started. The CI result of the commit that holds this row is not recorded here. |
| 2026-10-24 | **M11: the owner approved the ADR-0024 D5 amendment (the order of passages that tie) and it was applied; M11 remains open; no scope change.** The owner approved the amendment on 2026-10-24, and it was recorded as a dated entry in ADR-0024's *Amendments*, with the ADR index's paragraph for ADR-0024, `docs/milestones/M11.md`, and the row of the two fixes above brought into line. What it records: the order of passages is the score, then `d.created_at`, `v.version_number`, `s.ordinal`, `c.start_offset`, then `v.content_hash`, then `c.id`; it is determined by the stored rows; the keys are not all derived from content (`d.created_at` is a stored ingestion timestamp); and where passages tie on every key before `c.id` (documents with identical bytes), the chunk's random UUID decides, which is not guaranteed to be reproducible across databases or chunk runs and can change when the chunks are rebuilt, including through a new chunker version. The behavior had been in the code since `248b845`; the approval changes no code, test, migration, or measurement, authorises no database operation, and accepts no residual risk of M11. This supersedes "ADR-0024 is not changed (a clarifying amendment to its "natural key" has been proposed to the owner and is not applied)" in the row of the two fixes, and "is **not applied**; ADR-0024 is unchanged" in the row before this one. **Unchanged:** M11 is **not closed** and awaits the owner's final review and closure decision, with the acceptance of its documented limitations and residual risks; ADR-0024 is Accepted; the development database is still at `0014` and was not touched; M12 has not been started. This row is not committed when written, and the CI result of the commit that later holds it is not recorded here. |
| 2026-10-24 | **M11 closed by the project owner; the documented residual risks accepted, not resolved; no scope change.** The owner approved formal closure of M11 on 2026-10-24 and accepted its documented limitations and residual risks R1 to R10; the M11 report records it (*Closure*). The CI evidence: four runs, each `completed` with conclusion `success`: 40014687313 on `248b845f4bb45ce4946a1f09cd5b320e42bf41f4` (the last commit that changed code), 40016985561 on `0c496f460f80c4bfcc9cbf5ddab5e19d6f86a206`, 40082634697 on `494acd85b77035b3ed6222651f4e3cd38cdea78d`, and 40103128716 on `6cafda923a62a6e1bb845bb9a5eff32a34a03e64` (created 2026-10-24 14:34:49 UTC, which is 21:34:49 in the author's machine's local time (UTC+7); last updated 14:41:32 UTC, 21:41:32 local). In each, the backend job ran 13 of 13 steps with pytest 2,825 passed, 18 skipped (all in `tests/db/test_db_backup_script.py`, which need PostgreSQL 18 client tools; a skipped test has not passed), and 2 deselected, and the web job 14 of 14 steps with Vitest 701 passed in 50 files (the CI logs' own numbers); only documents changed after `248b845`. The failed first run 40006928342 on `2977715` stays on the record. **Closing resolves none of these, and all stay:** the limits of keyword search and its languages (the `simple` configuration, ASCII-only case folding, no Thai word segmentation, punctuation-dependent tokens; any change is a new decision); the baseline is an exact-keyword baseline over invented text; **there is no access control, and the application must remain local and single-user and must not be exposed on a network before M19**; there is no search-specific query timeout; the 18 backup-script tests are skipped in CI and must not be represented as passing there; browser, volume, and scratch-database evidence is not reproducible from the repository; the measurements come from one laptop and are not guarantees; the 99 Thai strings per locale file are unreviewed by a native reader; the development database stays at `0014` (this acceptance authorises no connection, backup, migration, or other database operation); and the final tie-breaker of the order of passages, a random chunk id, is arbitrary and not guaranteed to be reproducible across databases or chunk rebuilds. **Not authorised by the closure:** any database operation; any change to the ADR-0024 *Status* wording, to code or test comments, to search language behavior, query timeouts, CI tooling, or the roadmap's scope; any retention or deletion of scratch databases or storage; and the start of M12. This supersedes "M11 remains open", "M11 is **not closed**", and "awaits the owner's final review and closure decision" in the rows above, in the M11 entry's status, in section 8, and in the M11 report. The CI of the commit that holds this row is not recorded here. M12 has not been started. |
| 2026-11-03 | **M12 implemented through S6, committed, pushed; the remote CI passed on a re-run; M12 is not closed; no scope change.** Commit `65597372d08698637211de0fb796161c679ce602`, pushed to `main`; GitHub Actions run 41591712064: attempt 1 failed in the backend job on one test of M10 (`test_two_requests_for_one_batch_at_once_make_it_once`, a race between concurrent inserts into `synthetic_batch`, code that M12 did not touch; it also failed once in 12 runs of the test alone locally), and the re-run of the failed job passed (backend 3,773 passed, web 53 files). Delivered: the `embed` stage and migration `0020_embedding`, search by meaning and by both methods, the write guard and the multi-method retrieval evaluation, and the frozen comparison set. **Not delivered, and waiting for the project owner:** probes T4, T6, and T5 with P-15, the decisions P-08, P-18, P-19, and E-1, the comparison report (no code computes the chance baseline or the bands), and the application of migration 0020 to the development database. See `milestones/M12.md`. |
| 2026-11-03 | **M12 follow-up: probes T4, T6, and T5 run, the comparison report built and run, the M10 race fixed; M12 is still not closed; no scope change.** On the Owner's answers of the same day ("Your instruction covers all gates", "Run T5, then you decide", "Write it as a new slice", "Fix it, one line plus a test"). Probes (scripts outside the repository, a scratch database of the project cluster): binary transfer of a scan is about five times faster than text (not adopted); a list of ints is adapted to `smallint[]`; the Python order of the content hash equals the SQL order in a C-collation database; semantic search over 100,000 passages takes about 7.4 s and 150 MB (256 dimensions, random vectors). `eval retrieval --comparison` sets the three methods beside the exact chance baseline and the SHA-256 chance band of each class and says *beats* only under EV-03; run on both datasets in a disposable database, no cell says that one method beats another (diagnostics of a test-only embedder, not a finding about quality). `ON CONFLICT DO NOTHING` in `synthetic_batch_repo.insert_generated` closes the race with a deterministic test. `make check`: backend 3,832 passed, 20 deselected; web 750 passed. Commit `b64508da9cdf3517bde8dd35a1dcaaa22983c75a`, pushed to `main`; GitHub Actions run 41606391441 passed on its first attempt (backend 3,832 passed, 18 skipped, 2 deselected; web 53 files, 750 passed). **Waiting for the project owner:** P-15 and the budget of Q2 (recommendation in `reviews/M12-decisions.md` 6.42), P-08, P-18, P-19, E-1, two readings of the frozen comparison specification (exact fractions in place of floats; the rule of the halves applied once), and the application of migration 0020 to the development database. See `milestones/M12.md`. |
| 2026-11-03 | **M12: the Owner's remaining decisions recorded (documentation only); M12 is still not closed; no scope change.** P-15 decided (no hard scan limit in M12; the T5 figures are measurements of synthetic workloads, not guarantees; to be revisited with a real model or a materially larger scale); P-18 and P-19 accepted within their evidence (PostgreSQL 18.4 only); P-08 stays Proposed (no upper bound); E-1 stays unresolved and non-blocking; exact rational arithmetic accepted for the comparison, with a draft amendment beside the frozen specification (the frozen files untouched; no run under the amendment); the two cells whose halves disagree stay diagnostic-only; migration 0020 is **not** authorised for the development database (it needs a backup, a restore rehearsal, and a documented pre/post verification plan first). **Open:** Q2's numeric sub-item (D6 keeps the semantic and hybrid modes "not reported complete" until the Owner states a latency and memory budget or amends D6). See `reviews/M12-decisions.md` 6.43 and ADR-0025's seventh addendum. |
| 2026-11-03 | **M12: Q2 = N3 recorded and the documents reconciled (documentation only); M12 awaits the Owner's approval of the closure and is not closed; no scope change.** The Owner confirmed that no numeric performance budget (latency, passage scope, peak memory, or warning threshold) is specified for M12, that no hard scan limit is introduced (P-15 stands), that the T5 figures are diagnostics of a synthetic workload and not guarantees, that no warning mechanism is approved, and that no further K x 10 run is authorised. ADR-0025's eighth addendum amends D6 and W-1 accordingly: **both are satisfied for M12 as a governance gate**; "no performance or scalability guarantee is claimed" stays in force. Also corrected: the Playbook's "Last updated for milestone" (M12) and one stale sentence in its limitations; the Playbook record in the M12 report; and section 8 of this file (it said M12 was not started). Unchanged: P-08 Proposed; P-18 and P-19 accepted within PostgreSQL 18.4; the exact-arithmetic amendment still a draft; the two `DISAGREE` cells diagnostic only; E-1 unresolved and not a blocker; migration 0020 not authorised for the development database. See `reviews/M12-decisions.md` 6.44 and `milestones/M12.md`. |
| 2026-11-03 | **M12 closed by the project owner; the documented non-blocking matters accepted, not resolved; no scope change.** The Owner approved the closure of M12 on 2026-11-03, after Q2 = N3 and the eighth addendum of ADR-0025 (D6 and W-1 amended and satisfied for M12 as a governance gate), with P-15 (no hard scan limit) standing and S1 to S6 and the S7 documents complete. **The closure is governance completion, not a production performance guarantee (no numeric budget exists), not a statement of production readiness, not approval to apply migration 0020 to the development database, and not the start of M13.** Accepted, not resolved: P-08 Proposed; P-18 and P-19 within PostgreSQL 18.4; E-1 unresolved and not a blocker; the exact-arithmetic amendment still a draft; the two `DISAGREE` cells diagnostic only; ADR-0025 accepted in part; the Thai strings unreviewed; the Playbook's gaps. CI: runs 41606391441 (`b64508d`, the last code change), 41607413227, and 41619425825 passed on their first attempts; run 41593827217 (`d97beec`) had failed on the flaky M10 test that `b64508d` fixed. See `milestones/M12.md` (*Closure*) and `reviews/M12-decisions.md` 6.45. |
| 2026-11-04 | **The development database migrated to 0020, the seed checked, and the worker started (an operation, not a milestone); no milestone status changes; no scope change.** On the Owner's written authorisation for this run, after a backup and a restore rehearsal into a scratch database had passed, migrations 0015 to 0020 were applied to the development database `medatlas` (ledger from 14 to 20 rows, tables from 28 to 37, the 28 old tables with the same row counts apart from the two migration ledgers; a second run applied none; `make integrity` exited 0). `make seed` found the hand-authored set already loaded and changed nothing. The worker was started, and one invented document of the seed batch was prepared for search and embedded with the fake embedder (13 chunks, 13 embeddings of 256 dimensions); a search of its subject answered in three modes (keyword 2 passages, semantic 13, hybrid 13 with coverage 13/13, `test_only: true`). These are synthetic, test-only checks: not evidence of retrieval quality, of a real model, or of readiness for production. **Not done:** `make terminology` (its tables are empty, pending the Owner's UCUM decision); the scratch database of the rehearsal was kept and not dropped. The rows of 2026-11-03 that say migration 0020 was not authorised for the development database were true on their date; the Owner's later authorisation is a new decision, and those rows stay as written. **M12 stays closed, and M13 is not started.** The record and its figures are in `runbooks/dev-db-m7-migration.md`, section 12. |
| 2026-11-04 | **The development phase placed on hold (a project status, not a milestone); M1 to M12 complete; M13 not started; no next milestone authorised; no scope change.** On the Owner's instruction, the current-state statements of `README.md` (its status, its description of search, its list of migrations), `docs/PLAYBOOK.md`, `docs/runbooks/dev-db-m7-migration.md`, and this file were reconciled with the state of the development database after the run of the row above (the README had still said that M10 was the latest complete milestone); the dated milestone reports, the ADRs, the reviews, and the older rows of this log were left as written. The hold record (what is kept, what waits for the Owner, how to resume) is in section 8. **The hold establishes nothing about production readiness:** the verification of the development database is synthetic and test-only, no terminology is loaded (the UCUM decision is the Owner's), and the embedder is a fake. No restart date or schedule is set. |

---

## 7. Unscheduled / Deferred Ideas

Intentionally not on the roadmap. Each needs a justification and an amendment before scheduling.

- OCR and scanned-document ingestion
- Rule-based extractors for structured text (lab tables)
- LLM-assisted synthetic document rendering
- Model-based rerankers and query rewriting
- Cross-subject research and cohort analysis
- Dedicated graph or vector databases
- Multi-language **document** support beyond English (the UI itself is available in Thai and English since
  2026-10-03; another UI language only needs a locale file)
- Inferred-fact production (rules defined in DATA-MODEL 3.6; no milestone produces them yet)
- Human-entered facts (rules defined in DATA-MODEL 3.6; no milestone produces them yet)
- Text-based PDF parsing (the M3 entry allows it only through a small, ADR-approved library; none is approved)
- Subject suggestion for unassigned documents; "move and re-derive" for wrongly assigned documents
- Multi-tenancy, SSO, formal compliance work
- Browser end-to-end tests (proposed in [ADR-0019](adr/0019-browser-end-to-end-tests.md), still `Proposed`: a dependency, a script, and a CI job; **deferred by the owner on 2026-10-20**, so not adopted and not an M6 requirement)
- Any handling of real patient data (requires its own security, privacy, and legal design)

---

## 8. Next Milestone to Implement

**Phase hold (recorded 2026-11-04).** M1 to M12 are complete, and M12 was closed by the Owner on 2026-11-03. The development phase is **on hold**. That is a project status: it is not a milestone, and it is not a claim that anything
needed for production is done. **M13 has not started and no next milestone is authorised; this document sets no restart date and no schedule.** What the hold leaves, as facts of 2026-11-04:

- **The code** is as of the last code change, `b64508d`; the commit that closed M12 is `0039cd0`; the commit that holds this record is the latest on `main`. The application source and tests were not changed by the hold.
- **The development database** `medatlas` (PostgreSQL 18.4, `127.0.0.1:54329`) has migrations 0015 to 0020 applied (20 ledger rows, 37 tables). It was verified only within the synthetic, test-only scope of
  [`runbooks/dev-db-m7-migration.md`](runbooks/dev-db-m7-migration.md), section 12: one invented document chunked and embedded with the fake embedder (13 chunks, 13 embeddings of 256 dimensions), and a search of its subject in the
  three modes. That is not evidence of retrieval quality, of a real embedding model, or of readiness for production.
- **Waiting for the Owner:** the decision about the UCUM file (no terminology is loaded; `make terminology` has not been run); and the non-blocking matters M12 was closed with ([`milestones/M12.md`](milestones/M12.md), *Closure*, R1 to R10).
- **Kept, and not to be deleted by the hold:** the development database; the scratch database `medatlas_scratch_m12_20261104_002749` (kept by the restore rehearsal; dropping it needs a separate instruction and a check of its identity); the
  backup `.local/backups/m12-0020-20261104-002712/`; the storage in `.local/storage`; and one invented document (`2f7d0520…`) whose chunk and embedding rows are immutable (do not change its subject or delete them).
- **Services:** the hold starts with the API, the web app, and the worker not running. The worker was stopped on 2026-11-04 by the system's memory management (the machine was critically low on memory), not by a fault of its own, and
  was not restarted. The hold procedure stops the project-local PostgreSQL cluster last, with `make db-stop`, after this record is committed; whether it is running at any moment is shown by `make db-status`, not by this text.
  Nothing restarts by itself.
- **To resume,** start what is needed on purpose (`make db-start`, then `make worker`, `make api`, and `make web`, as in the README, *First run*), check `make db-status`, and read [`PLAYBOOK.md`](PLAYBOOK.md) and
  [`runbooks/dev-db-m7-migration.md`](runbooks/dev-db-m7-migration.md). M13 begins only on a separate, explicit authorisation from the Owner.

**M12: Semantic & Hybrid Retrieval.** *Status (2026-11-03): closed by the project owner (see [`milestones/M12.md`](milestones/M12.md), *Closure*).* S1 to S6 are implemented, committed, pushed, and CI-verified; S7 (the report, this roadmap, the probes, and the dated amendment of D6 and W-1 under Q2 = N3) is written; the Owner approved the closure on 2026-11-03. The closure is not a production performance guarantee and does not authorise migrating the development database. *Note (2026-11-04): the Owner authorised that operation separately, and migrations 0015 to 0020 were applied to the development database on 2026-11-04 (record: [`runbooks/dev-db-m7-migration.md`](runbooks/dev-db-m7-migration.md), section 12; change log, 2026-11-04). The statements below and in the entries above that the development database is at `0014`, or that migrations are not applied to it, describe the state when they were written. This changes no milestone status.* No milestone after M12 is started or defined here: **M13 is not started and needs a separate, explicit authorisation from the Owner.** *What follows was written when M12 had not started, and is kept as the history of what M12 was to pick up.* When it was written: The project owner has decided on M11 (ADR-0024 accepted; M11 closed on 2026-10-24), so its depends-on, M11, is complete and closed
(see [`milestones/M11.md`](milestones/M11.md)); **the closure does not start M12, which begins only when the owner instructs it.** M12's entry (section 5) is the baseline. What a plan for it should pick up (information; the binding statements are in the entries and section 6):

- **State left by M11:** complete and closed (2026-10-24): committed and pushed; the first CI run (40006928342, on `2977715`) **failed** in the web job, and the fix commit `248b845` **passed CI** (run 40014687313, with 18 backend tests skipped), as did the three documentation commits after it (runs 40016985561, 40082634697, and 40103128716, the last on `6cafda9`); the project owner approved closing it on 2026-10-24 and accepted its residual risks, unresolved (see the change log, 2026-10-24). **ADR-0024 is Accepted (2026-10-24)** (the owner's five answers authorised the work; the owner then accepted the ADR as a whole, with its documented limitations; it authorises no database operation); ADR-0023, ADR-0022, and ADR-0021 are Accepted;
  ADR-0019 is still `Proposed`; ADR-0020 is accepted for D1 to D4 only. M11 added migration **0019** (`text_chunk`, the stage `chunk`, and five full-text indexes). Migrations **0015 to 0019 are not applied to the development database** (still at `0014`;
  `make migrate` is the owner's step, after a fresh backup, then `make terminology`; **by the owner's decision of 2026-10-23, not before a passing CI run and a separate approval** (a passing CI run now exists, run 40014687313; the separate approval has not been given), and nothing in M11 gives that approval), so `make integrity` and
  the **Data health** page refuse it (exit code 2, `503 schema_out_of_date`) until then.
- **What M11 gives M12:** `text_chunk` (a piece of one segment with its offsets, immutable, the database holding that its text is the segment's text), the `chunk` stage (deterministic, requested by a person, one run per parse and chunker version),
  keyword retrieval in two lists that are never merged (passages and facts, ranked by `ts_rank_cd`, each hit with its method, score, matched words, and highlight ranges), the filters (document type, fact state, date), the **subject** as the only scope
  (no search across subjects), and a **retrieval baseline on queries made from the M10 answer keys** (41 and 55 queries over the two committed datasets; recall@5 0.995 and 0.996, MRR 1.000; EVALUATION.md). That baseline is an exact-keyword baseline
  over invented text: M12's comparison "keyword vs semantic vs hybrid" is to be made on these same queries, and **cannot show what keyword search misses (a synonym, an abbreviation, a misspelling, Thai without spaces)**, because the key labels a
  statement by the words it was written with; M12 would need queries that the key does not label by their own words, and who writes them is a question for the owner.
- **The `simple` configuration's limits are an open decision (ADR-0024, *Open decisions*):** case folding is ASCII-only in a database created without a locale (the project-local cluster), Thai is not cut into words, and punctuation decides what a word is. A
  semantic retrieval does not fix a keyword search's tokenization, and the owner may want to decide the database's locale before or with M12.
- **A passage's link opens the latest parse** (ADR-0024, *Consequences*): with one parser version today the chunk's parse and the latest parse are the same; when a second exists, the link should carry the parse run. Embeddings must add their own reassignment
  check as chunks did (`document_has_chunks`, M11), with a test.
- **Volume, measured by M10 (D3, nothing changed):** at 194,004 facts (17,912 documents, 502 MB) the integrity checker took **1.1 s** from the command line and **0.83 s** through the API, all 21 checks passing, so the full scan is not a
  problem at that volume (ADR-0022, "What would justify revisiting"). A generated subject of 50 documents has 571 to 607 facts, so **the timeline's cap of 500 is reachable** and the answer says `truncated` (ADR-0021 D5: the owner asked
  for pagination to be reviewed; no change was made). **The review queue is linear in the number of facts** (M6's query): 0.46 s to 0.69 s for a page of 100 at 194,004 facts, against 45 to 70 ms at 20,910, whatever `purpose` is asked
  for, so hiding evaluation subjects does not make a research reviewer's queue cheaper. **Deferred by the owner on 2026-10-23: no change was made, and none of it is claimed fixed.** These are measurements from one laptop, one run each, with the application and the database on one machine and the facts written by a perfect reader of the key; they are not a performance guarantee.
- **Gaps M9's checks found; hardening deferred by the owner on 2026-10-23** (DATA-MODEL section 6; ADR-0022, D5 and *Amendments*): `payload_state` can disagree with its payload row; a span nothing cites can be inserted; and four rules only code holds.
  None is enforced by the database, and the checks only detect a breach afterwards. They are accepted as residual risks for the M9 scope while the existing write paths remain the only supported ones, and must be revisited before a second
  fact-writing path is introduced. No migration is written or approved. (M10 writes through the same paths: the generator calls the `subject` and `document` services, and the extract stage writes the facts.)
- **A fact has five kinds** and the **producer's component version is "2"** for facts extracted since M8 and "1" for the M5b ones; the integrity checks do not assume one prompt.
- **The timeline reads facts, not mappings; a time is not corrected and condition onset is not built** (ADR-0017, ADR-0018 D3, ADR-0021 D1 and D2). **Verification has two targets** (a fact, a mapping), a mapping is never
  corrected (ADR-0020, D1), and a converted number is computed on reading and never stored. The integrity checks do not cover mappings (ADR-0022, D3).
- **Single local reviewer.** There is no sign-in, role, or second-reviewer rule (M19), so a person can verify their own correction. The provenance page and the report are readable by anyone who can open the app, and **the
  synthetic-batch endpoint is open to anyone who can reach the API** (bounded to 25 subjects of 8 documents per request, with no limit on requests).
- **Follow-ups that do not block M11:** the 19 px sideways overflow of the upload form's file input at 375 px (M2); the Thai strings added in M5b to M10 are unreviewed (M10's are listed in its report); on a phone the review page
  shows the whole queue above the open fact; five older web tests still leave a request in flight (the M5b closure note); the browser evidence for M6 to M10 is not reproducible from the repository (ADR-0019 is deferred by the
  owner and still `Proposed`; Playwright is not adopted); the 18 tests that need PostgreSQL 18 client tools are skipped in CI (installing them is a deferred decision); generated documents cannot be extracted with the default offline
  model, which has recorded answers for the sample documents only; and the live evaluation and the live check of the Anthropic adapter have never been run (M5b D3, still replay-only), so **nobody has measured whether a real
  model reads the five kinds well**, and the generated datasets measure no model either (their "model" is a perfect reader of the key).
- **Settled by the owner (2026-10-20 to 2026-10-24), so M12 builds on them (ADR-0024 is Accepted as a whole, 2026-10-24):** ADR-0018's D1 to D6, ADR-0020's D1 to D4, ADR-0021's D1 to D6 (with F1 and F2), ADR-0022's D1 to D5 as amended (D5 hardening deferred), and ADR-0023's D1 to D8 (the answer key is a file; evaluation subjects, whose documents are never added to; volume measured, not changed), and ADR-0024's D1 to D7 (keyword search by PostgreSQL full-text search with the `simple` configuration, one named subject, chunks and the `chunk` stage; its documented limits stand). **Not to pre-empt:** ADR-0019 (browser tests) and ADR-0020's D5 (the UCUM licence).
- **Reassignment is refused once any fact exists, in any state, including a rejected one** (tested in M6), once a version has a succeeded chunk run (M11, `document_has_chunks`), and a document of an evaluation subject cannot be reassigned or given a new version at all (M10). Embeddings and interpretations must add their own check, with a test, when they arrive.
- The golden sets' scores are from hand-authored recordings (or, for the generated datasets, a perfect reader of the key) and test the validation and resolution code, not a model; reviewer feedback is exported to a file nothing reads back (the
  scorer and gate are M17; a loader for the file is **planned for M17 and not built**, section 6, 2026-10-20), and the evaluation tables still have no expected output, whose design stays with M17 (ADR-0018; ADR-0023, D1).
