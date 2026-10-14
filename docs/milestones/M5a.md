# M5a: Structured Extraction: Conditions End to End: milestone report

**Status:** complete and closed, 2026-10-14. Implemented 2026-10-13 and reviewed at closure on 2026-10-14. Committed as
`8056b78` (`feat: add condition extraction and evidence-backed facts`) on top of `510efc5` (the tree was clean when M5a
started). The three ADRs were accepted by the project owner on 2026-10-14, and migrations 0010 to 0012 are applied to the
development database. The push to `origin/main` and the result of CI are **not recorded in this report**. Roadmap entry:
[`../ROADMAP.md`](../ROADMAP.md) (M5a).

**Playbook updated:** sections *What MedAtlas is for*, *Read a version*, the new *Extract conditions* and *Read the
conditions found*, *Reassign a document*, *Messages and what to do*, *Current limitations*, and *Terms*; "Last updated for
milestone" is now M5a. The workflows were tried in a real browser against the running application (below); the interface text
the Playbook quotes was checked against `web/src/core/i18n/locales/en.json` (the only bold strings not found verbatim are
assembled examples such as **Location s1/p2**).

## Objective

Prove the full extraction pipeline on one fact type: take a parsed document and produce **unverified, AI-extracted
`condition` facts** whose every claim points at the exact words in the document, with the model's output treated as untrusted,
re-extraction idempotent, and the result shown in the app with its origin, verification state, and certainty always visible.

## Implemented scope

- **The two-phase stage** that lets a stage call a model without a transaction open (ADR-0013 amendment, accepted): `prepare`
  (no transaction; reads, asks, validates, keeps proposals in memory, heartbeats before each call) and `commit` (the worker's
  transaction, which also marks the run `succeeded`). A runtime guard (`assert_no_transaction_open`) makes the model helper
  refuse to call while a transaction is open. The 10-minute lease now measures silence (`heartbeat_at`).
- **The `extraction` module:** prompt `extract_conditions` v1; input selection (6,000-character groups, path labels, ancestor
  headings); quote location (whitespace-tolerant, **exactly once**, else `not_found` or `ambiguous`); per-proposal validation
  in two layers; the `extract` stage; `POST /documents/{d}/versions/{v}/extract`; the golden evaluation and
  `python -m medatlas eval extraction` (`make eval-extraction`).
- **The `fact` module** (conditions only; **a fact is one mention in one document version**, ADR-0015): `fact`, `fact_revision` (revision 1), `fact_condition`, `source_span`,
  `evidence_link`; idempotent recording with corroboration; `GET .../facts` and `GET /facts/{id}`.
- **The Anthropic adapter** (`ai/client/anthropic_provider.py`, standard library only, no dependency; ADR-0016, accepted) with a 300-second wall-clock deadline per call, and
  the configuration `MEDATLAS_AI_PROVIDER` (default `replay`), `MEDATLAS_AI_MODEL`, `MEDATLAS_ANTHROPIC_API_KEY`,
  `MEDATLAS_ANTHROPIC_BASE_URL`, `MEDATLAS_AI_RECORDINGS_FILE`. The worker builds the provider and registers `extract`.
- **The run link and `domain_invalid`** inherited from M4: `ai_invocation.processing_run_id`, the outcome, and
  `ai_invocation_rejection`; the run-level validation summary.
- **The reassignment check** (the standing obligation of M2 and M3): reassigning a document is refused once a fact cites it, and
  the extract commit re-reads the subject under the document lock.
- **Frontend:** the `facts` module (`VersionFacts`, `ExtractionPanel`, `FactList`, `FactItem`, `SourcePassage`) and the shared
  provenance badge family (`components/provenance`: origin, verification, certainty), slotted into the version page after the
  parse status through a render prop so the `documents` module imports nothing from `facts`. Thai and English strings.
- **Fixtures:** `extraction-golden-v1.json` (14 invented notes with an answer key), `extraction-golden-recordings.json`,
  `extraction-recordings.json` (demo answers for the six seeded documents); READMEs say they are synthetic.
- **Docs:** `EXTRACTION.md`; ADR-0013 amendment, ADR-0015, ADR-0016; updates to ARCHITECTURE, DATA-MODEL, AI-ARCHITECTURE,
  EVALUATION, ROADMAP, README, PLAYBOOK, the ADR index, `.env.example`, `Makefile`.

### Deliberately not built

Observation, medication, procedure, and event facts; temporal fields; verify, correct, or reject; `verification_decision`;
terminology; rule-based extractors; inferred facts; relations; search; interpretations (the roadmap's "out of scope", copied
verbatim in the plan). Also not built: a recorder that captures live answers into a recordings file; merging the same
condition across places or documents (see ADR-0015's open decision); a regression gate (M17); any write endpoint for facts; a facts view outside the version page.

## Architecture impact

New modules `extraction` and `fact`. `processing` still imports only `platform`; `ai` only `platform`; `fact` only `platform`;
`extraction` only `ai`, `document`, `fact`, `processing`, `platform`. The one new cross-module call is `document` ->
`fact` for the reassignment check, limited to one file by a test. The extract endpoint is in `extraction`, not `document`
(ARCHITECTURE §4), to avoid a cycle. No service or controller imports `ai.client` (tested). Details: ARCHITECTURE §3.2, 3.3, 4, 6.2.

## Database changes (migrations 0010 to 0012, new, forward-only, applied to the development database on 2026-10-14)

- **0010 `processing_ai_stages`:** stage `extract`; error codes `provider_unavailable`, `no_recorded_response`,
  `model_refused`, `model_output_invalid`; columns `parent_run_id`, `prompt_version_id`, `provider`, `model`, `heartbeat_at`,
  `proposals_accepted|corroborated|rejected`; checks tying them to the stage; the guard trigger keeps identity immutable and the
  heartbeat monotonic; live-run uniqueness includes parent, provider, and model.
- **0011 `ai_run_link`:** `ai_invocation.processing_run_id` (composite FK to the run's prompt version; trigger: same provider);
  outcome `domain_invalid`; `ai_invocation_rejection` (immutable; deferred trigger: a `domain_invalid` call has at least one).
- **0012 `fact`:** `fact`, `fact_revision`, `fact_condition`, `source_span`, `evidence_link`; the substring rule for quotes; the
  rule that a fact's evidence lies in the parse its run read and in a document of the fact's subject; a deferred trigger that every
  fact has revision 1, its content, and evidence; `UNIQUE (subject_id, proposal_key)`; all five tables immutable.
- Verified: apply from empty (twice; the second applies nothing); applied to a **scratch copy of the populated development
  database** first (data preserved, nothing pending afterwards); then applied to the development database itself with
  `make migrate` after re-confirming the target (`medatlas` on 127.0.0.1:54329, the project-local cluster, no other sessions)
  and taking a safety dump. **Result: 12 migrations applied (latest `0012_fact`), 16 subjects, 21 documents, 31 versions, 13
  segments, and 1 parse run unchanged, 0 facts, and a second `make migrate` applied nothing.** The constraints are exercised by
  `test_processing_ai_schema.py`, `test_ai_run_link_schema.py`, and `test_fact_schema.py` (see Tests).

## API changes

New: `POST /api/v1/documents/{d}/versions/{v}/extract` (202 or 200; 404, 409 `subject_required` / `parse_required`, 503
`provider_not_configured`), `GET /api/v1/documents/{d}/versions/{v}/facts` (paged), `GET /api/v1/facts/{id}`; both reads send
`Cache-Control: private, no-store`. Changed: `POST .../assignments` can answer 409 `document_has_derived_data`; a
`ProcessingRunResponse` gains `parent_run_id`, `provider`, `model`, `proposals_accepted`, `proposals_corroborated`,
`proposals_rejected`; its `stage` and `error_code` gain values. `openapi/openapi.json` and `web/src/core/api/schema.d.ts` were
regenerated; the contract test and `check:api` pass.

## AI changes

Prompt `extract_conditions` v1 (note passed verbatim between markers, declared data); output schema of proposals with no ids,
offsets, or states; validation layers: parse, schema (M4), then per proposal: closed-world segment label, quote exactly once,
condition in quote, length, duplicate; the model never supplies a position. The Anthropic adapter (requests: model,
`max_tokens`, messages only; no redirects; bounded retries; failures are codes). **The adapter has not been run against the
real service.**

## Tests

Backend: 761 before, **1126 passed, 2 deselected** (the two opt-in live tests, not run) now. New files cover the transaction
guard, the two-phase worker (through the real worker, observing the database from another connection, including fencing: a
worker given up on cannot commit), the processing and AI schema changes, the fact schema (constraint tests), recording and
idempotency (including concurrent commits of one proposal), proposal keys, the quote locator, the selector, the validator, the
prompt, the extract stage (fabricated quote and segment, injection, all-or-nothing, re-extraction, every failure code, a
reassignment during the model call, **the same wording at two places, in two documents of one subject, and found again by a
second model**), the API (extract, facts, paging, no-verify endpoint, reassignment refusal) and its privacy (sentinel text
never in logs, runs, or errors), the golden evaluation (scoring rules, key validation, exact committed numbers), the demo
recordings, the Anthropic adapter against a local stub (**49, including a reply that trickles in, the deadline covering
retries, and the deadline plus a socket timeout fitting inside the worker's lease**), architecture rules, and the updated
provenance conformance test. Web: 176 before, **249 passed** now (provenance badges, code-point offsets, source passage, fact item
including places versus extractions, the whole section against a fake server in English and Thai with axe, the page composition,
and the reassignment refusal message).

## Verification

**Final gate, 2026-10-14, on the final code (one run, as asked):** `make check` (backend ruff check, ruff format --check, mypy,
pytest; web biome, tsc, vitest, build; OpenAPI drift check): **exit 0**. Backend `1126 passed, 2 deselected in 77.76s`; web
`25 files, 249 tests passed`. Live-provider tests were not run.

Closure checks, 2026-10-14:

- **Mutation spot-checks** (each file restored and verified; every one made a test fail): ignoring quote ambiguity; dropping the
  condition-in-quote check; dropping the commit-time subject re-check; dropping the reassignment refusal; allowing a model call
  inside a transaction; a case-sensitive proposal key; **a fact identity that ignores the document version; a validator that
  rejects the same wording at another place; counting a same-run repeat as already known; an adapter that reads the reply
  without watching the deadline; an adapter that waits for a retry that would overrun the deadline; an adapter deadline longer
  than the lease**; and, in the web app, UTF-16 offsets, showing every evidence row as its own place, and counting evidence rows
  as extractions. **Not re-run:** the two mutations of `0012_fact.sql` (the database's evidence requirement and quote-substring
  rule), because that migration is now applied to the development database and I do not edit an applied migration even
  temporarily; both were caught on 2026-10-13 against the same file, and the constraint tests passed in the gate.
- **Real processes on a scratch database** (created, migrated, dropped; API, worker, and Vite dev server started and stopped by me;
  the development database was not used): a note that repeats its wording gave one fact with two places and accepted 2, already
  known 0, rejected 0; a second document of the same subject with the same words gave its own fact; logs held no document text.
- **Real browser** on that run (Chromium, English and Thai): one entry, **Found in 2 places in this version**, both places marked,
  axe including colour contrast clean, no console errors or warnings. The earlier whole-flow browser run (2026-10-13: panel and
  list states, Enter and Space on the disclosure, the blocked unassigned document, the reassignment refusal in the app's own
  words, 375 px with no sideways scroll, dark mode) was made before the identity change and the new places line; the parts of the
  page that changed were re-checked as above.
- **Scan for control and invisible characters** over every changed and new file: see the result recorded in the final reply
  (run after the last edit to this report).

Earlier results (2026-10-13): `make check` exit 0 with backend 1111 and web 247 passed, before the closure decisions below; the
real-process run of the parse and extract flow on seeded documents (nine conditions for the discharge summary, repeat request
200, reassignment refused 409, an unassigned document refused, a document with no recording failed `no_recorded_response`
once and left no facts).

### Initial evaluation report (`make eval-extraction`, replay, 2026-10-13)

14 notes; expected 36, accepted 36, matched 34; precision 0.944, recall 0.944, F1 0.944; assertion accuracy 0.912 (polarity
1.000, experiencer 1.000, modality 0.941, certainty 0.971); 39 proposals, quote-found rate 0.923, fabricated-citation rate
0.051; rejected `quote_ambiguous` 1, `quote_not_found` 1, `unknown_segment` 1; forbidden conditions that became facts 1; one
note needed a retry. **These come from answers a person wrote (some deliberately wrong). They measure the validation and
scoring code, not any model.**

## Acceptance criteria

1. Model calls never inside a transaction; resolution designed and tested through the worker: **met** (`test_two_phase_worker.py`,
   `test_extract_stage.py`, `test_transaction_guard.py`; the ADR-0013 amendment is accepted; fencing is tested: a worker given up on cannot commit).
2. Migrations: **met** (apply from empty twice; tests above).
3. DB-enforced evidence rules: **met** (constraint tests; two mutation checks on 2026-10-13).
4. Per-proposal validation layers: **met**.
5. A fabricated quote, a fabricated id, and an injected order never become facts: **met for fabrication**. **Partly met for
   injection:** a model that obeys an order by quoting the order's own words yields an unverified fact citing those words. It is
   counted by the golden set (`forbidden accepted 1`) and documented as a limit; only human verification (M6) addresses it.
6. Idempotent re-extraction, corroboration by a second run: **met**, with identity now one mention per document version.
7. Extraction refused without a subject; reassignment refused once facts exist (with a race test): **met**.
8. All-or-nothing run: **met**.
9. Every fact response carries origin, verification state, and certainty; UI loading, empty, error, and partial states in Thai
   and English; a real-browser run: **met**. The Thai wording is mine and unreviewed.
10. Golden evaluation via replay with exact committed metrics: **met**.
11. Adapter stub tests separate from an opt-in live check: **met**; **the live check has not been run** (no key).
12. `make check` passes, the contract is regenerated without drift, scope audit clean: **met** (no new dependency; no later
    milestone's table, endpoint, route, or module).

## Decisions made by the owner (2026-10-14)

- **Accepted:** the ADR-0013 amendment (two-phase stages, heartbeat, fencing, runtime guard), ADR-0015 (fact storage, evidence,
  idempotency), and ADR-0016 (the Anthropic provider, its configuration, and that document text leaves the machine with a live
  provider).
- **Fact identity (ADR-0015, option B):** a fact is one mention in one document version. Found while reviewing the ADR: the key
  as first built ignored location, so the same wording in two paragraphs became one fact and the second mention was rejected
  (its evidence lost), and the same wording in two documents of one subject (two visits) became one shared fact. The owner chose
  to add the document version to the key; repeats in a version are now more evidence for one fact. This changed code, tests, and
  docs, not the schema. Documentation that had said "the same condition quoted in two places is two facts" was wrong and was
  corrected.
- **Adapter deadline:** a 300-second wall-clock deadline per model call, retries included, because the socket timeout limits each
  wait and not the call (worst case 390 seconds, inside the worker's 600-second lease; a test checks the sum).
- **Dev migration:** apply 0010 to 0012 to the development database now (done, above).

Smaller decisions recorded in the roadmap change log: no `original_wording` column (revision 1 is the original); the extract
endpoint is in `extraction`; `document` depends on `fact` for the reassignment check; ambiguous quotes are rejected, not guessed;
`ai_invocation_rejection` is an added table (it makes per-layer validation answerable in SQL).

## Limitations

- The Anthropic adapter was exercised only against a local stub. Streaming, real rate-limit behaviour, and model availability are
  unproven, and a non-streamed request whose generation takes longer than the 90-second socket timeout will fail as a timeout.
  Run `MEDATLAS_LIVE_TESTS=1 MEDATLAS_ANTHROPIC_API_KEY=... uv run pytest -m live tests/live` (not run).
- Validation proves where the words are, not that the model understood them: wrong polarity, experiencer, modality, certainty,
  a non-condition listed as one, and an obeyed injected order pass (see EXTRACTION.md §6).
- Identity is per document version: uploading a corrected file as a new version creates that version's facts again, and nothing
  merges facts across documents or visits yet.
- The transaction guard counts `Database.transaction()` in the calling context; a raw connection or a thread started inside a
  transaction is not seen. The worker finishes its current run before stopping. Two runs inserting overlapping facts in opposite
  orders can deadlock; one is aborted and retried.
- Documents with a segment over 20,000 characters, or needing more than 40 groups, are refused.
- The default provider answers only for the six seeded documents; anything else fails `no_recorded_response`.
- A first full web test run on 2026-10-13 had 6 worker-timeout failures from Vitest's pool (not an assertion failure); reruns and
  both `make check` runs passed. Not diagnosed. It did not recur in the final gate.
- The Thai strings are unreviewed.

## Technical debt and deferred work

No recorder for live answers (hand-authored recordings must be re-authored when the prompt changes); the golden set is small;
no regression gate (M17); `proposal_key` ignores location within a version (ADR-0015; one mention per place would be a new key version); the facts list shows only facts with evidence
in this version; no facts view outside the version page; per-run history of rejected proposals is only in SQL.

## Next milestone

M5b (observations, medications, temporal context) extends the same pipeline. It has not been started. Run the live check first
if a real provider is wanted.
