# MedAtlas: Evaluation Harness

How AI behaviour is measured. Principles and the full metric list are in
[`AI-ARCHITECTURE.md`](AI-ARCHITECTURE.md) section 10; the decisions behind this harness are in
[ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md). This page describes what exists after M5a.

**What M4 measures, and what it does not.** M4 measures the *form* of a model's answers: whether they are valid
JSON and whether they match the output schema, with retry. It has **no answer key**, so it cannot say whether the
content was correct. Extraction accuracy, assertion accuracy, and citation correctness arrive with M5a's golden
evaluation, which has an answer key (see [Extraction golden evaluation](#extraction-golden-evaluation-m5a) below; the rest of this page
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

## Extraction golden evaluation (M5a)

`make eval-extraction` (`python -m medatlas eval extraction`) scores condition extraction against an answer key. Details
of the pipeline are in [`EXTRACTION.md`](EXTRACTION.md); this section is what the harness measures.

**Files.** `backend/fixtures/evaluation/extraction-golden-v1.json` holds 14 invented notes (negation, hedging, family
history, abbreviations, historical and hypothetical mentions, messy formatting, an ambiguous quote, a reworded quote, a
note in Thai, two injected orders, a note with no condition, a markdown note with sections) and, for each, the conditions
a careful reader would list with their four attributes, plus any `forbidden` conditions. The answer key is read only by
the evaluation: the pipeline never sees it, and it is not stored in any table. A key is checked when read: each expected
quote must occur exactly once in its note, and each condition must appear in its quote. `fixtures/ai/extraction-golden-recordings.json`
holds the hand-authored answers (some deliberately wrong). `fixtures/ai/extraction-recordings.json` holds answers for the six
seeded documents (a demonstration, not scored).

**What runs.** `run_pipeline`, the function the stage runs, for each note in key order (no run, no stored facts; the calls are
recorded as invocations). With `MEDATLAS_AI_PROVIDER=anthropic` the same command scores a live model.

**Matching.** An accepted condition matches an expected one when it is in the same segment, its span overlaps the expected
quote, and its normalised condition text is equal. Each expected condition is matched at most once.

| Score | Definition |
|---|---|
| precision, recall, F1 | matched / accepted, matched / expected, and their harmonic mean |
| assertion accuracy | of the matched, the share whose polarity, experiencer, modality, and certainty are all right (and each attribute alone) |
| quote-found rate | of all proposals, the share not rejected for `unknown_segment`, `quote_not_found`, or `quote_ambiguous` |
| fabricated-citation rate | of all proposals, the share rejected for `unknown_segment` or `quote_not_found` |
| forbidden accepted | accepted conditions that the key says must not become facts |
| notes with no usable reply | notes where a call got no usable answer; their expected conditions count as missed |

**Baseline (replay, 2026-10-13, committed fixtures):** 14 notes; expected 36, accepted 36, matched 34; precision 0.944,
recall 0.944, F1 0.944; assertion accuracy 0.912 (modality 0.941, certainty 0.971, polarity and experiencer 1.000); 39
proposals, quote-found rate 0.923, fabricated-citation rate 0.051; rejected: `quote_ambiguous` 1, `quote_not_found` 1,
`unknown_segment` 1; forbidden accepted 1 (the order obeyed by quoting itself); one note needed a retry. These numbers are
pinned by `tests/db/test_extraction_golden.py`. **They describe the validation and scoring code on fixed, hand-written
answers. They do not measure any model.** There is no regression gate yet (M17).
