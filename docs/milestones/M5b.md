# M5b: Structured Extraction: Observations, Medications, Temporal Context: milestone report

**Status:** complete and closed, 2026-10-15; pushed, passed by remote CI, and applied to the development database by
2026-10-16 (see *Closure after the push and the migration* at the end). Implemented 2026-10-14 to 2026-10-15. Committed as
`c33e4fc` (`docs: accept ADR-0017 and the ADR-0015 amendment for M5b`) and `08dfd06` (`feat: add observations, medication
statements, and temporal context (M5b)`, 99 files) on top of `e06aba9`, with this status recorded in a third,
documentation-only commit (`e84707d`) and a fourth, test-only commit (`6288c8c`, the fix of the flaky web test described under
Limitations). Sections dated before the push describe the state when they were written; where they say "not pushed" or "not
applied", the last section supersedes them. The plan was approved by the project owner on 2026-10-14 with three decisions (D1 the document
date, D2 per-revision temporal context with its own evidence, D3 closure on replay only); the roadmap records them as
amendments. **ADR-0017 and the amendment to ADR-0015 were accepted on 2026-10-15** at the project owner's instruction, after
being checked against the code and corrected (see *Finalisation of the ADRs and documentation* at the end). Migrations 0013 and
0014 were **applied to the development database on 2026-10-16**; it had been at `0012_fact`, and the append-only rows that a
replay evaluation had written to it (see Verification) are intact. Roadmap entry: [`../ROADMAP.md`](../ROADMAP.md) (M5b).

**Playbook updated:** sections *What MedAtlas is for*, *Upload a document*, *Open a document*, *Add a new version*, *Read a
version*, *Extract facts* (was *Extract conditions*), *Read the facts found* (was *Read the conditions found*), *Reassign a
document*, *Messages and what to do*, *Current limitations*, and *Terms*; the two renamed headings' cross-references are
updated; "Last updated for milestone" is now M5b. The workflows were tried in a real browser against the running application
(below). The interface text the Playbook quotes was checked by script against `web/src/core/i18n/locales/en.json` (287 bold
strings); the ones not found verbatim are example renderings (`Mar 4, 2024`, `2023`, `March 2024`), the TH and EN buttons, the
word *Collected* in an example, and a pre-existing example (`no chest pain`).

## Objective

Extend extraction from conditions to **observations** and **medication statements**, and give them honest **temporal
context**: the time a document gives, kept as the words it uses, resolved by deterministic code against an explicit anchor, and
never defaulted. Conditions, and every fact M5a stored, stay exactly as they were.

## Implemented scope

- **The document date (D1).** `document_version.document_date` and `document_date_precision`, recorded by the uploader when a
  version is inserted (optional; a value and a precision go together; start-of-period rule; not in the future; never inferred;
  a version is immutable, so it cannot be added or changed afterwards). Optional upload fields on `POST /documents` and
  `POST /documents/{d}/versions`; shown on the version list and the version page; the seed manifest records the date each
  fixture document shows.
- **The temporal resolver.** `extraction/service/temporal_resolver.py`: pure, versioned, no clock, no default. A closed English
  grammar (absolute dates, `since`, and relative forms) resolves to the calendar unit the words name, and a relative form only
  against an anchor at least as fine as its unit; everything else is `unresolved` with the words kept (`docs/EXTRACTION.md`
  section 7).
- **The fact module.** Three kinds: `fact_observation` (name, value as written, a numeric only when the text is a plain
  decimal, unit, reference range, flag), `fact_medication_statement` (substance, dose, route, frequency, status and the words
  that state it), and `fact_temporal` (basis, phrase and its own `context` evidence, bounds, precision, anchor, certainty,
  resolver version), per revision. `record_extracted_facts` replaces `record_extracted_conditions`. A condition's identity key
  is unchanged byte for byte; the new kinds' keys include the time expression.
- **The extraction module.** One combined prompt `extract_facts` v1 (the data-handling paragraph, the label paragraph, and the
  seven per-field condition lines are `extract_conditions` v1's, word for word; the opening paragraph, the line that introduces
  the condition fields, the "List each" line, and the reply-format line were reworded to cover three kinds), the
  reply schema with three lists, per-kind validators (every stated text is in its own quote, whole-token checks for values,
  units, flags, doses, and status words; a status needs words; a time is located, checked, and resolved by code), the pipeline,
  the stage (reads the recorded document date as the anchor), and the new component `extract_facts`.
- **The API.** A fact is a union discriminated by `fact_type`; a condition's JSON is unchanged; observations and medication
  statements add their content and a `temporal` object; evidence has a role; the list takes an optional `fact_type`.
- **The web app.** Each kind shown as what it is, a medication statement always with **Not an order**, the time line (four
  situations kept apart, precision respected, doubt shown), the evidence of the time as its own passage, a type filter, the
  document date in the upload forms (shared `PartialDateField`), the version list, and the version page; Thai and English.
- **Evaluation.** Golden set v2 (29 notes: the 14 of v1 unchanged and 15 new), per-kind scoring with time accuracy, an answer
  key checked against the resolver when read, re-keyed recordings (golden and the six demo documents), and the M5a baseline held
  exactly.
- **Docs.** ADR-0017 and the ADR-0015 amendment (written as Proposed, accepted 2026-10-15); `EXTRACTION.md`, `EVALUATION.md`, `DATA-MODEL.md`,
  `ARCHITECTURE.md`, `AI-ARCHITECTURE.md`, `PLAYBOOK.md`, `ROADMAP.md`, `README.md`, the ADR index, and the fixture READMEs.

### Deliberately not built

Verification, correction, or rejection of any fact; terminology and concept mapping; unit conversion or normalisation (M7);
procedure and event facts (M8); relations between facts and temporal relations (M14, M15); inferred facts; rule-based
extractors; temporal context for conditions; time of day; dates in languages or calendars other than English forms; editing a
document date after upload; a recorder for live answers; a regression gate (M17); any write endpoint for facts.

## Architecture impact

`extraction` still imports only `ai`, `document`, `fact`, `processing`, and `platform` (checked by a test): it names the three
date precisions itself and reads the anchor by attribute, instead of importing `subject`, and a test keeps its vocabulary equal
to the subject module's. `fact` still imports only `platform`. `document` gains a dependency on `subject`'s date type (types
only; it already called `subject_service`). No new module, no new dependency (backend or web). Details: ARCHITECTURE sections 3.2
and 4, DATA-MODEL 3.3 and 3.6 to 3.9.

## Database changes (migrations 0013 and 0014, new, forward-only; 0001 to 0012 are untouched)

- **0013 `document_date`:** two nullable columns on `document_version` with checks (both or neither; period start).
- **0014 `fact_observation_medication_temporal`:** `fact_type` admits `observation` and `medication_statement`; the evidence role
  `context` is admitted and the unique key of `evidence_link` gains the role; tables `fact_observation`,
  `fact_medication_statement`, `fact_temporal`; the numeric-is-the-parse check (a plain number must have its numeric: a check
  passes on null, so this is stated explicitly); the status-has-its-words check; the shape check of each temporal basis, period
  edges that agree with the precision, start not after end, an anchor that is present exactly when the basis is relative and
  whose date is the first day of its own precision's period (the database does **not** compare the anchor with the version's
  recorded document date: the extract stage supplies that anchor, and a test covers it); the temporal evidence must be a `context` link of
  the same fact found by the run that created the revision; a `context` link may exist only as a temporal phrase's evidence; the
  deferred completeness check is replaced (typed content of the type, a temporal row for the two new types, a `supports` link);
  all three tables are immutable.
- Verified: apply from empty (twice; the second applies nothing); **applied to a scratch copy of the populated development
  database** (16 subjects, 21 documents, 31 versions, 13 segments, 1 run, 0 facts: counts unchanged; a content hash of the five
  existing tables identical before and after; no version has a date; a second `migrate` applied nothing). The development database
  was read (a dump) for this check and was then at `0012_fact` (a separate replay evaluation later wrote rows to it: see
  Verification). Because it holds no facts, the preservation of existing facts rests on
  `tests/db/test_fact_upgrade.py`, which applies 0001 to 0012, writes M5a-shaped facts, applies 0013 and 0014, and requires every
  row of the fact, revision, condition, span, evidence, and version tables to be identical and readable through the current code.
  The constraints are exercised by `test_document_date_schema.py` and `test_fact_temporal_schema.py` (104 cases).

## API changes

New optional form fields `document_date` and `document_date_precision` on both upload endpoints; versions return `document_date`
(`{value, precision}` or `null`); a version uploaded again with the same bytes returns the existing version and its own date
(the date sent is not applied). New `422 invalid_document_date`. `GET .../facts` takes `fact_type` and returns a union
(`ConditionFactResponse`, `ObservationFactResponse`, `MedicationStatementFactResponse`) discriminated by `fact_type`; evidence
`role` may be `context`; `GET /facts/{id}` likewise. A condition's JSON keeps exactly its M5a members (pinned by a test).
`openapi/openapi.json` and `web/src/core/api/schema.d.ts` were regenerated; the contract test and `check:api` pass.

## AI changes

Prompt `extract_facts` v1 (the model supplies words, never a date or an offset; instructions say a medication statement is not
an order and that nothing is calculated, converted, or inferred; an unstated status is `null`; a time is `null` when the note
gives none). Validation adds the per-kind codes listed in `EXTRACTION.md` section 1. The model call, provider, retry, and
recording rules are those of M4 and M5a. **No live model was run** (D3).

## Tests

Backend: 1,126 before, **1,595 passed, 2 deselected** (the two opt-in live tests, not run) now. New files: the pinned condition
keys; the temporal resolver (167, including shape invariants over a corpus and a source scan for any clock); the document date
(unit, schema, API, fixtures); the fact schema for the new tables and time (104); the typed fact service (distinct facts for the
same value under two dates, corroboration adds no time, all-or-nothing); the upgrade over M5a data; the validators for all
three kinds and the time (77 with the conditions); the stage through the real worker (stored kinds, the recorded date as the
only anchor, nothing defaulted, an M5a version re-extracted, an old queued run failing cleanly); the typed facts API (shapes,
the unchanged condition JSON, filter and cursor, the contract, privacy); the golden evaluation (per-kind scoring rules, a key
that is checked, the pinned v2 numbers, **the M5a conditions held to M5a's numbers**, and a check that the 14 notes and their
condition answers are v1's). Web: 249 before, **303 passed** now (the time line in every situation, the observation and
medication displays and Thai, the filter and its paging against a fake server that honours the type, the document date in both
forms and the version list and viewer, and axe on each).

## Verification

**Gate run, 2026-10-14 (about 23:59 local time, UTC+7), on the final code:** `make check` (backend ruff check, ruff format
--check, mypy, pytest; web biome, tsc, vitest, build; OpenAPI drift check). The saved log (`make-check.log`, kept in the
session's scratchpad, not in the repository) shows `All checks passed!`, `231 files already formatted`, mypy `no issues found
in 226 source files`, backend `1595 passed, 2 deselected in 102.77s`, web `26 files, 303 tests passed`, a built bundle, and
the OpenAPI drift check ending without an error. **The log does not record the exit status.** This report had dated the run
2026-10-15; the log's own start time (`23:59:42`) and file time place it on 2026-10-14. Live-provider tests were not run.

Two further `make check` runs were saved on 2026-10-15: at 00:21 (`make-check-review.log`: backend `1595 passed in 88.50s`,
web **1 failed, 302 passed**, exit 2: see the web test failure under Limitations) and at 00:25 (`make-check-review2.log`:
backend `1595 passed in 120.80s`, web `26 files, 303 tests passed`, ending as the first). No file of the working tree outside
`docs/` was modified after 2026-10-14 23:57 (checked by file times on 2026-10-15), so all three runs tested the code as it is
now. They are evidence about that code, not a re-run: the re-run after the finalisation is recorded at the end of this report.

Other checks, 2026-10-14 to 2026-10-15:

- **Mutation spot-checks** (each file restored from a backup afterwards; the full relevant test files then passed). Backend: the
  time expression left out of an observation's identity; a value found anywhere in the quote instead of as a whole token; a
  status accepted without words; a time that is not in the note dropped instead of rejecting the proposal; an anchor too coarse
  for its unit accepted; a corroborating run storing a time; a condition's key gaining a field; the fact list inner-joining
  conditions; and in `0014` (temporarily, on a migration that is not applied anywhere but test databases, restored) a plain
  number with no numeric, the shape check of a time, the run rule for a time's evidence, and the required time row. **Every one
  made a test fail.** One mutation (a made-up anchor for a relative time) first appeared not to be caught, because the resolver
  guards a missing anchor in two places; mutating both made 17 tests fail. Web: the *Not an order* notice removed, the type
  filter not sent, a year shown as a made-up day, an unresolved time shown as not stated, a time's evidence counted as a place
  the fact was found, a date carried over to the next upload, a precision without a date accepted: **every one failed a test.**
- **Real processes on scratch databases** (created and dropped by me; the API, worker, and Vite dev server started and stopped by
  me; **these runs did not use the development database**; the replay evaluation below did): all 14 migrations from empty and
  the seed; the six documents parsed and extracted through the worker with the default recordings. The scratch database then
  held 68 facts, 39 times, 28 `context` links, and 12 dated versions (the scratch database was dropped, so these counts cannot
  be re-read). **The saved API and worker logs** (`run/api.log` 756 lines and `run/worker.log` 32 lines, 788 together; the
  Vite log has 6 more) **were re-scanned on 2026-10-15**: every line is JSON, all 788 are `INFO` (no warning or error), there
  are 15 distinct messages (mostly `request completed`), the fields are identifiers, counts, durations, and codes, and the only
  words of five letters or more that they share with the six fixture documents are 11 generic ones (`count`, `document`,
  `documents`, `reason`, `recorded`, `service`, `started`, `stopped`, `subjects`, `version`, `versions`). The earlier report's
  figure of 783 lines could not be reproduced and is withdrawn.
- **The replay evaluation wrote to the development database.** `make eval-extraction` (the offline replay provider, default
  recordings, golden set v2) was run against the development database on 2026-10-15 at about 00:03 local time. The evaluation
  records every model call, so it added **append-only rows**: **1 `prompt_version`** (`extract_facts` v1, content hash
  `9191bfc8ff16…`, the same hash the current code computes), **30 `ai_invocation`** (provider `replay`, model
  `recorded-model-1`, none tied to a processing run; 22 `ok`, 7 `domain_invalid`, 1 `unparseable`: 29 notes plus the one
  retry), **30 `ai_invocation_payload`**, and **7 `ai_invocation_rejection`** (the seven rejected proposals of the evaluation
  report below). **The development database remains at migration `0012_fact`.** Checked read-only on 2026-10-15 by comparing
  every table with the dump taken on 2026-10-14 at 23:45 (before the evaluation): exactly those four tables differ; subjects
  (16), documents (21), assignments (23), versions (31), segments (13), the one processing run (a parse run of 2026-10-13), the
  app user, the synthetic batch, and all fact, evidence, span, and evaluation tables are identical, and there are **no facts**.
  No document, subject, processing run, or fact was changed. The earlier statements that the development database "was not
  used" and "was only read" were wrong for the evaluation and are corrected here. The rows are not removed (they are an
  append-only record of replay calls, and removing them was not done).
- **Real browser** (Chromium through Playwright, 1280 px and 375 px, light and dark, English and Thai, a script that prints each check and
  exits non-zero on any failure): the recorded dates on the version list and page; 14 observations of the laboratory report with two creatinines
  as two facts, each with its own collection date, units and ranges as written, and the time's passage opened with its words
  marked; the discharge summary with all three kinds, *Not an order.* on every medication statement, statuses shown with their
  words, a listed medicine with no status shown as such, event-relative times kept as words; the referral letter's *last month*,
  *yesterday*, and *last week* worked out from its recorded date and naming it; *in August* kept as words; the filter by mouse and
  keyboard; an upload with and without a date, a new version with a month date, the same bytes with another date (not applied,
  and it says so), and an incomplete date refused in the form; Thai; **axe including colour contrast clean** on the facts pages
  (English, Thai, dark mode) and the upload form; no sideways scroll on the facts page at 375 px; the date fields fit at 375 px;
  **no console errors or warnings**. I looked at screenshots of the laboratory report with the source open and of the phone
  layout. The first run of the script had 13 failures that were my script's own mistakes (counts that included the filter
  buttons, reading the page before it loaded, a lazy locator), fixed and re-run clean.
- **Scope audit:** no table, column, enum value, endpoint, module, route, or dependency of a later milestone (three tables, all
  used; two enum values added, both used; one new role, used only for a temporal phrase; one optional query parameter); no
  existing migration edited; a scan of 101 changed and new files found no control or invisible characters.

### Evaluation report (`make eval-extraction`, replay, golden set v2)

29 notes; 96 proposals, quote-found rate 0.958, fabricated-citation rate 0.031; rejected `dose_not_in_quote` 1,
`quote_ambiguous` 1, `quote_not_found` 1, `status_incomplete` 1, `time_quote_not_found` 1, `unknown_segment` 1,
`value_not_in_quote` 1; one note needed a retry. Conditions 37 expected, 37 accepted, 35 matched. Observations: expected 41,
accepted 38, matched 38; precision 1.000, recall 0.927; assertion accuracy 1.000; content accuracy 0.974; time accuracy 0.947.
Medication statements: expected 15, accepted 14, matched 13; precision 0.929, recall 0.867; content accuracy 0.923; time accuracy
1.000. **The M5a conditions, over the 14 notes of v1, score exactly M5a's report** (36, 36, 34; precision and recall 0.944;
assertion accuracy 0.912). **These come from answers a person wrote (some deliberately wrong). They measure the validation,
resolution, and scoring code, not any model.**

## Acceptance criteria

1. Existing condition facts, evidence, and keys unchanged by the migration: **met** (upgrade test; scratch copy of the
   development database, which holds no facts, so the fact part rests on the upgrade test).
2. Condition keys byte-identical to M5a: **met** (five literal hashes captured from the unchanged code first).
3. Re-extracting an M5a version adds no duplicate conditions and adds the new kinds; the old run stays: **met**.
4. The M5a conditions score M5a's numbers through the new pipeline: **met**, with the carry-over of the answers also tested.
5. The database rejects incomplete or inconsistent facts and times; `verified` is still impossible: **met** (104 cases and the
   mutation checks).
6. The resolver never defaults, keeps unknown unknown, and never claims more precision than the words: **met**.
7. Fabricated segment, quote, or time, a value or unit or dose not in its quote, an unsupported status, and an injected order are
   handled per proposal: **met for fabrication and unsupported statements. Partly met for injection**, as in M5a: a model that
   obeys an order by quoting the order's own words yields an unverified fact citing those words (counted by the golden set,
   `forbidden accepted 1` for conditions and for medicines). Only human verification (M6) addresses it.
8. Golden v2 covers units, conflicting and repeated values, medication status wording, relative and unanchored dates, and
   injection, with pinned numbers: **met**.
9. The contract is regenerated without drift, a condition's JSON is unchanged, every fact has origin, state, and certainty:
   **met**.
10. The interface shows all three kinds with every state, in Thai and English, accessibly, and was run in a real browser:
    **met**. The new Thai wording is mine and unreviewed. At 375 px the upload form scrolls sideways by 19 px: **a pre-existing M2
    problem, not caused by M5b** (below).
11. Playbook, docs, and the ADRs written: **met**. The two ADRs were written as Proposed; they were accepted on 2026-10-15
    after being checked and corrected (see *Finalisation of the ADRs and documentation* at the end of this report).
12. `make check` passes and the scope audit is clean: **met**.

## Decisions made by the owner (2026-10-14)

D1: an optional document date with precision, recorded on `document_version`. D2: temporal context per revision in
`fact_temporal`, with independent temporal evidence and resolver metadata (conditions get none). D3: closure on replay only; no
live provider and no key. Their effects are recorded in the roadmap's change log.

## Routine decisions I made (recorded, not asked)

One combined prompt and component named `extract_facts`; a time that the note does not contain rejects the whole proposal;
a relative time resolves to the calendar unit containing the shifted date (a week is Monday to Sunday); time of day is dropped;
a blank optional value is the same as none; a hedged expression ("about") lowers a stated certainty and never raises one;
a status needs the words that state it (`status_text`); the API returns a numeric as exact decimal text; the type filter is
server-side so paging counts only that kind; an upload of bytes a version already has returns that version and its date
unchanged; `extraction` and `fact` keep their own precision type instead of importing `subject`; the document-date input is a
shared component used by the two upload forms, and `CreateSubjectForm` was left alone; `document_has_derived_data` now says
"facts", not "conditions", in both languages (a wording change the Playbook records).

## Limitations

- Everything above about replay: **no real model has run on the combined prompt**, and the Anthropic adapter has still never run
  against the real service. The scores say nothing about how well a model reads notes.
- Validation proves where the words are, not that the model understood them: a wrong status that has words, a time attached to
  the wrong result (for example the *Reported* date instead of the *Collected* date), a wrong attribute, a non-fact listed as
  one, and an obeyed injected order pass.
- A time stated in a different input group than its result (groups are 6,000 characters) rejects the whole proposal.
- A document date can be recorded only at upload and never corrected; there is no way to add one to an existing version, and the
  dev database's six seeded versions have none (a version is immutable).
- A fact's time is its first reading; a corroborating run or a later resolver never changes it. Conditions have no time, and
  the conditions M5a stored never gain one.
- The resolver reads only the English forms listed; a Thai date, an ambiguous numeric date, a season, a month with no year, and
  another event are `unresolved` with the words kept.
- Identity is per document version and, for the new kinds, per time words: nothing merges facts across documents or visits.
- The Thai strings I added are unreviewed.
- Pre-existing, found while checking and **not touched** (out of scope): at 375 px the existing `<input type="file">` of the upload
  form (M2, `UploadFileField`) is 353 px wide inside a 293 px form and makes the page 19 px wider than the screen; hiding it
  removes the overflow, hiding the date fields does not.
- **One web test failed intermittently. It was not diagnosed when this report was written; it was diagnosed and fixed
  afterwards (`6288c8c`, see the last section).** In the saved run of 2026-10-15 00:21 (`make-check-review.log`),
  `VersionViewer.test.tsx` > "shows an error with retry when the text cannot be loaded, and recovers" failed at its
  one-second wait (`web: 1 failed, 302 passed`; the backend tests had just run). The saved logs then show **eight passing
  web runs of the current tree** (four saved `vitest` results, three runs of the web part of `make check`, and one full
  `make check`) and **four passing runs of the M5a tree** at `HEAD` (249 tests), all within the next few minutes; the failure
  did not recur in any of them. At that point it was not diagnosed and not fixed. The same test is recorded in the M4 report as
  intermittently flaky under load (about 2 failures in 17 full runs, a pre-existing M3 test). The failing test itself is
  unchanged by M5b, but `VersionViewer.tsx` gained one caption line (the document date) and `VersionViewer.test.tsx` gained two
  tests, so this report could not show that the failure is the one M4 saw or that M5b had no effect on its timing. (The later
  diagnosis found a cause in the test file's own isolation that was already there: see the last section.)

## Technical debt and deferred work

No recorder for live answers (recordings must be re-keyed when the prompt changes; the procedure is in `EVALUATION.md`); the
golden set is small; no regression gate (M17); `CreateSubjectForm` could adopt the shared `PartialDateField`; per-run history of
rejected proposals is only in SQL. **Deferred:** the live evaluation and the live adapter check; condition onset and a time for
conditions; time of day; other languages and calendars; correcting or adding a document date; a time anchored to another event
(M15); unit normalisation (M7); verification and correction of a time (M6).

## Decisions awaiting the project owner

1. ~~Accept, amend, or reject ADR-0017 and the amendment of ADR-0015.~~ **Resolved 2026-10-15:** both are Accepted.
2. ~~Apply migrations 0013 and 0014 to the development database.~~ **Done 2026-10-16**, after a backup (see the last section).
3. ~~Whether to commit, and whether to push.~~ **Done:** committed 2026-10-15 (`c33e4fc`, `08dfd06`, `e84707d`, then `6288c8c`)
   and pushed the same day; remote CI passed (see the last section).
4. **Follow-up, not a blocker for M5b:** whether to fix the pre-existing 19 px overflow of the upload form's file input at 375 px
   (M2, `UploadFileField`).
5. **Follow-up, not a blocker for M5b:** whether to relabel **As the document says:** on the facts page (see *Observation for the
   owner* under *Finalisation of the ADRs and documentation*). It is a user-facing wording change.

## Next milestone

M6 (human verification) has not been started. Its prerequisite, the acceptance of ADR-0017 and the ADR-0015 amendment, is met.
M6 will need a new forward migration to store a corrected time, because M5b's constraints assume one time per fact, from the
extraction run (ADR-0017, *Deferred: corrected times*). Run the live evaluation first if a real model is wanted.

## Finalisation of the ADRs and documentation (2026-10-15)

A documentation-and-verification pass on the uncommitted M5b tree, at the project owner's instruction. It changed no behaviour:
the only code files touched are the module docstring of `extraction/service/prompt.py` and the docstring of one test in
`tests/unit/test_extraction_prompt.py`. The starting state was `main` at `e06aba9` with 102 changed or new files (74 modified,
28 new), nothing staged; it is the state this report describes.

**ADRs.** ADR-0017 and the ADR-0015 amendment are **Accepted (2026-10-15)**, on the owner's instruction to accept them if their
text matched the implementation. They were checked against the resolver, the validator, `proposal_key.py`, migrations 0013 and
0014, and the generated OpenAPI contract:

- The five literal condition identity hashes were recomputed with the M5a `proposal_key.py` taken from `HEAD`: all five equal the
  pinned literals and the current code's output. `proposal_key` and `normalise` are unchanged.
- ADR-0017 was corrected before acceptance (the list is at its end): no `from` prefix; time of day dropped only after a full-day
  date; certainty only lowered; the phrase is the model's wording checked against its quote after normalisation, distinct from the
  exact evidence quote; the unchanged condition schema separated from the wider generated-contract change (`FactResponse`
  renamed `ConditionFactResponse`, a `oneOf` union, evidence `role` now `supports | context`); the split between what the
  database and what application code enforce; and **corrected times deferred to M6** with the constraints a new migration must
  revisit (revision-number and creation rules, `UNIQUE (phrase_evidence_id)`, the phrase-evidence/run trigger, the extract-run
  requirement on evidence links, the `basis` vocabulary). No M6 mechanism is decided.
- The amendment of ADR-0015 was made more exact in three places (the time expression, the medication envelope's `status`,
  "same quote"). Its decision is unchanged.

**Other corrections:** this report (the "word for word" claim, the gate date, the anchor wording, the log-line count, the
flaky-test account, the development-database disclosure, the status of the ADRs); `docs/EXTRACTION.md` (the same prompt claim, the
grammar notes, the certainty rule); `docs/DATA-MODEL.md` (statuses, the certainty rule, what the database does not check, the
M6 deferral); `docs/ROADMAP.md` (statuses, a change-log row, the open-decisions block); `docs/adr/README.md`; and the status
mentions in `README.md`, `docs/ARCHITECTURE.md`, and `docs/AI-ARCHITECTURE.md`.

**Checks run in this session, and their results**
- `pytest` on the pinned condition keys, the prompt, the resolver, the validators, and the document date: **273 passed**.
- The prompt template, the output-model schema, and their combined content hash (`9191bfc8ff16…`) were computed from the code
  before and after the docstring edit and are **identical to each other and to the hash stored in the development database**;
  the code outside the module docstring is identical (compared as a syntax tree). No prompt input changed.
- `make check`, **first run: exit 2.** `ruff check` reported `E501` (103 > 100 characters) on the docstring I had just written in
  `test_extraction_prompt.py`. A deterministic lint error from this pass, fixed by reflowing the docstring; not an intermittent failure.
- `make check`, **second run, 17:11 to 17:13 (UTC+7): exit 0.** `All checks passed!`, `231 files already formatted`, mypy `no
  issues found in 226 source files`, backend `1595 passed, 2 deselected in 96.64s`, web `26 files, 303 tests passed`, the web
  build, and the OpenAPI drift check (`openapi-typescript … --check`) ended without an error. The two deselected tests are the
  opt-in live-provider tests, which were **not run**. One full run, as asked; no web test failed in it.
- The development database was only read, in sessions forced to read-only. After the `make check` runs, all 21 application tables
  were identical to a snapshot taken before them, and the database is at `0012_fact`.

**Not re-verified here.** The mutation spot-checks, the real-browser run, the scratch-database run and its counts (68 facts,
39 times, 28 `context` links, 12 dated versions), and the Playwright accessibility results are the earlier session's record. They
were not repeated; the scratch databases no longer exist.

**Not done, by instruction.** No migration was applied (0013 and 0014 are not in the development database), no row or database
was removed or rebuilt, nothing was staged, committed, or pushed, the 19 px upload-form overflow was not touched, M6 was not
started, and no live-provider test was run.

**Observation for the owner (not changed).** The facts page labels the model's `phrase` as **As the document says:** and, for an
unresolved time, **The document says “…”**. The phrase is the model's wording checked against the quote, so it can differ from
the source in letter case; the source's exact words are the time's own passage shown beside it. Whether to relabel it is a
user-facing change and belongs to a later pass.

**Playbook:** Playbook reviewed; no user-facing changes in this finalisation. (The milestone's own Playbook update is recorded
at the top of this report; the Playbook states nothing that these corrections change.)

## Closure of the committed tree (2026-10-15)

**Commits** (local, on `main`, not pushed): `c33e4fc` (ADR-0017 and the ADR-0015 amendment, 3 files), `08dfd06` (the
implementation, migrations, tests, fixtures, contract, web app, and documentation, 99 files), on top of `e06aba9`; and the
documentation-only commit that records this status. No migration was applied and no row was removed.

**Checked before committing.** All 102 files: no junk or ignored files, no secret or personal-data patterns, no control or
invisible characters, no whitespace errors, and no debugging leftovers or skipped tests in the added lines. Migrations 0001 to
0012 are byte-identical to `HEAD`; only 0013 and 0014 were added; no dependency, lock, CI, or build file changed (`uv lock
--check` passes). The prompt template, the output-model schema, and their content hash (`9191bfc8ff16…`) are identical to the
baseline and to the version stored in the development database, and the five pinned condition-key tests pass. The staged set
for each commit was compared with the inspected file list.

**The local equivalent of CI, on the committed tree** (`HEAD` `08dfd06`, working tree clean, 17:32 to 17:34 UTC+7):
- Backend, as CI's backend job runs it: `ruff check` and `ruff format --check` clean (231 files), mypy `no issues found in 226
  source files`, pytest `1595 passed, 2 deselected in 94.95s`.
- Web, in the same `make check` run: **1 failed, 302 passed, and `make check` exited 2.** The failure is the test described under
  Limitations (`VersionViewer.test.tsx`, "shows an error with retry when the text cannot be loaded, and recovers"): at its
  one-second wait the page showed "The version could not be loaded" instead of "The text could not be loaded". It occurred right
  after the 95-second backend run, as it did on 2026-10-15 at 00:21.
- Web, as CI's web job runs it (a separate job from the backend): `pnpm lint`, `typecheck`, `test`, `build`, and `check:api` all
  passed, **exit 0, 303 tests passed**; five further runs of `pnpm test` each passed 303. These were run once the failure was seen,
  to find out whether it repeats on its own; they do not remove it.
- Counting every full `make check` run saved or made for this code (2026-10-14 23:59 pass; 2026-10-15 00:21 **fail**; 00:25 pass;
  17:13 pass; 17:34 **fail**), 2 of 5 failed, both in this one test and both right after the backend tests. The M4 report records
  about 2 failures in 17 runs for the same test. The sample is too small to say whether M5b made it more likely. It was not
  diagnosed and not fixed (out of scope), and CI could fail on it.
- **Remote CI has not run**: nothing was pushed, so no GitHub Actions result exists or is claimed.

The development database was read again after these runs: all 21 tables are identical to the snapshot taken before them, it is at
`0012_fact`, and the replay-evaluation rows (1 `prompt_version`, 30 `ai_invocation`, 30 payload, 7 rejection) are still there.

**Still open for the owner:** whether to push; applying migrations 0013 and 0014 to the development database; the 19 px upload-form
overflow; and a small wording decision in the interface: the facts page labels the model's `phrase` as **As the document says:**
(and **The document says “…”** for an unresolved time), although the phrase is the model's wording checked against the quote and
can differ from the source in letter case. It was left unchanged so that this commit sequence does not widen the diff.

## Closure after the push and the migration (2026-10-16)

This section records what happened after the sections above, and supersedes their "not pushed", "remote CI has not run", and
"not applied" statements. It changed no code, test, migration, or database row.

**Commits, pushed.** `main` and `origin/main` are both at `6288c8c`: `c33e4fc`, `08dfd06`, `e84707d`, `6288c8c`, on top of
`e06aba9`. They were pushed on 2026-10-15 at about 21:56 (UTC+7) as a normal fast-forward, after a fetch showed the remote still
at `e06aba9`.

**Remote CI.** GitHub Actions run 38755861831 (workflow `CI`, a push to `main`, commit `6288c8c`), 2026-10-15 from 21:56 to
21:59 (UTC+7): **both jobs succeeded.** `backend`: `ruff check`, `ruff format --check`, mypy, and pytest, `1595 passed, 2
deselected in 120.15s`, on a fresh PostgreSQL 18 service (all 14 migrations from empty). `web`: lint, typecheck, test (26 files,
303 tests passed), build, and `check:api`. The two deselected tests are the opt-in live-provider tests: `addopts` is `-m 'not
live'`, and `pytest --collect-only -m live` lists exactly two, in `tests/live/test_anthropic_live.py` (1,597 collected, 1,595
selected). They were not run. This is one green run; on its own it cannot show that an intermittent failure is gone.

**The flaky web test: cause and fix (`6288c8c`).** The failing screen, "The version could not be loaded", was the version request
reaching the real network (`TypeError: fetch failed … getaddrinfo ENOTFOUND api.test`) instead of the mock server. Cause: the
test "shows a loading state while the text arrives" used a handler that never answers. When it ended, its request was aborted,
which destroyed a pooled socket; the next connection was passed on to the real network by the mock library (`@mswjs/interceptors`
0.45.6, through `msw` 3.0.0), a real DNS lookup of `api.test` failed about 27 ms later, and that error reached a pooled
connection already assigned to a later test's version request. It is a test-isolation problem, not a defect in the application.
Fix: that test now holds its text request, asserts the loading state, releases the request, and asserts the text, so no request is
left in flight (`VersionViewer.test.tsx` only: 18 insertions, 3 deletions; the test is renamed "shows a loading state while the
text arrives, then the text"). Evidence: before the fix, 6 of 6 instrumented runs of the file showed one aborted request and one
pass-through socket, and about 4 of 38 full `make check`-ordered runs failed; a stand-alone reproduction let a stale error escape in
29 of about 1,800 trials when an abort was followed by a failing lookup (none without the abort, or with a fast lookup). After the
fix, 6 of 6 instrumented runs showed none of these, and 25 of 25 full `make check` runs exited 0 (1,595 backend and 303 web
tests each). At a failure rate near 10%, 25 passes in a row would happen by chance about 6% of the time: persuasive, not proof.
**Not changed:** five other web tests use a handler that never answers, so a request is still in flight when they end
(`HealthPanel`, `UploadDocumentForm`, `SubjectList`, `DocumentList`, and `VersionFacts`). They carry the same latent risk; none
has failed, and extending the fix was not asked for. Whether the mock library already has a report of the pass-through behaviour
was not checked.

**Migrations 0013 and 0014 applied to the development database, 2026-10-16.** Checked read-only first: the cluster is the
project-local one (database `medatlas`, role `medatlas`, `127.0.0.1:54329`; its server process and data directory match
`scripts/db.sh`), the ledger ended at `0012_fact` with exactly these two pending, no worker or API was running, and the one
processing run had succeeded. A schema-only dump of the database differed from a database built from scratch by migrations 0001 to
0014 only by the objects of 0013 and 0014 and the four lines of 0012 that 0014 replaces on purpose. **Backup:**
`.local/backups/medatlas-pre-0013-20261016-005242.dump` (git-ignored; custom format; 118,400 bytes); `pg_dump` exited 0 and
`pg_restore --list` read the archive (198 entries). **A restore was not tested.** `make migrate` then printed `applied 2
migration(s): 0013_document_date, 0014_fact_observation_medication_temporal` (2026-10-16 about 00:52, UTC+7). Checked afterwards,
read-only: the ledger has 14 migrations and ends at `0014_fact_observation_medication_temporal`; the protected counts are
unchanged (`prompt_version` 1, `ai_invocation` 30, `ai_invocation_payload` 30, `ai_invocation_rejection` 7, `document_version`
31, `document` 21, `subject` 16, `segment` 13, `processing_run` 1, `fact` 0); `fact_observation`, `fact_medication_statement`,
and `fact_temporal` exist and are empty; no version has a document date (0 of 31); the schema is now identical to the
from-scratch one; and a second `make migrate` applied nothing (`applied 0 migration(s): none pending`).

**API smoke test (2026-10-16, about 01:22 UTC+7),** with only the API running (`make api`; no worker, no web server): `GET
/api/v1/health` returned 200 with `status` `ok` and the `database` and `migrations` checks `ok`; `GET /api/v1/documents` returned
200 with all 21 documents on one page and `document_date` `null` on every latest version. Before the migration the same
endpoints returned 503 (`migrations` failed) and 500 (the `document_date` column did not exist). The web app and the worker were
not run in this check, so the Playbook's workflows were not walked again against the migrated database, and no extraction was
run (it would write to the database).

**Follow-ups, none a blocker for M5b.** (1) The pre-existing 19 px sideways overflow of the upload form's file input at 375 px
(M2). (2) The wording of **As the document says:** for the model's `phrase` on the facts page (a user-facing change, left as it
is). (3) The five web tests above that leave a request in flight. Still deferred, as before: the live-model evaluation and the live
check of the Anthropic adapter, which have never run.

**Playbook:** Playbook reviewed; no user-facing changes in this closure. It states nothing that the push, the CI run, or the
migration changes, and it was read, not walked through in a browser.

**Not done in the closure pass that wrote this section, by instruction.** No code, test, migration, or documentation outside this
report and the roadmap was changed; no commit or push was made; no service was started or stopped; no migration, replay, or seed
command was run; M6 was not started.
