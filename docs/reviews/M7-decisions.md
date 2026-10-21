# M7 after closure: ADR-0020, repository assets, and the decisions that remain

**Written 2026-10-21 for the project owner, after M7 was closed, and updated the same day by the audit's finalization.** M7 is not reopened by
this review and M8 is not started. Nothing was committed or pushed while the review was written; its files were committed afterwards, in four local commits (`git log` lists them), and not pushed by that step. **The owner decided on 2026-10-21 to accept ADR-0020 for D1 to D4 only; D5 is
not accepted and stays `Proposed`. This document's recommendations on the rest are the owner's to decide.** The other artifacts of this review:

| Artifact | For |
|---|---|
| [`M7-ucum-licence.md`](M7-ucum-licence.md) | The UCUM licence, version, provenance of the 52 codes, and the questions that could be put to the Licensor or an adviser |
| [`M7-thai-copy.md`](M7-thai-copy.md) | A native Thai speaker: the 163 strings M7 added, with the ones that matter most marked |
| [`../runbooks/dev-db-m7-migration.md`](../runbooks/dev-db-m7-migration.md) | Whoever migrates the development database, once the owner authorizes it |

## 1. State of the repository and of the evidence (checked today)

| Item | Result |
|---|---|
| Branch, HEAD | `main`, `472577b794ddf53b8f186a6d2217961f72171fe1` |
| `origin/main` | The same commit (`git ls-remote origin refs/heads/main`) |
| Working tree at the start | Clean (0 entries) |
| M7 commits | `f16c218`, `e831c3f`, `344f318`, `d54a1a7`, `472577b` (on top of `778fd65`) |
| CI | `gh run list`: run 39544305127 on `d54a1a7` and run 39544979139 on `472577b`, both `completed` with conclusion `success`. The second run's result is not recorded in `docs/milestones/M7.md` (a commit cannot record its own CI); it is recorded here |
| ADR-0020 | Was `Proposed` when checked; **after the owner's decision of 2026-10-21 it is accepted for D1 to D4 only, D5 not accepted** (the ADR and its index say so) |
| At the start of the finalization | Same HEAD and `origin/main`; 6 modified files and 4 untracked files (the previous audit's work), none staged; kept as they were and built on |

## 2. ADR-0020: the recommendation, and what the owner decided

**Decided (2026-10-21): accepted for D1 to D4 only; D5 and its UCUM questions kept separate.** The recommendation below was to accept the design and carry D5 as an open condition. **The owner's decision is narrower than that recommendation:** D1 to D4, including only the mechanisms and consequences necessary to implement them. Applying that criterion again before anything was committed narrowed the list this memo first gave (the run identity, the validation around the model call, the privacy protections, and what D1 to D4 need of the schema): what is accepted is what D1 and D2 need of the schema, the wordings digest in a run's identity, that a unit is matched by rules and never reaches a model with the one check of a reply that discards a pair not in the list shown, and read-time conversion. The privacy protections, the terminology digest and the refusal messages, and the other checks of a reply are built and kept but are not accepted (that a run whose identity no longer holds is refused is ADR-0013's accepted rule, not a decision of ADR-0020) (the privacy rules are still required by ADR-0016, the security baseline, and AGENTS.md). The terminology content and loader, the order of the review queue, and the golden evaluation are not accepted and stay `Proposed`. The ADR records it (*Scope of the acceptance*), with the borderline readings it had to make.

### What was checked against the shipped implementation

| The ADR says | Evidence found today |
|---|---|
| A model sees at most 300 concepts (else the run fails `limit_exceeded`) and at most 40 wordings per call | `MAX_CATALOG_CONCEPTS = 300`, `MAX_WORDINGS_PER_CALL = 40` in `extraction/type/normalization.py`; tests in `test_normalize_stage.py` |
| A model is never asked about a unit, and its reply has no place for one (D3) | `AI_DOMAINS` excludes `unit`; the four tests of `tests/unit/test_model_scope.py` (domains, reply shape, prompt, recordings) |
| The review queue lists what a model suggested first, then a synonym, then the concept's own words | `CASE ... 'ai_suggested' THEN 0 WHEN 'rule' THEN 1 ELSE 2` in `terminology_repo.py` |
| One mapping per `(fact, revision, field)`, even if rejected (D1's limitation); the reference tables are immutable; a mapping cannot be "corrected" | `concept_mapping_one_per_field`, the three `*_immutable` triggers, and `CHECK (concept_mapping_id IS NULL OR decision <> 'correct')` in `0016_terminology.sql` |
| The sample has 47 concepts (21, 17, 9) and the UCUM file 52 units, each either converted or listed as not converted | Counted from the fixtures; `test_every_unit_of_the_shipped_file_has_been_decided`; 36 converted and 16 not converted |
| A run's identity carries a digest of the terminology and of the wordings it would read; a run queued before either changed fails `component_unavailable` | `normalize_stage.py` (the `prepare` check) and the tests `test_a_request_queued_before_a_correction_is_not_done_under_the_old_label` and `test_a_run_queued_before_terminology_changed_is_not_done_under_its_old_label` |
| A converted number is computed on reading, never stored, and absent for a rejected unit mapping (D4) | `mapping_service._quantity` returns `None` for a rejected mapping; `unit_conversion.to_canonical`; the oracle test derives each of the 36 factors again |
| Migration 0016 upgrades a populated 0015 database | `tests/db/test_terminology_upgrade.py`; the rehearsal on a restored copy (recorded in the M7 report), and the runbook's rehearsal today |

**Not re-verified in this review:** the browser walkthrough (not repeated), the full test run (see section 7), and everything in the ADR about
what a *live* model would do (no live model has been run; the ADR says so).

### Recommendation

**Accept the design of ADR-0020 (the schema, how a wording is matched, the limit on what a model may do, units computed on reading, how a
mapping is reviewed, what asking again means), and record D5 as an open condition rather than a settled question.** Reasons: D1 to D4 describe
what is built and what the owner decided; the implementation matches the text wherever it was checked; the one place the text and the
code drifted apart (the run's identity) was corrected in the code and recorded in the ADR. What is *not* settled is the UCUM licence, and that
is a fact about a third party, not a flaw in the design.

**Do not read acceptance as clearing the UCUM file.** Acceptance would not make the file shareable; it would record that the owner agrees the
design and knowingly carries the licence question.

### What the audit did to the ADR text before the owner's decision

The three wording issues this memo listed first were editorial, so they were done in the audit, while the ADR was `Proposed`; no decision in it
changed. (The section they added was then turned into the record of the owner's decision: *Scope of the acceptance*.)

| Issue | State |
|---|---|
| 1. Say what an acceptance covers | **Done.** A new section, written then as *Scope of an acceptance*, said an acceptance would cover the *Decision* as written (D1 to D4 as answered) and would **not** cover D5, a person's review of the 52 codes, the Thai copy, how a live model behaves, or any answer from the Licensor or an adviser. It is written as a description for the owner's decision, not as an acceptance |
| 2. Place the "Found while applying..." paragraph | **Done.** The decision text under *What asking again means* is now self-contained; the story moved to a new final section, *Revisions made while Proposed*, with dated entries, because the ADR README reserves *Amendments* for accepted ADRs. Whether the owner wants it there, or folded away, is theirs |
| 3. Describe `component_unavailable` accurately | **Done.** *What asking again means* lists the conditions the worker checks (code version, provider and model, terminology digest, wordings digest, stored prompt) and says what happens (fails before any model call, stores nothing, not retried by itself, asking again is a new run that can still fail). *Consequences* has a bullet for it. The matching panel's message was corrected to match (section 4) and `docs/TERMINOLOGY.md` and the Playbook say the same |
| 4. Evidence first hand | **Done** in the first audit (section 3) |
| 5. Optional: split the UCUM licence posture into an ADR of its own | **Not done.** The owner's choice |

**Decided by the owner since:** to accept D1 to D4 only, with what they need (2026-10-21); the items that stay out are named in the status line and listed as pending in *Scope of the
acceptance*. **Still for the owner:** whether to split the UCUM licence posture into an ADR of its own, and whether the revision history stays at the end of the ADR.

### Alternatives

| Option | Effect |
|---|---|
| Accept the design, with D5 carried as an open condition (what this memo recommended) | Wider than what the owner decided |
| **Accept D1 to D4 and only what they need (what the owner decided)** | The decisions and their necessary mechanisms are settled; D5 and the rest stay `Proposed` and visibly open |
| Leave `Proposed` until the licence question is answered | Not recommended: the design does not depend on the answer, and later milestones will cite the ADR |
| Reject or amend a decision | Nothing found in this review argues for it |

### What ADR-0020 still leaves undecided (checked against the code and the accepted documents, 2026-10-21)

Each item is built. None is accepted by being built. "Needed by D1 to D4" uses the owner's criterion: without it, an accepted decision would not work or would not be true as written.

| Item | Needed by D1 to D4? | What else already requires it | Status, and the decision that is still the owner's |
|---|---|---|---|
| Rules first for conditions, observations, substances | No (D3 is about units) | AI-ARCHITECTURE section 7 and the M7 roadmap entry already put deterministic matching before a model | Proposed. Accept the exact comparison by amendment if wanted |
| More than one candidate maps nothing | No | Fits "uncertainty is data" (PROJECT section 1); nothing accepted states it | Proposed. Owner: accept as a rule, or choose another |
| `concept_not_found` (a pair not in the list shown is discarded) | **Yes, as D3's one check** | AGENTS.md section 8, ADR-0003, AI-ARCHITECTURE section 7 | In the accepted D3 row. It could not be dropped either way |
| `unknown_item`, `duplicate_item`, `incomplete_concept`; each match judged alone | No | The same documents require validation in general, not these codes | Proposed. Accept by amendment if wanted |
| Counting and recording discarded matches | No | AGENTS.md section 10 (record validation results); ADR-0014 (codes, never text) | Proposed |
| The limit (300 concepts, 40 wordings) and failing instead of truncating | No | The roadmap puts embedding retrieval out of scope | Proposed. **Owner: fail, or truncate and say so**; the numbers are values |
| All-or-nothing run when a batch has no usable reply | No | ADR-0013 and its M5a amendment already make a stage's output atomic with its success; that "no usable reply fails the run" is a rule of this stage ("as with extraction", says ADR-0020; not checked against ADR-0015 here) | Proposed |
| Refusal of a run whose identity no longer holds (`component_unavailable`) | No, as an ADR-0020 rule | **ADR-0013 and its amendment**, for every stage | Governed by ADR-0013. The wordings digest in the accepted identity makes it apply to a changed wording. **Owner: confirm this reading** |
| Terminology digest in the run identity, its refusal, the messages | No (D1 and D2 need the wordings digest only) | Nothing | Proposed. Owner: accept, or drop it from the identity |
| Schema constraints: kind of fact, concept domain, run of the same version | No | AGENTS.md section 5 (enforce domain rules in the database), generally | Proposed |
| Privacy protections of the model call | No | ADR-0016, ARCHITECTURE security baseline, PROJECT section 8 (item 9), AGENTS.md sections 7 and 10 | Proposed in this ADR; **required regardless**. Owner: record them here by amendment, or leave them to the documents that already bind them |
| Golden mapping evaluation, thresholds | No | AGENTS.md section 8 (systematic evaluation) | Proposed |

Nothing in this table was accepted for the owner. The items marked as the owner's are the decisions still needed; none blocks anything built.

## 3. Corrections made to the documentation (each inaccurate or unsupported before)

| What was said | What is true | Where it was corrected |
|---|---|---|
| "All 52 [codes] were found" in the official table | Only 13 are entries of the table; 39 are built from entries (prefix or quotient), one with a braced annotation | ADR-0020, fixtures `README.md`, `docs/TERMINOLOGY.md`, the fixture's `license_note` |
| "No text of the UCUM specification is copied"; the display names "are ours" (and, after a first correction, "no definition, description, or passage is copied") | The file has no field for definitions or descriptions. The names were compared only with the table's `name` and `property` texts, **not** with the specification's prose: 13 concepts have a name equal to a plain unit name in the table. Whether anything matches the prose is not known | The same four places, and the Playbook; `M7-ucum-licence.md` |
| The `license_note` said the codes "were written for this project" | An AI agent wrote the codes and names from general knowledge; no person has reviewed them; the licence notice and the specification state the copyright differently (1999-2024 Regenstrief Institute, Inc., and 1998-2024 with the UCUM Organization) | The fixture's `license_note` (shown on the Terminology page), and the same documents |
| The licence "may stop distributing the Work or offer it under other terms" (read as how it is revoked) | Section 10.3 adds that doing so "will not terminate this License"; section 10.1 ends the rights of a licensee who does not comply; the text does not say otherwise when a grant is revoked | ADR-0020 (one clause) |
| The survey page returned 404, "so whether the terms are about to change is not known" | Still true, but the official repository's README announces a licence review and points at that survey | ADR-0020 (one clause) |
| The Playbook and ADR described a run that "fails `component_unavailable` and is asked for again" and a message naming only "the model or prompt" | The worker refuses a run when its code version, provider and model, terminology, wordings, or prompt differ from when it was queued; nothing is stored; asking again is a new run that can still fail | ADR-0020, `docs/TERMINOLOGY.md`, `docs/PLAYBOOK.md`, and the message itself (section 4) |

The fixture's `license_note` was edited twice. It had never been loaded into the development database or any other persistent one, and no test pins its
text or hash; the loader refuses a changed file under a loaded version, so this is the last easy moment, and the runbook now pins the file's hash
and requires the owner to have read the note before it is loaded. The note is now 972 characters (the limit is 1,000), and still says: internal
use, no legal review, not settled.

No licence term was changed, no UCUM material was added to the repository, and nothing was downloaded in the finalization.

## 4. Findings, and what became of them

1. **The `component_unavailable` message was incomplete (English and Thai): corrected.** It was a consequence of the run-identity change made while
   applying the owner's D1 answer: a run can fail this way because a fact was corrected, rejected, reopened, or added, or terminology was loaded.
   The audit checked every place the backend raises the code (the worker for a stage with no handler, the parse stage, the extract stage, the
   normalize stage) and every message the interface has for it (three, one per stage). Only the normalize message was wrong; the other two name
   what a person can change there. The matching panel now says *"The model, prompt, terminology, or facts have changed since this run was queued,
   so nothing was matched."* and in Thai *"โมเดล พรอมต์ คลังศัพท์ หรือข้อเท็จจริงเปลี่ยนไปในระหว่างที่งานนี้รออยู่ จึงไม่ได้จับคู่"*. It blames no
   component and does not promise that trying again works. Two tests pin it and fail on the old text. **The Thai is agent-written and not natively
   reviewed.** A shorter alternative, and the reasons, are in `M7-thai-copy.md`, section 1; the owner can keep, replace, or revert.
2. **Two Thai wordings were wrong against accepted behaviour: corrected, minimally.** `hintUnverified` added a word meaning "not yet" where the
   English says there is no way to choose another concept (D1: not built, not planned); `rejectNote` ended with a sentence that could be read as
   "open a new mapping", straight after saying a new match needs a correction (D1). One word was removed from the first and one added to the second.
   A scan of all 163 strings found no other wording that promises a later feature or that an unverified mapping will become verified. Both are
   pinned by a test. The rest of the Thai is as it was: **not reviewed by a native speaker.**
3. **The rehearsal recorded in the M7 report loaded `ucum 2.1-s1`.** The file was renamed to `2.2-s1` afterwards, so that output is not
   evidence for the current file. The runbook's rehearsal loads `ucum 2.2-s1` and is.
4. **No person has reviewed the 52 codes or their names, and no lawyer has read the licence.** Nothing in this audit changes that.

## 5. Browser scripts and recordings: what belongs in the repository

### Browser scripts

**Recommendation: commit none now.** Reasons:

1. **ADR-0019 is deferred by the owner (2026-10-20).** It says no `@playwright/test` dependency, `playwright.config.ts`, `web/e2e/`, `scripts/e2e.sh`,
   `make e2e`, or `e2e` CI job is to be added. Committing the walkthrough scripts would adopt that decision by the back door.
2. **The scripts are not fit to commit as they are.** They (23 files, 767 lines, in the session's scratch directory) hard-code absolute
   paths (the repository, a user-level `npx` cache for Playwright, a cached Chromium build), depend on a package the project does not declare,
   are order-dependent (the D1 sequence was resumed by hand after a re-run: `step6b`, `step8b`), print what they saw instead of asserting it,
   select by English text, use fixed sleeps, and need a hand-built recordings file and a helper imported from the test package. Their result
   cannot be reproduced from the repository, which the M7 report already says.
3. **What can be reproduced without a browser already is,** in the normal gate: the review journey at the API (`test_review_journey.py`, M6), the
   M7 stage and pipeline tests (`test_normalize_stage.py`, 43 tests, including the D1 and D2 transitions), the API tests
   (`tests/api/test_terminology.py`), the web tests of the module (50), and the unit-conversion oracle.

**If the owner un-defers ADR-0019**, the candidate paths are the ones the ADR itself proposes, plus an M7 spec:

| Candidate path | Content |
|---|---|
| `web/e2e/m7-terminology.spec.ts` | Match terms; a unit mapped and a converted value shown with its source; a unit that is not converted; verify, reject, reopen; the D1 sequence (reject, match again changes nothing, correct the fact, match again maps the new words); the "Earlier revision" mark in the list, the queue, and the detail |
| `web/e2e/playwright.config.ts`, `scripts/e2e.sh` | As ADR-0019 proposes (a scratch database next to the development one; API, worker, and Vite; no password in output) |
| `backend/fixtures/ai/normalization-after-correction-recordings.json` | Only if that spec needs it: see below |

### Model recordings

**Already in the repository and guarded:** `backend/fixtures/ai/normalization-recordings.json` (14 hand-authored replies for the six seeded
documents at their first revision, prompt `suggest_concepts` v1); `test_demo_normalization.py` fails when one goes stale;
`test_model_scope.py` pins that none was ever made for a unit; `fixtures/evaluation/mapping-golden-v1.json` (48 cases with their own replies)
drives `make eval-mapping`.

**Recommendation: do not commit the walkthrough recordings** (`walkthrough-recordings.json`, 109 KB, in the scratch directory):

- It is the two default files plus hand-written "no concept" replies for the prompts the pipeline built in the specific states the walker reached.
  The extra replies add no regression coverage: that nothing is mapped when the model chooses none is tested already, and the D1/D2 transitions
  are tested at the database level with a fake model that needs no recording.
- Its content depends on what the walker typed as a correction. The prompt after a correction contains the new wording, and a recording is keyed
  by the exact request, so any other correction has no recording and the run fails with `no_recorded_response` (the screen says so). The set of
  possible corrections is unbounded, so there is no general file to ship.
- A second copy of the defaults would have to be kept in sync with them, and only the defaults are guarded.

**When a new recording would be justified:** (a) the prompt `suggest_concepts` is versioned, or the sample terminology or an extraction
recording changes: all 14 are then stale and `test_demo_normalization` says so; (b) a committed browser test needs the replay provider after one
*specific, scripted* correction: one recording per such correction. Either is a reason at that time, not now. The README of `fixtures/ai` says the
script that generated the 14 is not in the repository; writing it belongs to the change that makes it necessary
(candidate: `backend/scripts/make_normalization_recordings.py`), not before.

### The other scratch tools

| Tool (scratch) | Recommendation |
|---|---|
| Migration rehearsal and backup scripts (840 lines in M6; the M7 rehearsal) | Not committed. **Superseded by `scripts/db.sh backup` and `restore-check`** (added after this memo's first version, with tests; see the runbook, section 11), the repository's own `make` targets, and plain PostgreSQL commands for the read-only checks |
| Mutation harness (`mut/mutate.py`) | Keep outside the repository; it is a way of checking tests, not a test |
| `browser_db.py` (scratch database with identity-checked drop) | Not committed; the same idea, as shell, is in the runbook (section 3) |

## 6. Decisions waiting for the owner

| # | Decision | Recommendation |
|---|---|---|
| 1 | Accept ADR-0020? | **Decided: D1 to D4 accepted, D5 not** (2026-10-21) |
| 2 | The UCUM file: keep internal, ask the Licensor, or replace/outsource it | Keep internal now (option A of `M7-ucum-licence.md`); put questions 1 to 6 to the Licensor before the repository is shared; nothing has been sent |
| 3 | Who reviews the 52 codes against the distribution | A person, with the table in `M7-ucum-licence.md` section 3; independent of the licence answer |
| 4 | Who reviews the Thai copy | A native speaker, with `M7-thai-copy.md`; section 1 of it lists the three strings an agent edited |
| 5 | Keep the corrected `component_unavailable` message, take the shorter alternative, or write another | Keep it (it names what changed); the Thai needs the reviewer either way |
| 6 | Authorize the development-database migration | After 1 to 3 are settled, because a loaded terminology file cannot be edited; then follow the runbook, steps 4 and 5 only on a go-ahead |
| 7 | Un-defer ADR-0019 (browser end-to-end tests) | Not needed for M8; revisit when a milestone's risk is mostly in the browser |
| 8 | Backup and restore-check commands | **Built after the owner asked for them (committed afterwards, in the commit that adds `scripts/db-backup.sh`):** `scripts/db.sh backup` and `restore-check` (`scripts/db-backup.sh`), with 72 tests (63 when it was first built, as reported then; 9 added in the later reviews, where 54 tests that need no database were run and passed; on 2026-10-22 all 72 passed against PostgreSQL 18.4 in a run authorized for scratch databases only, and a manual smoke test and a rehearsal of the tool-related runbook blocks on scratch stand-ins passed, see the runbook, section 11) and no change to CI. Read-only backup that never overwrites; restore only into a new `medatlas_scratch_<suffix>` database it creates, never over an existing one or the source; no rename or rollback. **Open: CI.** Its image lists PostgreSQL 16.15 client tools against the `postgres:18` service, so the real-run tests are expected to be skipped there; adding version 18 client tools to CI is the owner's decision |
| 9 | Decide about the UCUM file before the terminology is loaded | The loaded `license_note` cannot be edited afterwards; the runbook has a sample-only path for loading the sample first |

## 7. What was run in this review, and what was not

- **Run:** `git status`, `git ls-remote`, `gh run list`; reads of the repository's documents and code; direct reads of the UCUM sources
  (section 1 of `M7-ucum-licence.md`) in the first audit, and none in the finalization; the comparison of the 52 codes and of their names with the
  table; the runbook's own code blocks, extracted from the Markdown and run in order on **scratch databases only** on the project-local cluster, with
  and without `set -euo pipefail`, their output compared with the document's expected blocks; the new web tests, and the old strings put back to
  show that they fail; the repository's full check (`make check`); every scratch database dropped afterwards after its identity was checked.
- **Not run:** anything against the development database `medatlas` (not connected to, not backed up, not migrated, no terminology loaded), the
  system PostgreSQL (port 5432), or any other database; anything that contacts a third party. No one was contacted. No email was written. The browser
  walkthrough was not repeated. A live model was not run. Nothing was committed or pushed.
- **Run later, on 2026-10-22 (local time), in a run authorized for scratch databases only** (details and limits: `docs/runbooks/dev-db-m7-migration.md`,
  section 11): the 72 tests of `test_db_backup_script.py` against PostgreSQL 18.4 (72 passed, none skipped); a manual smoke test of `scripts/db.sh backup` and
  `restore-check` on a scratch database with invented rows; and a rehearsal of the tool-related runbook blocks (sections 0, 2, 3, and the read-only block of 4) on a scratch
  stand-in, whose Expected text matched. `medatlas` was not connected to, and its oid, owner, and template flag, read from the catalog, were identical before and after. **Not run:**
  `make migrate`, `make terminology`, `post_checks`, and sections 1 and 4 to 9 of the runbook against `medatlas`; anything on Linux or in CI. Four backup directories under
  `.local/backups/` (`validation-v1_20261022000008_2562`, its `-tampered` and `-mismatch` copies, and `rehearsal-validation-20261022-000436`) and two temporary directories of invented storage files were
  left in place; every scratch database the run made was dropped after an identity check (the tool dropped one itself). Nothing was committed or pushed.
