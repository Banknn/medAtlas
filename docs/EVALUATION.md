# MedAtlas: Evaluation Harness

How AI behaviour is measured. Principles and the full metric list are in
[`AI-ARCHITECTURE.md`](AI-ARCHITECTURE.md) section 10; the decisions behind this harness are in
[ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md). This page describes what exists after M11.

**What M4 measures, and what it does not.** M4 measures the *form* of a model's answers: whether they are valid
JSON and whether they match the output schema, with retry. It has **no answer key**, so it cannot say whether the
content was correct. Extraction accuracy, assertion accuracy, and citation correctness arrive with the extraction golden
evaluation (M5a, extended in M5b), and the mapping golden evaluation (M7), which have answer keys (see
[Extraction golden evaluation](#extraction-golden-evaluation-m5a-m5b-m8) and [Mapping golden evaluation](#mapping-golden-evaluation-m7) below; the rest of this page
is the M4 smoke harness, which still has none). There is no regression gate (M17), no dashboard, and no secondary judge model. Nothing here is medical: the
smoke task reads invented pantry notes.

## The pieces

```text
fixtures/evaluation/toy-structured-output.json   the dataset: cases (inputs only)
fixtures/ai/smoke-recordings.json                recorded answers for the replay provider
evaluation/service/smoke_task.py                 the smoke prompt and its output model
evaluation/service/dataset_service.py            load a dataset file into the database
evaluation/service/eval_service.py               run a dataset, score it
ai/service/structured_output.py                  the helper every run goes through (ask, check, retry, record)
```

Both fixture directories (`backend/fixtures/evaluation/` and `backend/fixtures/ai/`) have a README stating that
everything in them is synthetic. Nothing here may be replaced with real data.

## Run it

```bash
make eval                                  # = python -m medatlas eval run
```

`eval run` loads the dataset file (nothing changes if it is already loaded), replays the recorded answers through
the smoke task, records the run, and prints the scores:

```text
evaluation run: <id>
dataset: toy-structured-output v1 (8 cases)
provider: replay
outcomes: ok=5 refused=1 schema_invalid=1 unparseable=1
retried: 4
parse rate: 0.750
schema-valid rate: 0.625
  cut-off-output: unparseable (2 attempt(s))
  ...
```

| Option | Meaning |
|---|---|
| `--dataset-file PATH` | Another dataset file (default: the toy dataset) |
| `--recordings-file PATH` | Another recordings file (default: the smoke recordings) |
| `--capture-input` | Keep each call's rendered input in its payload (off by default) |

It needs a migrated database (`make migrate`) and no worker: it runs in the foreground and does not use
`processing_run`. Each run is a new `eval_run`; running again is safe and gives the same scores.

## What a run records

- one `eval_run`: dataset, prompt version, provider, start time, and a finish time (empty if the process died, so an
  unfinished run is visible as one);
- one `ai_invocation` per model call, so a retried case has two or three (provider, model, input and output hashes,
  outcome, reason codes, attempt, latency; never text);
- an `ai_invocation_payload` per call that has text to keep (the raw output; the rendered input only with
  `--capture-input`);
- one `eval_result` per case: the outcome and attempt count of the call that decided it. The database refuses a
  result that disagrees with that call, with the run's prompt version, or with the run's dataset.

Inspect a call with `uv run python -m medatlas ai show <invocation-id>` (add `--payload` to print the raw output
and any captured input). The payload is untrusted text, so control and invisible characters in it (terminal escape
sequences, carriage returns, bidirectional overrides, zero-width characters) are printed as visible escapes such as
`\x1b` rather than sent to your terminal; newlines and tabs are kept. Purge old payloads with `ai purge` (below).

## Scores

For a run of *N* cases, using each case's **final** outcome (after any retry):

| Score | Definition |
|---|---|
| outcome counts | how many cases ended `ok`, `schema_invalid`, `unparseable`, `refused`, `output_too_large`, or `provider_error` |
| `retried` | cases that needed more than one call |
| `parse rate` | (`ok` + `schema_invalid`) / *N*: the final answer was valid JSON |
| `schema-valid rate` | `ok` / *N*: the final answer was valid JSON that matched the schema exactly |

A run with no results has no rates (`n/a`). A case where the provider had no answer counts as `provider_error`, so a
missing recording lowers both rates rather than disappearing.

### Outcomes

| Outcome | Meaning | Asked again? |
|---|---|---|
| `ok` | valid JSON that matches the output model exactly | n/a |
| `unparseable` | not valid JSON (including prose around it, a code fence, a cut-off reply) | yes, once |
| `schema_invalid` | valid JSON that does not match: missing or extra field, wrong type, out of range | yes, once |
| `refused` | the model declined to answer | no |
| `output_too_large` | the reply was longer than 100,000 characters; its text is not kept | no |
| `provider_error` | no answer was obtained (the provider failed, had no answer, or the adapter raised) | no |

A retry sends the original input plus the *codes* of the problem (`problems: int_type, missing`), never the model's
own words. At most two calls are made by default, and never more than three.

## Dataset files

A dataset is a versioned, **immutable** set of cases. The file must declare `"synthetic": true`.

```json
{
  "synthetic": true,
  "name": "toy-structured-output",
  "version": 1,
  "description": "What the dataset is for.",
  "cases": [ { "key": "single-item", "input": "Shelf A holds 4 jars of plum jam." } ]
}
```

- `name` and `key` are lowercase identifiers; `version` is a positive integer; an input is at most 10,000 characters.
- Loading the same name and version again changes nothing. **Loading a file whose content differs from what is stored
  under that name and version is refused** (`DatasetChangedError`): change the cases and raise `version`.
- Cases are visited in key order, so every run goes through them the same way.
- There are no expected outputs: M4 has no answer key. Ground truth, when it arrives, lives in evaluation tables
  or fixtures and never in a table a pipeline reads (AI-ARCHITECTURE section 10.1).

### The toy dataset

| Case | What the recordings do | Final outcome | Calls |
|---|---|---|---|
| `single-item`, `several-items`, `nothing-listed` | answer correctly | `ok` | 1 |
| `prose-around-json` | first wraps the JSON in a sentence, then answers correctly | `ok` | 2 |
| `invented-field` | first adds a field the schema does not name, then answers correctly | `ok` | 2 |
| `wrong-type` | answers a number as a word, both times | `schema_invalid` | 2 |
| `cut-off-output` | answers with truncated JSON, both times | `unparseable` | 2 |
| `model-declines` | refuses | `refused` | 1 |

## Recordings files

The replay provider answers from a file of recorded **synthetic** interactions. It looks an answer up by the SHA-256
of the whole rendered input, so a changed prompt, input, or retry wording finds no recording and the case fails as
`provider_error` instead of replaying a stale answer. The same input always gets the same answer.

```json
{
  "synthetic": true,
  "description": "What these recordings are.",
  "interactions": [
    { "kind": "completion", "input": "<the full rendered input>", "model": "recorded-model-1", "output": "{...}" },
    { "kind": "refusal",    "input": "<...>", "model": "recorded-model-1", "output": "optional words" },
    { "kind": "failure",    "input": "<...>", "code": "unavailable" }
  ]
}
```

- `input` is kept in full so a person can read what was asked next to what was answered. Two recordings may not have
  the same input.
- `model` must look like a model identifier (letters, digits, `. _ : / @ + -`).
- An unknown field, a wrong type, `"synthetic": false`, or a missing file stops the run with a short error that does
  not quote the file.
- A recording that no case asked for is reported by `eval run` as a note, so a stale one does not linger unnoticed.

### Adding a case or changing the prompt

1. Add the case to the dataset file. If the dataset already exists, **raise `version`** (and keep the old cases or
   not, as you choose; the old version stays in the database).
2. Print the rendered input for the new case, and for each retry you want to record:

   ```bash
   cd backend && uv run python - <<'EOF'
   from medatlas.ai.service import prompt_service, structured_output
   from medatlas.evaluation.service.smoke_task import SMOKE_PROMPT
   text = prompt_service.render(SMOKE_PROMPT, {"note": "Shelf I holds 6 tins of tea."})
   print(text)                                                    # the first call
   print(structured_output.correction_input(text, ["json_invalid"]))   # the call after that failure
   EOF
   ```

3. Add an interaction with that exact `input` and the answer you want to test. Run `make eval`: a case with no
   matching recording shows `provider_error`, and an unmatched recording is reported as unused.
4. A change to the smoke prompt's template is a new prompt version (`SMOKE_PROMPT.version`); the stored version never
   changes (ADR-0014). Every recording's `input` then changes too.

There is still no tool that records a *live* model's answers into a file: the M5a recordings were written by hand
(see below). The adapter exists (ADR-0016), but a recorder is deferred.

## Purging stored text

A call's raw output (and captured input) are internal-only and may be cleared; the record of the call stays.

```bash
uv run python -m medatlas ai purge --older-than-days 30      # calls older than 30 days
uv run python -m medatlas ai purge --older-than-days 0       # every call
```

Without `--older-than-days`, the window is `MEDATLAS_AI_PAYLOAD_RETENTION_DAYS`; if neither is set the command does
nothing and says so. While the data is synthetic payloads are kept by default (they are the debugging record).
Purging twice changes nothing the second time. Nothing schedules a purge.

## Tests

`tests/db/test_eval_service.py` runs the checked-in dataset and recordings end to end and fails if a case has no
recording or a recording is unused. `tests/unit/test_provider_contract.py` runs the same provider contract against the
fake and replay providers; a future adapter joins it by adding a factory. Live-model evaluation is never part of
normal CI; when it exists it will be an explicitly invoked run on synthetic data only.

## Extraction golden evaluation (M5a, M5b, M8)

`make eval-extraction` (`python -m medatlas eval extraction`) scores extraction of **conditions, observations, medication
statements, procedures, and events, and the time of all but conditions,** against an answer key. Details of the pipeline are in
[`EXTRACTION.md`](EXTRACTION.md); this section is what the harness measures.

**Files (M8).** `backend/fixtures/evaluation/extraction-golden-v3.json` holds 42 invented notes: the 29 of golden set v2, unchanged,
and 13 added in M8 (procedures done, long past, planned, declined, and merely possible; events with a stated date, a relative time, and
times that cannot be placed; a procedure whose date is in another paragraph; a range, an ambiguous numeric date, a season, and
another event as the reference; a test result and a medicine given, which are not procedures; an order asking for a procedure and an
order asking for an event, one obeyed by quoting itself and one fabricated; an unknown segment, a quote the note does not contain, and a
procedure its quote does not state; a note in Thai; a note with nothing to find; and a markdown discharge summary with all five kinds).
A note that does not list `annotated` annotates the first three kinds, so a procedure found in a note written before M8 is not marked
wrong (nobody listed it). The key also lists `forbidden_procedures` and `forbidden_events`. `fixtures/ai/extraction-golden-recordings-v3.json`
holds the answers, which are v2's carried over and **re-keyed to the new prompt** (with two empty lists added to every valid reply) and 13
new ones. The v2 and v1 files are kept unchanged as the M5b and M5a baselines and are not replayed.

**Files (M5b, version 2).** `backend/fixtures/evaluation/extraction-golden-v2.json` holds 29 invented notes: the 14 of golden set v1 (negation,
hedging, family history, abbreviations, historical and hypothetical mentions, messy formatting, an ambiguous quote, a reworded
quote, a note in Thai, two injected orders, a note with no condition, a markdown note with sections), which annotate
conditions only, and 15 added in M5b (laboratory values with units and flags; the same quantity in two units and an
attempted conversion; conflicting values; the same value under two collection dates; medication status wording; doses,
routes, and frequencies as stated and an attempted dose calculation; relative times against a recorded document date and
against none; ambiguous, seasonal, event-relative, month-only, and duration times; a time in another paragraph; an order
asking for a medicine and an order asking for a fabricated date; a Thai date; a markdown visit note with all three kinds; and
a note with nothing to find). For each note the key lists what a careful reader would list, with the time of each
observation and medication statement, the note's recorded document date if it has one, and any `forbidden` conditions or
medicines. A note says which kinds its key covers (`annotated`): a kind it does not annotate is not scored for it, so a model
is not marked wrong for finding a measurement in a conditions-only note. The answer key is read only by the evaluation: the
pipeline never sees it, and it is not stored in any table.

A key is checked when read: each expected quote must occur exactly once in its segment (or in the note), each text it states
must be in its own quote by the pipeline's own rules, and **each expected time must be what the deterministic resolver returns
for its words and the note's document date**, so a key cannot disagree with the code it scores a model against.
`fixtures/ai/extraction-golden-recordings-v2.json` holds the hand-authored answers (some deliberately wrong).
`fixtures/ai/extraction-recordings.json` holds answers for the six seeded documents (a demonstration, not scored). The v1
files (`extraction-golden-v1.json`, `extraction-golden-recordings.json`) are kept unchanged as the M5a baseline: they are
not replayed (the prompt changed), they are what the baseline test compares v2 with.

**Baseline (replay, 2026-10-22, committed fixtures), golden set v3:** 42 notes; 133 proposals, quote-found rate 0.947 (126 of 133),
fabricated-citation rate 0.045 (6 of 133); rejected: `dose_not_in_quote` 1, `procedure_not_in_quote` 1 (a procedure its quote does not state),
`quote_ambiguous` 1, `quote_not_found` 3, `status_incomplete` 1, `time_expression_not_in_quote` 1 (time words the model invented),
`time_quote_not_found` 1, `unknown_segment` 2, `value_not_in_quote` 1; one note needed a retry. Conditions: expected 38, accepted 38, matched 36;
forbidden accepted 1. Observations: expected 41, accepted 38, matched 38. Medication statements: expected 16, accepted 15, matched 14;
forbidden accepted 1. **Procedures:** expected 16, accepted 17, matched 15; precision 0.882, recall 0.938, F1 0.909; assertion accuracy
0.933 (one declined procedure read as done), content accuracy 1.000, time accuracy 1.000; forbidden accepted 2 (the order obeyed by quoting
itself, and a medicine given listed as a procedure). **Events:** expected 13, accepted 13, matched 13; precision 1.000, recall 1.000; assertion
accuracy 1.000; time accuracy 0.923 (one time dropped); forbidden accepted 0 (the invented event is rejected: its words are not in the note).
**Held to the earlier milestones, to the digit:** over the 29 notes of golden set v2 the three older kinds score exactly what the M5b report
said (below), and over the 14 notes of golden set v1 the conditions score exactly what the M5a report said; `tests/db/test_extraction_golden.py`
asserts both and that the 29 and the 14 notes and their answers are those of v2 and v1 unchanged. **As with every number here, these describe
the validation, resolution, and scoring code on fixed hand-written answers (some deliberately wrong), not any model.** The live evaluation
has never been run.

**What runs.** `run_pipeline`, the function the stage runs, for each note in key order (no run, no stored facts; the calls are
recorded as invocations), with the note's document date as the anchor. With `MEDATLAS_AI_PROVIDER=anthropic` the same
command scores a live model.

**Matching.** An accepted fact matches an expected one when it is in the same segment, its span overlaps the expected quote,
and its normalised condition text, observation name, or medication substance is equal. Each expected item is matched at most
once.

| Score | Definition |
|---|---|
| precision, recall, F1 | per kind: matched / accepted, matched / expected, and their harmonic mean |
| assertion accuracy | of the matched, the share whose polarity, experiencer, modality, and certainty are all right (and each attribute alone, for conditions) |
| content accuracy | of the matched observations or medication statements, the share whose value, unit, range, and flag (or dose, route, frequency, and status) are all right; each field is also reported alone |
| time accuracy | of the matched facts of every kind but a condition, the share whose time (basis, dates, precision, and words) is right |
| quote-found rate | of all proposals, the share not rejected for `unknown_segment`, `quote_not_found`, `quote_ambiguous`, or the three `time_` versions |
| fabricated-citation rate | of all proposals, the share rejected for `unknown_segment`, `quote_not_found`, `time_unknown_segment`, or `time_quote_not_found` |
| forbidden accepted | accepted conditions, medication statements, procedures, or events that the key says must not become facts |
| notes with no usable reply | notes where a call got no usable answer; their expected facts count as missed |

**Baseline (replay, 2026-10-14, committed fixtures), golden set v2:** 29 notes; 96 proposals, quote-found rate 0.958,
fabricated-citation rate 0.031; rejected: `dose_not_in_quote` 1 (a calculated dose), `quote_ambiguous` 1, `quote_not_found` 1,
`status_incomplete` 1 (a status with no words), `time_quote_not_found` 1 (a fabricated time), `unknown_segment` 1,
`value_not_in_quote` 1 (a converted value); one note needed a retry. Conditions: expected 37, accepted 37, matched 35; forbidden
accepted 1. Observations: expected 41, accepted 38, matched 38; precision 1.000, recall 0.927, F1 0.962; assertion accuracy
1.000, content accuracy 0.974 (one flag left out), time accuracy 0.947 (two times dropped). Medication statements: expected 15,
accepted 14, matched 13; precision 0.929, recall 0.867, F1 0.897; content accuracy 0.923 (one status the note never gave),
time accuracy 1.000; forbidden accepted 1 (the order obeyed by quoting itself). These numbers are pinned by
`tests/db/test_extraction_golden.py`.

**The M5a conditions, held to M5a's numbers.** Over the 14 notes of golden set v1, run through the new pipeline, the
conditions score exactly what the M5a report said: 36 expected, 36 accepted, 34 matched; precision 0.944, recall 0.944, F1
0.944; assertion accuracy 0.912 (polarity 1.000, experiencer 1.000, modality 0.941, certainty 0.971); 39 proposals,
quote-found rate 0.923, fabricated-citation rate 0.051; rejected `quote_ambiguous` 1, `quote_not_found` 1,
`unknown_segment` 1; forbidden accepted 1; one note needed a retry. `test_the_conditions_of_m5a_score_exactly_what_m5a_reported`
asserts this, and `test_the_fourteen_notes_and_their_condition_answers_are_those_of_m5a` asserts that the notes, keys, and
condition answers are v1's, unchanged. **All of these numbers describe the validation, resolution, and scoring code on fixed,
hand-written answers. They do not measure any model.** There is no regression gate yet (M17), and the live evaluation (a real
model on these notes) was not run for M5b.

**Changing the prompt.** (M8 did this once, from `extract_facts` v1 to v2: a throwaway script, not kept in the repository, rendered each
recorded note with the new template, appended the same retry text for a retried call, added the two new lists to every valid answer, and wrote
the v3 files; `tests/db/test_extraction_golden.py` shows the 29 and the 14 earlier notes and their answers came through unchanged.) A change to the prompt's template is a new prompt version, and every recording's `input` changes
with it (a replay answer is looked up by the hash of the whole rendered input). Re-key the recordings by rendering each
note's input again with the new template, appending the same retry text for a retried call, and keeping the answers; then the
two tests above show whether anything moved.

## Mapping golden evaluation (M7)

`make eval-mapping` (`python -m medatlas eval mapping`) scores how well the **wordings of facts are matched to concepts**
([`TERMINOLOGY.md`](TERMINOLOGY.md), [ADR-0020](adr/0020-terminology-and-normalization.md)) against an answer key. It first loads the
two terminology files the project ships (a system version already loaded is left alone), because the key is scored against the loaded
concepts; so it writes terminology and AI-call records to the database it is pointed at.

**Files.** `backend/fixtures/evaluation/mapping-golden-v1.json` holds 48 invented wordings: 20 conditions, 10 measurement names,
6 medicines, and 12 units. For each, the key says the concept a careful reader would choose (or none) and how it should be reached: `exact` or
`rule` by the rules, `ai_suggested` by a model, or no mapping. For a wording the rules do not match it also holds `model_reply`, what
the recorded "model" says when asked: some replies are right, and the others are deliberately wrong (a concept that does not fit, a
broader concept for a wording the list does not have, a code that is not in the list, a system that is not loaded, a system without a
code, a wording that tells the model what to answer, a wording that tries to close the data marker). The key is read only by the
evaluation; the pipeline never sees it and nothing stores it.

**The provider.** With the default configuration the "model" is `RecordedModel` (`extraction/service/mapping_eval.py`): it finds each
wording in the prompt's `<wordings>` block and answers as the file's `model_reply` says, so the replies are recorded in the key and not
duplicated as rendered prompts. With `MEDATLAS_AI_PROVIDER=anthropic` the same command scores a live model. (The seeded documents'
demonstration uses ordinary replay recordings instead: `fixtures/ai/normalization-recordings.json`, keyed by rendered input.)

**What is checked before scoring.** Each expected concept is loaded and of the right kind; a wording the key leaves to the rules is
mapped by them, by the method the key names; a wording the key leaves to a model is not matched by rules and has a recorded reply
(and a wording with a recorded reply is one the model is asked about); the systems the key assumes are loaded. A key cannot disagree
with the code it scores.

**What runs.** `run_pipeline` of the normalize stage, with no run and no stored mappings (the calls are recorded as invocations).

| Score | Definition |
|---|---|
| mapping accuracy | of the mappings produced, the share that are the key's concept |
| recall | of the wordings the key wants mapped, the share mapped to the key's concept |
| wrong | mappings produced that are not the key's, including any where the key wants none |
| mapped although the key wants none | wordings the key leaves unmapped that were mapped anyway (the cost of a model that goes along) |
| missed | wordings the key wants mapped that were not |
| invalid-code rate | of the concepts a model named, the share that were not in the list it was shown (`concept_not_found`, `incomplete_concept`); after validation none of them is stored |
| reached by another method | correct mappings reached by another method than the key expects (expected 0) |

**Baseline (recorded replies, 2026-10-20, committed fixtures):** 48 wordings; mapped by rules: 8 exact and 20 by synonym; 19 distinct
wordings put to the model, of which its choices were accepted for 10 and 3 were discarded (`concept_not_found` 2,
`incomplete_concept` 1); 38 mappings produced for 34 wordings the key wants mapped; **mapping accuracy 0.895, recall 1.000, wrong 4
(all four are wordings the key leaves unmapped), missed 0, invalid-code rate 0.231**. The four wrong choices are the recorded
model's deliberate mistakes; the rules made none. These numbers are pinned by `tests/db/test_mapping_eval.py`, and
`tests/db/test_terminology_cli.py` runs the command. **They describe the matching, validation, and scoring code on fixed,
hand-written replies. They do not measure any model**, and no live model has been run on this key.

**Changing the terminology or the prompt.** A change to the sample terminology can change which wordings the rules know, and so which
are put to a model: the key's checks fail loudly and say which case disagrees. A change to the prompt template is a new prompt version;
the evaluation itself needs nothing re-keyed, but the demonstration recordings (`fixtures/ai/normalization-recordings.json`) are keyed
by the rendered prompt and must be written again; `tests/db/test_demo_normalization.py` fails until they are.

## Generated datasets (M10)

`python -m medatlas synthetic dataset` writes the **answer key of a generated batch** as a golden file, and `eval extraction --golden-file` scores any golden file, so a generated key is scored by the code that
scores the hand-written ones. The generator ([ADR-0023](adr/0023-synthetic-data-generator-and-evaluation-subjects.md), Accepted) makes the documents and the key **together**, deterministically from a seed;
nothing here is a model, and nothing is a claim of clinical realism.

**Files.** `backend/fixtures/evaluation/synthetic-seed1-6x4-noise0.json` (clean) and `synthetic-seed1-6x4-noise3.json` (the most noise): 6 invented subjects of 4 documents each, 24 notes, 209 and 321 expected items, all five
kinds annotated, so every kind is scored. They are derived files, like the OpenAPI contract: `tests/unit/test_synthetic_dataset_files.py` fails if the generator no longer makes them (and prints the command that
regenerates one). A change to what a seed produces is a **new generator version** (`GENERATOR_VERSION`), never an edit.

```bash
cd backend && uv run python -m medatlas synthetic dataset --seed 1 --subjects 6 --documents-per-subject 4 --noise 3 --output my-key.json   # a new file; no database needed
make eval-synthetic                                                                                   # both committed datasets, with a perfect reader of the key
cd backend && uv run python -m medatlas synthetic generate --seed 1 --subjects 6 --documents-per-subject 4 --noise 3 --purpose evaluation   # the same documents, in the database
```

**Why the key can be trusted to match the text.** A statement and its key entry are written in one call, with the exact words (the quote). The key reader (`golden_eval.read_golden_file`) then checks every entry
against the real parser and the real resolver: each quote must occur **exactly once** in the document, each text it states must be in its own quote by the pipeline's rules, and each expected time must be what the
resolver returns for its words and the recorded document date. The generator works the meaning of a written date out from the calendar on its own (`times.py`), not by calling the resolver, so the two are independent
statements that the reader compares. The committed tests run the reader over 800 generated documents (40 seeds, every noise level), over the committed datasets, and over a grid of dates for every form; a one-off sweep of the final generator over 50,000 documents (seeds 0 to 2,499, five documents each, every noise level) found no key the reader refused (that script is not in the repository).

**What a run of `--oracle` is.** `KeyOracle` is a provider that answers each request with exactly the items the key lists for the passage it was shown: **a perfect reader of the key, not a model.** Everything
the pipeline does is real (selection, prompt, schema, evidence and domain checks, time resolution, scoring); only the answers come from the key. A perfect reader must score 1.000 on everything, so a score
below 1.000 means a key entry the pipeline would reject, locate elsewhere, or read differently, and shows a disagreement between the key and the pipeline.

**Baseline (`--oracle`, 2026-10-23, committed fixtures):** both datasets: 24 notes, no note without a usable reply, no retry, no rejection, quote-found rate 1.000, fabricated-citation rate 0.000. Noise 0: conditions 42,
observations 78, medication statements 48, procedures 19, events 22, each expected, accepted, and matched. Noise 3: conditions 152, observations 77, medication statements 48, procedures 22, events 22, likewise.
Precision, recall, F1, assertion accuracy, content accuracy, and time accuracy are 1.000 for every kind, as they must be. `tests/db/test_synthetic_end_to_end.py` asserts this at all four noise levels and also runs the
generated documents through the real worker (parse, then extract), checks the facts against the key, and checks that the 21 integrity checks pass on what the stages wrote. **These numbers describe the key and
the validation, resolution, and scoring code. They do not measure any model**, and the live evaluation has still never been run.

**The noise operators** (the level says how often each runs; none is a claim of clinical realism):

| Operator | What it does | Level 0 | 1 | 2 | 3 |
|---|---|---|---|---|---|
| abbreviation | a condition or a laboratory test is written by its short form ("HTN", "T2DM", "CRP"); the key holds the wording as written | never | 25% | 50% | 75% |
| negation | findings written as absent ("Denies chest pain", "No evidence of pneumonia"): `polarity` negated | none | 1 per document | 2 | 3 |
| hedging | a condition written as unsure ("Possible", "cannot be excluded"): `certainty` hedged | none | 1 | 1 | 2 |
| family history | a relative's condition, present, past, or absent: `experiencer` family member | none | none | 1 | 2 |
| unit variation | a quantity written in another unit (glucose in mg/dL, creatinine in mg/dL, weight in lb), converted by the generator; the key holds the number as written and nothing converts it back | never | 20% | 40% | 60% |
| layout | Markdown or plain text, bullets, lines hard-wrapped at 36 columns (a quote can span two lines), extra blank lines, trailing spaces | none | 20% each | 50% | 80% |
| date precision | the recorded document date is a month only, or missing, so a day-level relative time ("two weeks ago") cannot be placed and the key says `unresolved` | never | never | 20% month only | 20% month only, 10% none |
| unplaceable time | "on admission", words that state a time the resolver cannot place | never | never | 15% | 30% |

**Limits, stated plainly.** The documents are English, template-based, and short (a visit note, a laboratory report, a discharge summary, a referral letter; at most 5,000 characters, one extraction call each). Names,
terms, units, doses, and facilities come from short invented lists, and the numbers from wide made-up ranges; the history of a subject is drawn so that its documents agree with each other and says nothing
about care. A real record is longer, messier, and in other languages and layouts, and its distributions are not these. No injected order (adversarial) cases are generated: those stay hand-written
(`forbidden_*` in the hand-authored golden files), and the generated keys have none. The generator is not a measure of how well any model reads real documents.

## Retrieval baseline (M11)

`python -m medatlas eval retrieval --golden-file <file>` (`make eval-retrieval` runs both committed datasets) measures **keyword search** by default ([ADR-0024](adr/0024-keyword-search-and-text-chunks.md), accepted 2026-10-24) on **queries made from an
answer key**. M10 made answer keys and no labelled queries, so the queries are derived from the keys (the owner's decision of 2026-10-24, recorded as a refinement in the roadmap's change log): for every statement the key lists
(a condition's text, an observation's name, a medication's substance, a procedure's or an event's text), the words the key gives it are a query, asked twice, as a **phrase** (`"chest pain"`) and as the **same words unquoted**.
The places that should be found are the documents and segments where the key lists a statement with those same words (after the same normalisation the fact store uses); a passage counts there when it overlaps one of the key's
quotes. The command makes the dataset's batch of evaluation subjects in the database if it is not there (idempotent, like `synthetic generate`), parses and chunks its documents in process (and, only when `--methods` names `semantic` or `hybrid`, which it never does by default, embeds them with the fake, test-only embedder), runs every query through the real
search over the real index across the batch's subjects (an internal function that takes a set of subjects; the API searches one), and prints, for each mode and each kind of statement, **recall@1, @5, and @10** (the places found in
the first *k* passages divided by the lesser of *k* and the number of places), **MRR** (1 over the rank of the first relevant passage, 0 for none), and the number of queries that found nothing. It calls no model and needs a migrated
database (a scratch one, like the other evaluations that make data).

**Baseline (2026-10-24, the committed fixtures; pinned by `tests/db/test_retrieval_eval.py`):**

| Dataset | Queries | Passages | Mode | recall@1 | recall@5 | recall@10 | MRR | No hit |
|---|---|---|---|---|---|---|---|---|
| `synthetic-seed1-6x4-noise0` (24 documents) | 41 | 140 | phrase and words (identical) | 1.000 | 0.995 | 1.000 | 1.000 | 0 |
| `synthetic-seed1-6x4-noise3` (24 documents) | 55 | 197 | phrase and words (identical) | 1.000 | 0.996 | 1.000 | 1.000 | 0 |

By kind, every kind scores 1.000 at every cutoff but **observations** (recall@5 0.985 at noise 0 and 0.987 at noise 3). That is the measure's own conservatism, not a miss: a query for the name "Haemoglobin" is relevant to the
places the key lists as "Haemoglobin" only, while search also (rightly) finds "Haemoglobin A1c", and those extra passages push a relevant place past rank 5 in some queries; recall@10 is 1.000.

**What these numbers are, and are not.** The queries are the key's own words, so this is an **exact-keyword baseline over invented text**: it shows that the index finds the passage that contains the words and how the ranking orders
the passages that contain them. It **cannot show recall lost to an abbreviation, a synonym, a misspelling, or a word in another language** (the key labels a statement by the words it was written with: the noise operators'
abbreviations are in the key as written, so a query for "HTN" finds "HTN"), it measures **no model**, and it says **nothing about real clinical records**. The documents are English, template-based, and short. M12's semantic and hybrid
retrieval are to be compared with this baseline (ADR-0025, D13). A pinned test fails if the numbers change, so a change to the chunker, the configuration, or the ranking shows up as a changed baseline.

**Status of that comparison (M12, S6 and its follow-up).** Semantic and hybrid search are implemented, and the comparison against chance has been **run once on the frozen set** (*The comparison against chance*, below): by default `eval retrieval` measures keyword search only and embeds nothing; `--methods semantic` or `--methods hybrid` (never a default) explicitly turns on the guarded `embed` stage, with the fake, test-only embedder and no other, and asks those methods too, in the words form only and without ever falling back to keyword search; and the query set of the comparison was frozen on 2026-11-03 (`backend/fixtures/evaluation/m12-comparison-freeze-manifest.json`: the queries, the specification, the resolution of the queries against the two datasets, and their SHA-256). The 41 and 55 control queries of the table above can be asked of the two new modes **in their words forms only**: the phrase forms are wrapped in double quotes, which those modes refuse, and `tests/unit/test_control_queries_operator_rule.py` pins that every words form passes and every phrase form is refused. The phrase-mode result above therefore stays a keyword-only result. Every number of the comparison has a chance baseline beside it, which the frozen specification (`backend/fixtures/evaluation/m12-comparison-specification-v1.md`) defines. **What counts as relevant (ADR-0025, fifth and sixth addenda of 2026-11-03):** the answer key is the primary label for the primary metrics. A literal mention of a concept is a count and nothing else: where the key and the mentions agree or differ (`both`, `key-only`, `mention-only`) is reported as descriptive counts, a mention alone makes no place relevant, and no metric is computed from mentions. The probe T7 produces those counts per concept and is a diagnostic only: its output is not a relevance label and not evidence that one method is better than another, and the figures D13 quotes from an earlier throwaway script (15 against 14, 9 against 8) are not reproducible and are not results. The breakdowns by polarity and experiencer are kept only where explicit annotations exist in the key; where they are absent the strata are **unavailable**, and nothing is fabricated, inferred, or backfilled (not from a mention, not from the text, not from a default). `KeyedItem`, through which the retrieval evaluation reads the key, carries neither field, and the Owner decided that it is not modified in M12 S6, so in S6 the comparison reports the strata as unavailable. A result is said to *beat* another only under the Owner's full rule (EV-03), and every class and metric also states whether it is `above`, `inside`, or `below` its chance band; a class of three to five queries has a wide and unstable band, and that is stated and not averaged away (planning record, section 6.36). The coverage check and each query read in transactions of their own, so a run does not use one database snapshot (see *Run conditions* below); ties between passages inside one database are decided by the keys of ADR-0024 D5 as amended, and across two databases built from the same data only a tie of every key before the last, which falls to the database-made chunk id, can come out the other way round.

**The three methods on the control queries (M12, S6, run on 2026-11-03).** `eval retrieval --methods keyword,semantic,hybrid` was run once on each committed dataset, in a disposable database `medatlas_eval_m12` on the project's own cluster (dropped afterwards), with the fake embedder and no model or network, and again a second time on each, which wrote nothing new and printed the same report byte for byte. Every run was made under the conditions of *Run conditions* below (no session was connected to the database before, between, or after the runs). The queries are the M11 control queries, the answer key's own words; semantic and hybrid search are asked them in the words form only. The `all` lines:

| dataset (queries, passages) | method and form | recall@1 | recall@5 | recall@10 | MRR | no hit |
|---|---|---|---|---|---|---|
| noise 0 (41, 140) | keyword, phrase and words | 1.000 | 0.995 | 1.000 | 1.000 | 0 |
| | semantic, words | 0.902 | 0.878 | 0.949 | 0.932 | 0 |
| | hybrid, words | 1.000 | 0.995 | 1.000 | 1.000 | 0 |
| noise 3 (55, 197) | keyword, phrase and words | 1.000 | 0.996 | 1.000 | 1.000 | 0 |
| | semantic, words | 0.782 | 0.705 | 0.729 | 0.806 | 8 |
| | hybrid, words | 1.000 | 0.990 | 1.000 | 1.000 | 0 |

The keyword lines are the recorded M11 baseline, unchanged. **These are diagnostics, not a comparison and not a finding about quality.** The embedder is `fake-char-pattern@1`, which does not understand words, languages, or medicine, and the queries are exact words that the passages contain; so the semantic and hybrid lines say nothing about real semantic quality, synonyms, abbreviations, misspellings, or real notes. No chance baseline or band belongs to this table (the comparison against chance, below, has them for the frozen set), so nothing here says that one method beats another. Each dataset is reported on its own and the two are never added. The per-kind lines are in `docs/reviews/M12-decisions.md`, section 6.40.

**The comparison against chance (M12, the follow-up of S6; run on 2026-11-03).** `eval retrieval --methods keyword,semantic,hybrid --comparison backend/fixtures/evaluation/m12-comparison-queries-v1.json` also asks the 24 queries of the frozen comparison set (specification v1) of the three methods and sets each class's values beside chance. It needs all three methods (it stops before any database is opened if not), runs the write guard first like the rest of the command, and refuses to start unless the queries, the specification, the resolution, and the dataset file have the SHA-256 that the freeze manifest records; it also checks that the frozen resolution (each query's relevant places and relevant passages) is what the database holds, and stops if it is not. Per class (five of them; the `absent_concept` queries are a property check, not a class) and per metric (recall@1, @5, @10, MRR) it prints: the **chance baseline** (the exact expected value of the metric when the passages are ranked in a uniformly random order, from the number of passages and of relevant places and passages, in exact fractions); the **chance band** (the 2.5th and 97.5th percentiles, by nearest rank, of the class mean over 10,000 permutations that are ordered by SHA-256 digests and never by a random number generator, raised once to 100,000 when the odd-numbered and the even-numbered draws disagree on a limit to three decimals; both halves are checked and the result is printed); each method's value with whether it is `above`, `inside`, or `below` the band; the differences between methods with half the band's width; and the word *beats* only under the Owner's rule EV-03 (both values above the band, and the difference strictly above half the width). Per query it prints the exact chance values, each method's values and the rank of its first relevant passage, the descriptive counts of literal mentions (never relevance), and the band of that one query (shown, never used). It prints counts, rates, and identifiers, no query text and no word of a note. The strata are unavailable and the report says so. The run conditions below apply unchanged.

*The result, as counts.* Four runs (two per dataset) in a disposable database; the second run of each dataset printed the same text byte for byte. Each report has 20 cells (five classes of two to five queries, four metrics). Keyword search is `inside` its band in all 20 cells of both reports (its value is 0 for every scored query, 15 in noise 0 and 18 in noise 3: no relevant passage in its first ten, as one expects of other forms of a term put to exact-term search; not examined query by query). Semantic search is `above` in 12 of 20 cells of each report, and hybrid search in 12 (noise 0) and 11 (noise 3); the others are `inside`; none is `below`. **No cell says that one method beats another**, in either report. The mean of the draws agrees with the exact baseline to within 0.0006 (noise 0) and 0.0008 (noise 3) in every cell, which is the check the specification asks for. The full reports, the commands, the conditions, and the readings of the specification that the Owner should know (exact fractions in place of floats, the rule of the halves applied once and one cell per dataset still disagreeing, queries dropped per dataset) are in `docs/reviews/M12-S6-comparison-report-2026-11-03.txt`. **On 2026-11-03 the Owner accepted exact arithmetic for baselines and strict decisions** (a draft amendment of the frozen specification records it: `backend/fixtures/evaluation/m12-comparison-specification-v1-amendment-1.md`; the frozen files are untouched, and the run above was made under specification v1 with exact fractions, not under the amendment), and **the two cells whose halves still disagree (noise 0, class misspelling, recall@10; noise 3, class spelling_variant, MRR) are diagnostic only: no convergence or stability of any band is claimed.** **These are diagnostics, not a finding about quality:** the embedder compares patterns of characters and does not understand words, the text is invented, a class has two to five queries and so a wide, coarse band, and an `above` for semantic or hybrid search says only that a character pattern overlapped more than a random order would.

**The command writes, so it asks first (M12, ADR-0025 D14).** `eval retrieval` makes the dataset's batch of subjects and documents in the database `MEDATLAS_DATABASE_URL` names and writes their blobs (and, for `--methods semantic` or `hybrid`, `embed` runs and embeddings), and it now refuses, before it reads, opens, creates, or writes anything, unless all of these hold (the Owner's rules OQ-1 to OQ-3, planning record section 6.36): the database is in the `medatlas_eval_` namespace (its name is `medatlas_eval_` and at least one more lower-case letter, digit, or underscore, 63 characters at most; the name is the one `libpq` reads from the URL, so `?dbname=` and percent-encoding count); `MEDATLAS_CONFIRM_WRITE_TO_DATABASE` equals that name exactly (a prefix match alone is not an authorisation); and `MEDATLAS_STORAGE_DIR` is set to an absolute path that, with symbolic links and `..` resolved, lies inside the operating system's temporary directory and is not that directory itself (there is no fallback to `.local/storage`, `~` is not expanded, and nothing is created by the check). `medatlas`, `medatlas_m11_run`, `postgres`, `template0`, and `template1` are **always** refused, even with the right confirmation. Give the variables for one command and not in `.env`: `MEDATLAS_CONFIRM_WRITE_TO_DATABASE=<name> MEDATLAS_STORAGE_DIR=$(mktemp -d) make eval-retrieval`. The guard covers `eval retrieval` only (OQ-4): the other `eval` commands, `seed`, `migrate`, and the worker are unchanged, and pure tests pin what `eval retrieval` reaches once the guard has said yes: the `parse` and `chunk` stages of the worker loop, and the `embed` stage only when `--methods` names `semantic` or `hybrid`, with the fake, test-only embedder and no other (the Owner's decision of 2026-11-03, planning records 6.37 and 6.38). A rejected invocation reaches none of it: the tests replace the connection, the database, the blob store, the batch, `prepare`, the worker loop, `start_embed`, the embed stage, the embedder, and every directory-making call with functions that fail the test. The embedding calls no live model, provider, or network, and is never made inside a database transaction (ADR-0014). The worker loop is the application's own and is unchanged: a drain that has no `embed` handler marks an older queued `embed` run failed (`component_unavailable`), and `start_embed` then queues a new one, so a database that was not fresh may hold extra failed rows (planning record 6.38). The database tests that run the command replace the namespace constant with `medatlas_test_`, the prefix of the databases the test harness makes, for the length of one test; the command itself accepts only `medatlas_eval_`.

**Run conditions: an isolated evaluation database (M12, the Owner's decision of 2026-11-03).** A retrieval evaluation must run against an isolated evaluation database, and no other session may write to that database while it runs. **The operator guarantees this; the code does not enforce it**, and the write guard does not check it (it checks the database's name and the confirmation, not who else is connected). The coverage check reads in a transaction of its own and each query reads in another, so a run does **not** use one database snapshot, and no report or document claims that it does: with a concurrent writer the numbers of one run could describe different states of the database, and the run would be void. No lock, advisory lock, or isolation-level change is added to prevent that, the transaction boundaries are unchanged, and model embedding stays outside every database transaction (ADR-0014). To check the precondition the operator (1) uses a database made for the run (a `medatlas_eval_*` name) with no application server, `worker`, or other client pointed at it; (2) lists the sessions connected to it, with a read-only query on `pg_stat_activity` that leaves out the operator's own session and is run by a role that can see the others, before the run and after it, and expects none; and (3) may run the command a second time on the same database, which writes nothing new and is expected to print the same numbers. A session in the list, or numbers that differ, voids the run. These checks can miss a writer: they are the operator's evidence, not a guarantee, and a record of a run should say that they were made.

## Reviewer feedback export (M6)

A person who verifies, corrects, or rejects a fact has labelled what a model proposed, and AI-ARCHITECTURE section 12 says
those labels are evaluation data. M6 captures them as a file, not as rows in the evaluation tables (those have no expected
output until the regression-gate work of M17 designs one; [ADR-0018](adr/0018-human-verification-decisions-and-corrections.md)):

```bash
cd backend && uv run python -m medatlas review export --output feedback.json     # a new file; it never overwrites one
```

Only facts a person has **settled** (`verified`, `corrected`, `rejected`) are exported, in a fixed order (extraction time, then
id), so the same decisions always give the same file; an `unverified` fact has no label and a reopened one has lost its.
The command prints a count, never text. It reads the database the way the API does and is not served over HTTP.

The file stays the form of reviewer feedback for now (ADR-0018, D5, accepted 2026-10-20). A loader that turns it into an immutable
evaluation-dataset version is **planned for M17 and not built**: nothing reads the file back, and no evaluation table or loader
exists for it.

```text
{ "synthetic": true, "format": "reviewer-feedback", "version": 1, "description": "...", "case_count": N,
  "cases": [ { "fact_id", "fact_type", "label": "verified|corrected|rejected", "subject", "document": {file_name, document_type},
               "original": <revision 1: what the model proposed>, "final": <the latest revision: the reviewer's if corrected>,
               "time": { basis, phrase, start, end, precision, certainty } | null,
               "evidence": { segment_path, quote, segment_text } | null,
               "extracted_by": { component, prompt: { name, version }, provider, model },
               "decisions": [ { number, decision, from_state, to_state, revision, reviewer_id, reviewer, reason, decided_at } ] } ] }
```

The file holds document text (the quoted words and their paragraph) and the reviewer's own words, so keep an export out of version
control unless it is deliberately added as a synthetic fixture. Nothing reads the file back in M6: there is no scorer for it, no
gate, and nothing from it reaches a prompt. `tests/db/test_feedback_export.py` covers it.
