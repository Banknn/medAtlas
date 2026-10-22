# ADR-0022: The provenance explorer and the integrity checks

**Status:** **Accepted (2026-10-23)**; written as Proposed on 2026-10-22 in M9. The project owner approved the plan's five decisions (D1 to D5, below) on 2026-10-22 and
authorised M9 to start on them, which was not an acceptance. After M9's read-only final review and the documentation corrections of 2026-10-23 (see *Amendments*), the owner **accepted the ADR as a whole** on
2026-10-23: D1 to D5 as amended, with the D5 hardening deferred and gaps A to D accepted as residual risks on the conditions in *Amendments*. The acceptance does not say that the database enforces the invariants of D5 (it does not), and it
says nothing about a real model (every check ran on recorded or scripted answers) or about ADR-0019 (still deferred). It refines ADR-0002, ADR-0003, ADR-0015, and ADR-0018 and changes none of them.

## Context
M9 makes the evidence and provenance structures "inspectable and verifiably intact" (ROADMAP, M9): a reader should see a fact's whole history
in seconds (PROJECT.md section 12), and a developer should have tooling that detects data-integrity violations. The roadmap fixes the chain
(fact, revisions, decisions, evidence, span, segment, version, parse run; and the extraction run, its model calls, and their prompt version)
and four families of check (a quote equals its source text, no orphans, provenance completeness, state and decision agreement). It does not
say where the code lives, what each check asserts, what a result means when something could not be checked, or how the checks are run. Four
facts of the accepted design shape the answers:

1. **The database already refuses most violations** (triggers and foreign keys of migrations 0005 to 0017). A check therefore finds a violation
   only when something got past the database: a restore made with triggers off, a superuser's edit, a defect in a later migration, or a rule
   that only application code holds. The checks are belt and braces, and the ones that guard rules only code holds are where they earn their keep.
2. **The chain crosses five modules**, and `fact` may depend only on `platform` (ARCHITECTURE 3.3), so the chain cannot be assembled inside `fact`.
3. **No endpoint exposes raw model input or output** before M19 (ARCHITECTURE section 4), and a fact's JSON is not extended (ADR-0018, D1).
4. **A run's model calls record the opaque ids they were given** (`ai_invocation.input_ids`; for an extraction, the segments of the group), so
   "which call was given the segment this quote is in" is a recorded fact, while "which call produced this fact" is not recorded and is not claimed.

## Decision

### D1. A read-only module `provenance`
`provenance` has `type/ repo/ service/ controller/`, **no table, and no migration**, like `timeline`. Its services call the services of
`fact`, `document`, `processing`, `ai`, and `verification` to assemble a fact's chain. The one place it reads tables directly is the integrity
checker's repo, which runs plain read-only SQL across tables the modules above own; ARCHITECTURE 3.3 allows exactly this ("a clearly named
read-only query in the consuming module, documented as such"), and the repo's docstring says so. It also reads yoyo's ledger (not a domain
table) to know whether every migration is applied. It depends on those five modules and `platform` and on nothing else, no module depends on it,
and tests check both. `ai` gains two read-only additions the chain needs (the calls recorded for a run, and a prompt version by id); no
existing function changes. **A limit of the explorer (stated 2026-10-23):** it assembles a fact's chain through several service calls, each in its own transaction, so a response is not guaranteed to show one
consistent snapshot of the database if related state changes between the calls (a decision recorded while the page is being assembled, for example). The integrity report, by contrast, is read in one snapshot (D4).

### D2. The integrity checks
Twenty-one checks in four families. Each has a stable code, counts the rows it examined, and counts the rows that violate it. **A pass means
only that the rows examined satisfy the assertion written here**, and the report says what it does not cover.

| Code | Asserts (for every row examined) |
|---|---|
| `quote.span_text` | a span's `quote` is exactly the segment text at its offsets (counted in characters, as the database counts them) |
| `references.evidence_targets` | an evidence link points at an existing fact, an existing span, and an existing extraction run |
| `references.span_segment` | a span points at an existing segment |
| `references.segment_source` | a segment points at an existing document version and at a parse run of that same version |
| `references.run_inputs` | an extraction run points at a parse run of its own version and at an existing prompt version |
| `references.decision_targets` | a fact decision points at an existing fact and at an existing revision of it |
| `references.revision_content` | a revision has the typed content of its fact's kind |
| `references.content_revision` | a typed content row belongs to a revision of its kind |
| `references.invocation_targets` | a model call points at an existing prompt version and, when it names one, an existing run |
| `references.unused_span` | a span is used by at least one evidence link (a span nothing cites is an orphan) |
| `completeness.fact_producer` | a fact's producing run is a finished, succeeded extraction that names its component and version, prompt version, provider, and model |
| `completeness.first_revision` | a fact has a revision 1, written by its producing run and by no person |
| `completeness.fact_support` | an AI-extracted fact has at least one `supports` link found by its producing run |
| `completeness.evidence_scope` | a link's span lies in the parse its run read, in a document of the fact's own subject |
| `completeness.evidence_call` | the segment a link cites was given to at least one recorded, usable call of the run that found the link |
| `completeness.time_context` | a fact of a kind that is read for a time has its time row for revision 1, and a time's phrase evidence is a `context` link of the same fact found by the revision's run |
| `state.latest_decision` | a fact's state and last decision number are those of its latest decision, or `unverified` with none |
| `state.decision_chain` | a fact's decisions are numbered one after another from 1, and each starts from the state the previous one ended in |
| `state.revision_numbers` | a fact's revisions are numbered one after another from 1; revision 1 is by a run and every later one by a person |
| `state.correction_decision` | a revision after the first is the result of a `correct` decision of the same reviewer, on that revision |
| `state.payload` | a model call's `payload_state` agrees with its payload row (`retained`: text present; `purged`: row with the text cleared; `none`: no row) |

`state.payload` is the one rule the database does not hold (the M4 report noted it, and ADR-0014 records it in its Consequences); it is in the report so that M9 finds out whether code alone
guards it. **The verdict.** Each check is `passed`, `failed`, or `not_run` (with a reason code: `check_failed`, `timed_out`). The report is
`failed` if any check found a violation, otherwise `not_run` if any check did not run, otherwise `passed`. **A check that could not run is
never a pass.** Counts are always complete; only the *listing* of violations is capped (20 per check by default, at most 100), and each listed
violation is a kind of record and an id, plus the fact's id where there is one. **A report carries no document text, no quote, no model
content, and no medical wording**: codes, counts, and ids.

### D3. What M9 does not cover
Concept mappings (M7) and their decisions; the stored bytes against a version's content hash, and the segment text against a re-parse of the
bytes; the typed values of a fact against its words; and whether an extraction is *right* (a quote can be in the document and the fact
still misread it). The report lists the first three as **not covered**. They are candidates for a later milestone, not started.

### D4. How it is run
- **CLI:** `python -m medatlas integrity check [--limit N]` (and `make integrity`). Exit code **0**: every check ran and none found a violation.
  **1**: at least one violation. **2**: the check could not be made, either wholly (the schema is not fully migrated, the database cannot be
  reached) or in part with no violation found.
- **API, read-only and synchronous:** `GET /api/v1/facts/{fact_id}/provenance` and `GET /api/v1/integrity`. The integrity request refuses with
  `503 schema_out_of_date` before it reads any domain table when a migration on disk is not applied; it runs all its queries in one read-only
  `REPEATABLE READ` transaction (so the counts agree with each other) with a statement timeout of 30 seconds that applies to each SQL query, so a query that exceeds it makes its check `not_run:
  timed_out`. **The timeout is per query, not per check or per request (stated 2026-10-23):** a check runs up to three queries (the rows examined, the violations counted, the violations listed), so the total time can
  substantially exceed one interval, and no maximum duration is promised. Both responses are `Cache-Control: private, no-store`.
- **Tests and CI:** through the existing `pytest` run. **No change to `.github/workflows/ci.yml`** and no new run stage.
- **The explorer never returns model input or output.** For each call that was given a segment the fact cites it returns the call's id, attempt,
  outcome, reason codes, token counts, latency, time, and payload state (`retained`, `purged`, or `none`), and the run's prompt by name and
  version. A purged payload changes nothing the explorer shows. It exposes no hash of a call's input or output, no storage path, and no prompt text (it does show the content hash of the document version, which the documents API already returns), and the contract test of M4 was narrowed to allow exactly this record (see below). The quotes and passages it
  returns are document content, as sensitive as the document, as everywhere else.

### D5. Constraint hardening: reported, not done
M9 looks for rules that only code holds and writes **no migration**. If a check shows a gap, the report of M9 gives the evidence, the effect, and
a plan, and the owner decides before any migration is written. A violation found in real data is reported and never repaired by the tool. **Deferred on 2026-10-23:** the hardening is not done and not approved,
and the gaps are accepted as residual risks for the M9 scope on the conditions in *Amendments*.

## Decisions of the project owner (2026-10-22)
The owner approved D1 to D5 as proposed, with these conditions: boundary tests prevent any other dependency (D1); the report shows rows examined
and violations clearly, caps only the listing, never shows medical text or raw model content, and reports "not run" and not "passed" when it
cannot check (D2); concept mappings and the bytes hash stay out and may be noted as future work (D3); the exit codes are as above, the API
exposes no raw model input or output or needless sensitive data, supports a purged payload, and refuses when the schema is not ready, and no
migration or CI change is made without a reason and a further approval (D4); and no migration or constraint change is made in M9 (D5). The
owner also fixed that this ADR stays `Proposed` until M9's final review and the owner's approval, and that nothing is committed before the
owner says so.

## What changed from the plan while M9 was built (each approved or reported)
1. **Twenty-one checks, not twenty.** `references.content_revision` (a typed content row belongs to a revision of its kind) was added beside `references.revision_content`, so that
   an orphaned content row is caught as well as a revision without content.
2. **The M4 contract guard was narrowed, with the owner's approval (2026-10-22).** `tests/api/test_ai_privacy.py` forbade any name containing `invocation`, `payload`, or `prompt_version`
   in the API contract, which would have refused D4's call records. The owner chose to keep the call records and narrow the guard: it still forbids `raw_output`, `captured_input`,
   `prompt_version`, `eval_` and every other name with `payload` or `invocation`, forbids `input_hash`, `output_hash`, `input_ids`, `template`, `output_schema`, and `output_chars` anywhere, and
   allows exactly two names, `payload_state` and `retry_of_invocation_id`, only in `ProvenanceCallResponse`, whose fields it lists. ADR-0003 forbids only the payload table's exposure; DATA-MODEL 3.15
   and ARCHITECTURE section 4 were updated to say so.
3. **`provenance` imports `verification`, and the boundary test that said no module may was narrowed** to name `provenance` as the one reader, in three files (the service, the controller, and the
   types that assemble a fact's view). The controller reuses `verification_controller.history_response`, a public mapper extracted from the history endpoint so the two responses cannot drift.
4. **`ai` gained two read-only functions** (the calls recorded for a run; a prompt version by id), as D1 said; no existing function changed.
5. **The history list and `RevisionSummary` moved to `web/components/fact/`** so that the review workspace and the provenance view share one rendering of a fact's decisions and revisions
   (modules may not import each other); `FactHistory` still fetches, and its behaviour is unchanged.
6. **D5 findings, no schema change (corrected 2026-10-23; the first wording said "run against a real database with the application's own role" and "cannot require").** The database does not tie `ai_invocation.payload_state` to its
   payload row, and ADR-0014 already records that (its Consequences: the agreement is kept by the recorder and the purge). The flag has three values and a payload row is absent, kept, or purged, so there are nine pairs; `state.payload` accepts three (`none` with no row, `retained` with a kept row, `purged` with a purged row)
   and the other six are inconsistent: `retained` or `purged` with no row, `none` with a kept or a purged row, `retained` with a purged row, and `purged` with a kept row. By inspection of the guards of migration 0008 (no later
   migration touches the two tables or the flag), the database accepts all six. A committed M4 test (`test_the_payload_flag_can_only_move_from_retained_to_purged`), written to test the flag's guard and not this rule, inserts a
   `retained` call with no payload row and then moves its flag to `purged`; that it passes shows only that those two statements were accepted from the test role (the first two pairs), and the other four rest on inspection.
   `state.payload` detects all six after they exist and prevents none at write time. For a span that no evidence cites, migrations 0012 to 0017 were read and none requires a citing `evidence_link`; the committed breakage test inserts the span in replica mode,
   so it does not show that an insert by the application's role succeeds. `references.unused_span` detects it after it exists. A temporary probe run during M9 had reported both as accepted by the application's role;
   it was not retained and cannot be reproduced from the repository, so it is not relied on. From reading migrations 0012 to 0017 (not exercised), the database also does not require that a fact's producing run
   succeeded, that revision 1 was written by that run, or that the `supports` evidence was found by that run. It does not require that a call was given the cited segment either; the first wording said this
   cannot be a constraint because a call is recorded in a transaction of its own, which was wrong: the call and its record are committed during the stage's prepare phase and the facts and evidence are written
   afterwards, so a check at evidence insertion is technically feasible. It is not proposed, because `input_ids` is defined as opaque to the `ai` module (reading it as segment ids would encode an
   extraction-specific convention in the database) and a trigger would couple fact persistence to the `ai` module's table; `completeness.evidence_call` stays detection. If the rule that the producing run succeeded is ever
   authorised, it cannot be an insert-time check, because the facts are written before the worker marks the run `succeeded` in the same transaction; it would have to be validated at commit, for example by a
   `DEFERRABLE INITIALLY DEFERRED` constraint trigger, as a proposal for design review. All are listed in DATA-MODEL section 6 with proposals in the M9 report; no migration is written or approved.
7. **A limit the view has, stated.** The provenance page marks the words of a passage by the recorded offsets and does not compare the stored quote with them, so a changed stored quote is found by the
   data-health report, not shown on the fact's page (the per-fact verdict was an alternative not taken).

## Consequences
- Two endpoints, a CLI command, and a module are added; no existing response changes (a fact's JSON is untouched) and the schema is untouched,
  so the development database needs nothing beyond what it needs already. A development database that is not at the last migration is
  **refused** by the checker, so `make integrity` against it exits 2 until the owner migrates it.
- `ai` gains a read of a run's calls and a prompt version by id; `fact`, `document`, `processing`, and `verification` gain nothing.
- The checker scans the whole database: fine at the development scale, to be revisited when M10 brings volume (as with the timeline's cap).
- The explorer answers "which calls were given the segment this quote is in", not "which call produced this fact". It says so.
- A clean report is not a proof of correctness. It shows that what the database and the code promised about links, quotes, and states
  holds in the rows examined, and it names what it did not look at.

## Alternatives considered
- **Put the chain in `fact`.** It would have to import `document`, `processing`, and `ai`, which ARCHITECTURE 3.3 forbids.
- **Integrity views in a migration.** The roadmap allows "integrity views/queries"; a view adds a migration and a second place for SQL to live,
  and nothing needs one. The queries are in one repo and individually inspectable.
- **A run stage `integrity`, asynchronous.** It would need a migration (the stage check) and a worker handler for a read; the scan is quick at
  this scale and the request has a timeout.
- **Including mappings and the bytes hash now.** The roadmap's chain is a fact's; scope is a ceiling.
- **A per-fact integrity verdict inside the explorer.** A second consumer of the checks for no requirement; the data-health report lists the
  facts that fail.
- **A CI step that runs the CLI.** CI already runs `pytest`, which runs the checks over a real extraction; a workflow change needs its own
  approval.

## What would justify revisiting
Volume (M10) that makes a synchronous scan too slow; access control (M19), which decides who may read the explorer and the report; a gap that a
check finds in rules only code holds (D5); and a wish to cover mappings or the stored bytes.

## Amendments

### 2026-10-23: corrections after M9's read-only final review, two limitations stated, and D5 hardening deferred
*Status of this amendment: written on the project owner's instruction of 2026-10-23, which authorised these documentation corrections only. At that time ADR-0022 was `Proposed` and the owner had not accepted it as a whole; the owner accepted it later the same day (see the amendment below), and this amendment is accepted with it.*

1. **Corrections.** *What changed from the plan*, item 6, is rewritten: the D5 findings are stated with the evidence they actually have (inspection of the migrations, one committed M4 test, and a temporary probe that was not retained and is not relied on);
   ADR-0014 is acknowledged as already recording the `payload_state` limitation; the statement that a call's agreement with the evidence "cannot be a constraint" is withdrawn (it is feasible and not proposed, for the reasons given); and the remedy for a producing run
   that did not succeed is stated as a commit-time validation and not an insert-time check. The text of D2 and D4 is corrected to say which timeout applies and to what.
2. **Two limitations are stated.** The provenance explorer reads through several service calls in separate transactions and is not one snapshot (D1). The 30-second statement timeout applies to each SQL query, not to a whole check or request,
   and no maximum duration is promised (D4).
3. **D5 hardening is deferred, and nothing is implemented.** No migration or constraint is written or approved. The gaps are accepted as **residual risks for the current M9 scope**: the payload state against its payload row, a span that no evidence cites, a fact's
   producing run that did not succeed, revision 1 not written by that run, `supports` evidence not found by that run, and a recorded call that was not given the cited segment. The acceptance is **contingent on the existing write paths remaining the only supported
   ones**: the extract stage's commit for facts, revisions, and evidence, and the `ai` recorder and purge for call records and their payloads. **The decision must be revisited before a second fact-writing path is introduced** (and, for the call records, before a second writer
   of call records or payloads). Accepting a residual risk is not a claim that the database enforces the invariant: it does not, and the integrity checks only **detect** a breach after it exists; they prevent none at write time.
4. **Unchanged.** D1 to D4 as approved on 2026-10-22, the 21 checks, the exit codes, and (at that time) the status of this ADR.

### 2026-10-23, later the same day: ADR-0022 accepted
*Status of this amendment: Accepted (2026-10-23).* The owner's decisions, given after the final review of M9:

1. **ADR-0022 is accepted as a whole.** Its text was read against the repository before the status changed: D1 to D5 and the amendment above agree with each other and with the owner's decisions, the D5 findings are stated with the
   evidence they have (including all six inconsistent pairs of the payload state and its payload row, two of which a committed M4 test reaches), and the two limitations (the explorer is not one snapshot; the timeout is per SQL query) are stated.
2. **D5 hardening is deferred.** No migration 0018 is part of M9. Gaps A to D stand as documented residual risks on the conditions of the amendment above; the database does not enforce these invariants, and the checks only detect a breach after it exists.
3. **ADR-0019 stays deferred** (still `Proposed`), and this decision does not migrate the development database (still at migration 0014; migrating it is a separate step for the owner).
4. **What the acceptance does not do.** It does not close M9: at the time of writing the work is committed locally and not pushed, and CI has not run for it. It does not accept anything in ADR-0019 or ADR-0020's D5, and it is not a review of the Thai strings.
