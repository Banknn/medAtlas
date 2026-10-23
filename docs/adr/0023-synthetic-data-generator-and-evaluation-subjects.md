# ADR-0023: The synthetic data generator, its answer key, and evaluation subjects

**Status:** **Accepted (2026-10-23)**; written as Proposed on 2026-10-23 in M10. The project owner answered the three open questions of the M10 plan on 2026-10-23 (D1, D2, and D3 below, the first option, the one
recommended, in each case), which authorised the work and was not an acceptance. After M10 was built and documented, the owner **accepted the ADR as a whole** on 2026-10-23, on this condition and with these
decisions: the ADR was first checked against the implementation, the migration, the tests, the contract, the page, and the Playbook (*Amendments* lists what that check changed); **D3 stays "measure and report"**, so the
review queue's linear cost and the timeline's cap of 500 are **deferred** (the numbers and their limits are recorded; nothing is claimed fixed); **a document of an evaluation subject never gets a new version**, which
became part of D2; and **the development database is not migrated** (migrations 0015 to 0018 wait for a passing CI run and a separate approval). The acceptance does **not** say that a model reads these documents
well (no model was measured: the "model" is a perfect reader of the key), that CI has passed, that migration 0018 has been applied to the development database or to a copy of it, or that the volume numbers hold on
other machines or data. The ADR refines ADR-0018 (D5: where expected output lives), ADR-0021 (D5: the timeline's cap), and ADR-0022 (the checker's volume) and changes none of them. D4 to D8 were engineering decisions made
while building; the acceptance covers them.

## Context
M10 asks for "large, deterministic, ground-truth-labeled synthetic data": a seeded generator that makes subjects, their made-up histories, and documents rendered from them with controlled noise, so that evaluation,
retrieval (M11, M12), and load testing have volume and answer keys without any real data. The roadmap names the generator, an extended `synthetic_batch`, "ground truth stored in evaluation tables", subjects
with `purpose = evaluation`, a command line and an admin API trigger, a minimal page, and tests (determinism by seed, ground truth consistent with the text, no ground truth reachable from `fact` tables or the
pipeline's inputs, noise operators, generated documents through M3 and M5). Five facts of the accepted design shape the answers:

1. **The golden evaluation already has an answer-key format** (`extraction/type/golden.py`, M5a to M8) and a strict reader (`golden_eval.read_golden_file`) that checks a key against the real parser and the real
   temporal resolver. A generated key in that shape is scored by code that exists and is checked by a reader that cannot be fooled by a key that disagrees with the pipeline.
2. **The evaluation tables have no expected output** (`eval_case` has an input and nothing else; DATA-MODEL 3.18), and ADR-0018 (accepted, D5) and the roadmap (2026-10-20) assign the design of expected-output
   tables, label provenance, and immutable dataset versions to M17.
3. **Evaluation subjects must not bury the people who use the application.** A generated batch of a thousand subjects would fill the Subjects list and the review queue, and DATA-MODEL 3.1 already says evaluation
   subjects are "isolated from research views" without saying how.
4. **A document date in the future is refused when a document is recorded** (`parse_document_date`), so a generated set that depends on the clock is loadable today and not tomorrow.
5. **There is no access control until M19**, and the system is single-user and local (ARCHITECTURE 12), so an endpoint that creates data must bound itself.

## Decision

### D1. The answer key is a versioned dataset file, not a table (owner's choice, 2026-10-23)
The key a generator makes is a **golden file** (`GoldenFile`: the documents' text, their recorded date, and for each the conditions, observations, medication statements, procedures, and events it states, each with its
exact quote and its time), written by `python -m medatlas synthetic dataset` and read by the existing evaluation (`eval extraction --golden-file`, scored with `--oracle` here, or with a model). It is **a pure function of the generator, its version, the
seed, and the parameters**, so it is not stored: `synthetic_batch` records the generator, the version, the seed, the parameters, and the **SHA-256 of the key's canonical text** (`dataset_hash`), which is enough to
know which key a batch goes with, and to refuse to extend a batch the generator would no longer make (`dataset_changed`). No table holds expected output, and no table a pipeline reads has a column that could
point to one (tests inspect the schema). This is **smaller than the roadmap's text** ("ground truth stored in evaluation tables") and leaves the design of expected-output tables, which ADR-0018 gave to M17, to M17.
M17's loader for reviewer feedback and M11's labelled queries can read these files.

### D2. `purpose = evaluation`, and what "isolated" means (owner's choice, 2026-10-23)
Migration 0018 lets `subject.purpose` be `evaluation`. **The lists a person works from show research subjects unless asked:** `GET /subjects`, `GET /documents` (the documents of research subjects, and those with
no subject), `GET /review/facts`, and `GET /review/mappings` take `purpose` (`research`, the default, `evaluation`, or `all`). **Nothing else is filtered:** one subject, document, fact, or mapping by its id, a
subject's timeline, a fact's provenance, a subject's documents (`GET /documents?subject_id=`), a batch's subjects (`GET /subjects?synthetic_batch_id=`), and the integrity report and **Data health**, which read
everything. The database ties a subject to its batch: a subject that belongs to a batch has the batch's purpose (a composite foreign key), an evaluation subject belongs to a batch (a check), and a batch is never
changed or deleted. **Documents stay with the subject their batch made, and are never added to:** a document cannot be uploaded for, assigned to, or moved from an evaluation subject except by the generator that made
it (`409 evaluation_subject`), and **a document of an evaluation subject never gets another version**, not even the bytes it already has (`409 evaluation_document_immutable`, refused in
`ingestion_service.add_version`, so it holds for every caller; the generator writes the first version of a document through another function, which the refusal does not touch), so the key stays true of what is
stored. These rules are held by the services; the database does not enforce them (see *Consequences*). A batch is made for one purpose; the same parameters with the other purpose are another batch (a demo batch of `research` subjects is the way to
get "realistic demo subjects").

### D3. Volume: measure and report only (owner's choice, 2026-10-23)
ADR-0021 (D5) and ADR-0022 both said the timeline's cap of 500 and the checker's whole-database scan are to be reviewed when M10 brings volume. M10 **measures and reports**: it generated batches into a scratch
database (never the development database), ran the real stages over them, and timed the checker and the lists; the numbers are in the milestone report. **No code or contract of M8 or M9 changes.** Any change
(a cursor for the timeline, a bound for the checker) is the owner's decision, with those numbers.

### D4. The generator: deterministic, template- and rule-based, one version
`synthetic/service/generator.py` is pure: no clock, no database, no network, no file. It uses its own random source (`rng.py`: SplitMix64 on integers, seeded by a SHA-256 of the seed and a path of names), not
Python's `random`, whose algorithms the standard library does not promise across versions, and one **stream per subject and per document**, so asking for more subjects extends a set rather than redrawing it.
Names, terms, units, doses, and facilities come from invented lists in `vocabulary.py` (common textbook words; no dataset of real records); numbers are drawn from wide made-up ranges. A subject has a **made-up
history** (chronic conditions with a year of diagnosis, relatives' conditions, medicine courses with start and stop dates, past and planned procedures, an admission, laboratory baselines) and its documents (a visit
note, a laboratory report, a discharge summary, a referral letter) are written from it, so they agree with each other. **A statement and its key entry are made in one call**, with the exact words (the quote), so the
key is not recovered from the text afterwards. A document is one extraction call (at most 5,000 characters), every quote is unique in its document, **and all dates are drawn back from a fixed ceiling
(2025-12-31)**, so a set never depends on today's date. The meaning of a written date is worked out from the calendar in `times.py`, **not** by calling the resolver; the strict key reader then compares the two.
The generator has a name and a version (`template`, 1); **any change to a list, a template, an operator, or the order of draws is a new version**, pinned by tests that fail on any change, and by the
committed datasets, which are checked against a fresh run.

**Noise operators** (levels 0 to 3; the table is in docs/EVALUATION.md): abbreviation (HTN, CRP), negation, hedging, family history, unit variation (converted by the generator; the key holds the number as
written), layout (Markdown or plain text, bullets, hard-wrapped lines, extra blank lines, trailing spaces), a document date recorded as a month only or not at all (so a relative time cannot be placed, and the
key says so), and "on admission", a time the resolver cannot place. None is a claim of clinical realism.

### D5. The trigger: the command line, and a bounded synchronous endpoint
`python -m medatlas synthetic generate` makes a batch in the database (up to 1,000 subjects of up to 50 documents); `synthetic dataset` writes a key without a database. `POST /api/v1/synthetic/batches` makes a
batch **synchronously, up to 25 subjects of up to 8 documents**, and `GET /synthetic/batches[/{id}]` lists them. There is no "admin" in the API, because there are no roles before M19; the bound is the protection.
The same request always makes the same batch (the batch's label is built from its parameters), so asking again adds nothing (`200`), and a new batch answers `201`. A batch is loaded **one subject per
transaction** with its documents, through the ordinary services (synthetic marker, upload validation, assignment history), so a load that stops leaves whole subjects and asking again finishes it; two loads of one
batch queue on its row. It is not a `processing_run` stage, because a run is about a document version.

### D6. The key oracle: a perfect reader, not a model
`extraction/service/oracle_model.py`: `KeyOracle` answers each extraction request with exactly the items the key lists for the passage it was shown, in the reply format the real prompt asks for. It exists to run
generated documents through the real stages (hand-recording answers for thousands of documents is not possible), to show that a key and the pipeline agree (a perfect reader must score 1.000 on everything), and
to fill a database with facts at volume. **It measures no model**, and every use says so (the `eval` command prints it). It is imported by the `eval` command and by tests only, and a test checks that nothing a
pipeline runs reads a golden file or the oracle.

### D7. What `eval` can score
`eval extraction --golden-file` scores any golden file; a generated key has all five kinds annotated, so every kind is scored, and the numbers describe the validation, resolution, and scoring code. The live
evaluation (a real model on these documents) has still never been run.

### D8. Schema (migration 0018)
`synthetic_batch` gains `purpose`, `generator`, `generator_version`, `seed`, `subject_count`, `documents_per_subject`, `noise_level`, and `dataset_hash` (explicit columns, not JSONB), with a check that a batch is
either hand-authored (none of the generator's columns, and for research) or generated (all of them, in range), a uniqueness over the generator, version, seed, and parameters, and an immutability trigger; `subject`
gains the `evaluation` purpose, a check that an evaluation subject belongs to a batch, and a composite foreign key to the batch's purpose; one partial index serves the research list. No table is created.

## Consequences
- **Generated data is reproducible and checkable**: `make eval-synthetic` runs two committed datasets (24 documents each, clean and noisy) through the pipeline with a perfect reader of the key.
- **The key and the pipeline agree** (for these generators and templates), and any future change to the pipeline's validation or resolution that disagrees with a key fails a test.
- **The generator is English only, template-based, and invented.** It has no model in it and makes no claim of clinical validity. Its documents are varied enough to exercise the workflows, not to resemble real
  records. Distributions are not derived from real data.
- **A per-subject history is bounded** (50 documents), which is enough to exceed the timeline's cap of 500 (the two subjects of 50 documents that were measured had 571 and 607 facts).
- **The rules that keep an evaluation subject's documents as the key describes them are held by service code alone** (`ensure_assignable`, the reassignment check, and `add_version`). The database does not enforce them,
  and no integrity check looks for a second version of such a document or for a document attached to an evaluation subject by another route. A write that bypasses the services (SQL, a restore) can break them; this is
  a residual risk of the same kind as ADR-0022's, accepted with this ADR, and a hardening (a constraint trigger) is not designed or approved.
- **The volume findings are deferred, not fixed** (D3): the review queue is linear in the number of facts, and the timeline's cap of 500 is reachable. Both are recorded in the milestone report with the conditions they
  were measured under (one laptop, one run each, the application and the database on one machine, facts written by a perfect reader of the key), which are not a performance guarantee.
- **Nothing stops a person calling the endpoint repeatedly with different seeds** (there is no access control). Each request is bounded; the volume is not. M19 decides who may.
- **The evaluation subjects are hidden from four lists by default.** A person who wants to review a generated batch's facts follows the batch to its subjects and opens a fact by its page; the **Review** queue is
  for research subjects.
- **`SubjectResponse.purpose` widens from `research` to `research | evaluation`** in the contract; no existing path or schema was removed, and four lists gained an optional parameter.
- **Ground truth in tables is deferred** to M17 (D1), with the design questions ADR-0018 listed.

## Alternatives considered
- **Ground truth in evaluation tables (the roadmap's text).** Rejected for M10 (D1): it needs an expected-output representation, label provenance, and immutable versions, which ADR-0018 gave to M17; a file
  needs none of that and is read by code that exists.
- **No `evaluation` purpose in M10.** Rejected (D2): a batch of any size would bury the Subjects list and the review queue, and the roadmap names the purpose.
- **A filter in every read.** Rejected: one subject by its id, a timeline, a provenance page, and the integrity report are reads of one thing or of everything, and filtering them would make an evaluation batch
  unreachable or the report incomplete.
- **Fix the timeline's cap and the checker's scan now.** Not done (D3): both are contracts of accepted milestones, the numbers say whether they matter, and the owner decides.
- **Python's `random`, or a library such as Faker.** Rejected (D4): the first does not promise its algorithms across versions, and the second brings a dependency and lists of real-world names.
- **An LLM to write the documents.** Out of scope (roadmap): templates are deterministic and need no key.
- **Generation as a worker stage.** Rejected (D5): a `processing_run` is about a document version, a change to its stage vocabulary and its link is a migration for no behaviour, and a bounded synchronous
  request is enough.
- **One transaction for a whole batch.** Rejected (D5): up to a thousand subjects in one transaction, and a failure at the end would lose everything; a subject per transaction is resumable.
- **A key stored per batch as JSON in a column.** Rejected (D1): the key is derivable, and a stored copy could drift from the generator.

## Amendments

### 2026-10-23: accepted; what the check against the implementation changed
Before the status changed, each decision was compared with the code, the migration, the tests, the contract, the page, and the documents. **Documents that were wrong** (corrected here): D1 named `make eval-extraction` as
the command that reads the key with `--oracle`, which the Makefile target does not pass (the command is `eval extraction --oracle`; `make eval-synthetic` runs it on the two datasets); and the Consequences said a subject of 50
documents has "about 570 to 610" facts, when two subjects were measured (571 and 607). **An implementation gap**, closed on the owner's decision: nothing refused a new version of an evaluation subject's document
(`POST /documents/{id}/versions`); `add_version` now refuses it with `409 evaluation_document_immutable`, the document page offers no "New version" or assignment control for such a document, and tests cover the
refusal (new bytes, the same bytes, nothing written) and the unchanged behaviour of every other document. D2 states it, and the Consequences replace the earlier "can still be added" paragraph. **Nothing else was found to
disagree**: D3 to D8 match what was built.
