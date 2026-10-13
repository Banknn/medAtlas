# Condition extraction (M5a)

How MedAtlas turns a parsed document into **unverified, AI-extracted condition facts**, and what it does and does
not promise about them. Decisions: [ADR-0013](adr/0013-processing-runs-and-the-worker.md) (amendment, accepted 2026-10-14),
[ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md),
[ADR-0015](adr/0015-fact-storage-and-extraction-idempotency.md), [ADR-0016](adr/0016-model-provider-and-secrets.md).
Data model: DATA-MODEL 3.5 to 3.9. Trust boundary: AI-ARCHITECTURE 5 and 6. Scores: [EVALUATION.md](EVALUATION.md).

This is research software. A condition here means "a model proposed that this document mentions it". It is never a
diagnosis, a recommendation, or a verified fact. Nothing in M5a can mark a fact verified.

## 1. What it does
Asking for an extraction (`POST /api/v1/documents/{d}/versions/{v}/extract`) queues a `processing_run` with stage
`extract`, parented on the version's latest successful parse. The request calls no model. The worker later runs the
stage:

1. **Select** (`extraction/service/selector.py`): the parse's segments are grouped in reading order, at most
   6,000 characters per group (headings above a group that starts inside a section are shown as context). Each
   segment is labelled with its path (`p3`, `s1/p2`). A segment over 20,000 characters, or a document needing more
   than 40 groups, fails the run with `limit_exceeded`; nothing is cut.
2. **Ask** (`extraction/service/prompt.py`): prompt `extract_conditions` v1 (an immutable registered version). The
   note is inserted verbatim between `<note>` markers and the prompt says it is data, not instructions.
3. **Parse and schema-check** the reply (M4's strict checks, one corrective retry with codes only).
4. **Validate each proposal** (`extraction/service/validation.py`), one by one, so a bad proposal does not discard
   the good ones. First failing check is the reason:

   | Layer | Reason | Meaning |
   |---|---|---|
   | evidence | `unknown_segment` | the label was not one of those shown (a made-up citation) |
   | evidence | `quote_not_found` | the quote is not in that segment (only whitespace may differ) |
   | evidence | `quote_ambiguous` | the quote occurs more than once, so no place can be chosen |
   | domain | `empty_condition`, `condition_too_long` | outside 1 to 500 characters |
   | domain | `value_not_in_quote` | the condition does not appear in its own quote |
   | domain | `duplicate_proposal` | the same proposal at the same place was already accepted in this run (the same wording at another place is not a duplicate) |

   The model never supplies a character offset: deterministic code finds the quote and stores a range of the source.
5. **Store, atomically** (`commit` phase): in the transaction that also marks the run `succeeded`, new facts and
   evidence are written. A proposal that matches an existing fact of the same document version adds evidence for this run
   (**Already known** counts those found by an earlier run; the same wording at a second place in this run is more evidence
   for one new fact, not a repeat).
   **All or nothing:** if any group gets no usable reply the whole run fails, so an incomplete extraction is never
   mistaken for "no conditions".

The run records its accepted, corroborated (already-known), and rejected counts. Rejections are recorded as codes in
`ai_invocation_rejection`; their text is never stored there.

## 2. Refusals and failures
Before queuing: `409 subject_required` (a fact belongs to a subject, ADR-0005), `409 parse_required`,
`503 provider_not_configured`. After a document has facts, reassigning it is refused (`409
document_has_derived_data`). If the same extraction (parse, provider, model) already exists, it is returned (`202`
while unfinished, `200` once succeeded).

A failed run stores only a code: `source_unavailable` (also: the document lost or changed its subject during the
run; retried), `limit_exceeded`, `component_unavailable` (the worker's model or prompt is not the one queued),
`worker_lost`, `internal_error`, `provider_unavailable` (retried unless the key or request was refused),
`no_recorded_response`, `model_refused`, `model_output_invalid` (retried). Three attempts at most.

## 3. Annotation guidelines (the golden answer key)
Condition text is the document's own wording (abbreviations are not expanded; terminology is a later milestone).
`polarity`: `negated` when the document says it is absent or ruled out. `experiencer`: `subject`,
`family_member`, `other`. `modality`: `actual` (current), `historical` ("had", "in 1989"), `planned` (to be looked
for or treated later), `hypothetical` (conditional or only possible). `certainty`: `stated`, `hedged` (the document
is unsure: "possible", "cannot be excluded"), `unknown`. Procedures, medications, observations, and events are not
conditions in M5a.

## 4. Running it
- Default provider is `replay`: answers come from `backend/fixtures/ai/extraction-recordings.json`, which holds
  hand-authored answers for the six seeded documents. `make seed`, then parse and extract one in the app.
- `MEDATLAS_AI_PROVIDER=anthropic` with `MEDATLAS_AI_MODEL` and `MEDATLAS_ANTHROPIC_API_KEY` uses a live model.
  **The document text leaves this machine** (ADR-0016): synthetic documents only.
- The worker (`make worker`) refuses to start if the configured provider cannot be built.
- Evaluate: `make eval-extraction` (replay) scores `fixtures/evaluation/extraction-golden-v1.json` using
  `fixtures/ai/extraction-golden-recordings.json`. With `MEDATLAS_AI_PROVIDER=anthropic` the same command scores a
  live model. The opt-in adapter check is `MEDATLAS_LIVE_TESTS=1 ... uv run pytest -m live tests/live`.

## 5. What the evaluation shows, and does not
The replay scores (precision, recall, F1, assertion accuracy, quote-found rate, fabricated-citation rate, forbidden
conditions accepted) are computed from answers a person wrote, some deliberately wrong. They test the validation and
scoring code. **They say nothing about how well any model reads notes.** `tests/db/test_extraction_golden.py` pins
them exactly, so a change that moves them must be re-baselined on purpose.

## 6. Limitations
- **Injected orders:** a model that obeys an order in a note by quoting the order's own words produces a fact whose
  evidence is that real text. Validation cannot tell. It is stored unverified with the exact words shown, and the
  golden set counts it (`injection-quoting-the-order`). Human verification (M6) is the control.
- Wrong attributes (negation, family, timing, certainty) and non-conditions listed as conditions pass validation.
- Ambiguous quotes cost recall by design (`quote_ambiguous`).
- **A fact is one mention in one document version** (ADR-0015, decided 2026-10-14). The same wording at several places in
  one version is one fact with every place as evidence. The same wording in another document of the same subject (another
  visit), or in a later version of the same document, is a different fact. Extracting the same version again corroborates.
  Uploading a corrected file as a new version therefore creates that version's facts again. Merging across documents is a
  later, explicit step.
- The Anthropic adapter has been exercised only against a local stub, never the real service. A call (retries included) is cut
  off at a 300-second wall-clock deadline, so with the 90-second socket timeout it takes 390 seconds at most, inside the
  worker's 600-second lease.
