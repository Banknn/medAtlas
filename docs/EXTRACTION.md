# Fact extraction (M5a, M5b)

Matching the words of these facts to standard concepts is a separate stage, `normalize` (M7): see [`TERMINOLOGY.md`](TERMINOLOGY.md).

How MedAtlas turns a parsed document into **unverified, AI-extracted facts** (conditions, observations, and medication
statements), and what it does and does not promise about them. Decisions: [ADR-0013](adr/0013-processing-runs-and-the-worker.md)
(amendment, accepted 2026-10-14), [ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md),
[ADR-0015](adr/0015-fact-storage-and-extraction-idempotency.md) (its M5b amendment accepted 2026-10-15),
[ADR-0016](adr/0016-model-provider-and-secrets.md), and [ADR-0017](adr/0017-temporal-context-document-date-and-new-fact-types.md)
(accepted 2026-10-15). Data model: DATA-MODEL 3.5 to 3.9. Trust boundary: AI-ARCHITECTURE 5 and 6. Scores: [EVALUATION.md](EVALUATION.md).

This is research software. A fact here means "a model proposed that this document says it". It is never a diagnosis, a
recommendation, an order, or a verified fact. A medication statement is what a document says about a medicine, not an
instruction. Nothing in extraction can mark a fact verified: extraction only creates `unverified` facts and never changes a
decision. Since M6 a person can verify, correct, or reject a fact in the review workspace ([ADR-0018](adr/0018-human-verification-decisions-and-corrections.md),
written as Proposed, accepted 2026-10-20); that is the only way a fact leaves `unverified`.

## 1. What it does
Asking for an extraction (`POST /api/v1/documents/{d}/versions/{v}/extract`) queues a `processing_run` with stage
`extract`, parented on the version's latest successful parse. The request calls no model. The worker later runs the
stage:

1. **Select** (`extraction/service/selector.py`): the parse's segments are grouped in reading order, at most
   6,000 characters per group (headings above a group that starts inside a section are shown as context). Each
   segment is labelled with its path (`p3`, `s1/p2`). A segment over 20,000 characters, or a document needing more
   than 40 groups, fails the run with `limit_exceeded`; nothing is cut.
2. **Ask** (`extraction/service/prompt.py`): prompt `extract_facts` v1 (an immutable registered version, the successor of
   `extract_conditions` v1; its data-handling paragraph, label paragraph, and seven per-field condition lines are v1's word for
   word, and its opening, the line introducing the condition fields, the "List each" line, and the reply-format line are
   reworded to cover three kinds). One reply lists conditions,
   observations, and medication statements, because one run uses one prompt version. The note is inserted verbatim between
   `<note>` markers and the prompt says it is data, not instructions. The run's component is `extract_facts`; a new
   extraction of a version that was extracted under `extract_conditions` is a new run beside the old one.
3. **Parse and schema-check** the reply (M4's strict checks, one corrective retry with codes only). All three lists must be
   present (each may be empty), and an optional value must be `null`, not left out.
4. **Validate each proposal** (`extraction/service/validation.py`), one by one, so a bad proposal does not discard
   the good ones. First failing check is the reason. The index of a rejected proposal counts the conditions first, then
   the observations, then the medication statements.

   | Layer | Reason | Meaning |
   |---|---|---|
   | evidence | `unknown_segment` | the label was not one of those shown (a made-up citation) |
   | evidence | `quote_not_found` | the quote is not in that segment (only whitespace may differ) |
   | evidence | `quote_ambiguous` | the quote occurs more than once, so no place can be chosen |
   | evidence | `time_unknown_segment`, `time_quote_not_found`, `time_quote_ambiguous` | the same three for the quote that states a **time** (it may be in another segment than the fact) |
   | domain | `empty_condition`, `condition_too_long` | outside 1 to 500 characters |
   | domain | `value_not_in_quote` | a condition does not appear in its quote; for an observation, the **value** is not a whole token of its quote |
   | domain | `empty_name`, `name_too_long`, `name_not_in_quote` | an observation's name |
   | domain | `empty_value`, `value_too_long` | an observation's value text (1 to 100 characters) |
   | domain | `unit_not_in_quote`, `unit_too_long`, `range_not_in_quote`, `range_too_long`, `flag_not_in_quote`, `flag_too_long` | an optional observation field that is not in its quote (a unit and a flag as whole tokens) |
   | domain | `empty_substance`, `substance_too_long`, `substance_not_in_quote` | a medication statement's substance |
   | domain | `dose_not_in_quote`, `dose_too_long`, `route_not_in_quote`, `route_too_long`, `frequency_not_in_quote`, `frequency_too_long` | an optional medication field that is not in its quote (a dose as a whole token) |
   | domain | `status_incomplete` | a status without the words that state it, or words without a status |
   | domain | `status_not_in_quote`, `status_words_too_long` | the words that state the status are not a whole token of the quote |
   | domain | `empty_time_expression`, `time_expression_too_long`, `time_expression_not_in_quote` | the date words of a time are blank, over 200 characters, or not in the time's own quote |
   | domain | `duplicate_proposal` | the same proposal (the same words, and for an observation or a medication statement the same time words) at the same place was already accepted in this run (the same wording at another place is not a duplicate) |

   The model never supplies a character offset or a date: deterministic code finds the quote, stores a range of the source,
   and resolves the time (section 7). A time the model claims but the note does not contain rejects the **whole proposal**:
   the note is not claimed to state no time when the model said it did.
5. **Store, atomically** (`commit` phase): in the transaction that also marks the run `succeeded`, new facts, their typed
   content, their time, and their evidence are written. A proposal that matches an existing fact of the same document version
   adds evidence for this run (**Already known** counts those found by an earlier run; the same wording at a second place in
   this run is more evidence for one new fact, not a repeat). A corroborating run stores no time of its own: revision 1 is
   immutable, and a time's evidence belongs to the run that created the revision.
   **All or nothing:** if any group gets no usable reply the whole run fails, so an incomplete extraction is never
   mistaken for "nothing found".

The run records its accepted, corroborated (already-known), and rejected counts. Rejections are recorded as codes in
`ai_invocation_rejection`; their text is never stored there.

## 2. Refusals and failures
Before queuing: `409 subject_required` (a fact belongs to a subject, ADR-0005), `409 parse_required`,
`503 provider_not_configured`. After a document has facts, reassigning it is refused (`409
document_has_derived_data`). If the same extraction (parse, component, provider, model) already exists, it is returned (`202`
while unfinished, `200` once succeeded).

A failed run stores only a code: `source_unavailable` (also: the document lost or changed its subject during the
run; retried), `limit_exceeded`, `component_unavailable` (the worker's component, prompt, or model is not the one queued; a
request queued by M5a code and not started before the upgrade fails this way and is asked for again), `worker_lost`,
`internal_error`, `provider_unavailable` (retried unless the key or request was refused), `no_recorded_response`,
`model_refused`, `model_output_invalid` (retried). Three attempts at most.

## 3. Annotation guidelines (the golden answer key)
**Conditions.** Condition text is the document's own wording (abbreviations are not expanded; terminology is a later
milestone). `polarity`: `negated` when the document says it is absent or ruled out. `experiencer`: `subject`,
`family_member`, `other`. `modality`: `actual` (current), `historical` ("had", "in 1989"), `planned` (to be looked
for or treated later), `hypothetical` (conditional or only possible). `certainty`: `stated`, `hedged` (the document
is unsure: "possible", "cannot be excluded"), `unknown`. Procedures and events are not facts of any kind yet.

**Observations.** A measurement or finding with a value the document gives: a laboratory result, a vital sign, a test result.
`name` is what was measured; `value` is exactly as written (`118`, `148/92`, `<5`, `no growth`), never reformatted, rounded,
or converted; `unit` is exactly as written or null; `reference_range` and `flag` are the document's own words or null.
MedAtlas does not decide that a value is high or low, does not read a range, and does not convert a unit: the same
quantity in two units is two observations. A plain decimal also has a numeric value, which is only the parse of the value
text. The four assertion attributes mean what they mean for a condition.

**Medication statements.** What a document says about a medicine, as written: `substance`, `dose`, `route`, `frequency` (each
exact or null; a dose is never calculated, completed, or totalled). `status` is what the document says about the use of
the medicine, from the words that say it (`status_words`): `taking` (takes, continues, started, resumed), `stopped`
(stopped, held, discontinued), `planned` (is to be started), or null when the document says nothing about its use.
**A listed medicine has no status**: a heading such as "Medications" or a list does not say a medicine is taken, so it is
null, and a status without words that state it is rejected (`status_incomplete`). "Increased", "decreased", and "unchanged"
are not in the vocabulary; "unchanged" and "continue" mean taking, "increased" states nothing. `polarity` negates the
whole statement ("is not taking insulin" is `taking` with `negated`). `modality` is `historical` for a statement that is
only about the past ("stopped in 2023", "held on admission"), `planned` for the future, `hypothetical` for a conditional,
otherwise `actual`. An allergy is not a medication statement. A medication statement is information, not an order, and
nothing in MedAtlas turns it into one.

**Time.** The time an observation or a medication statement is said to apply: the date words the document uses (section 7).
When the document gives none for it, the time is `not_stated`. A date next to a result, or a collection date in a paragraph
above a table, applies to that result. Today's date, the date of the note, and the time of upload are never assumed.

## 4. Running it
- Default provider is `replay`: answers come from `backend/fixtures/ai/extraction-recordings.json`, which holds
  hand-authored answers for the six seeded documents (conditions, observations, medication statements, and times).
  `make seed`, then parse and extract one in the app. The seeded documents carry the date they show as their recorded
  document date, so a relative time in one of them is worked out from it.
- `MEDATLAS_AI_PROVIDER=anthropic` with `MEDATLAS_AI_MODEL` and `MEDATLAS_ANTHROPIC_API_KEY` uses a live model.
  **The document text leaves this machine** (ADR-0016): synthetic documents only.
- The worker (`make worker`) refuses to start if the configured provider cannot be built.
- Evaluate: `make eval-extraction` (replay) scores `fixtures/evaluation/extraction-golden-v2.json` using
  `fixtures/ai/extraction-golden-recordings-v2.json`. With `MEDATLAS_AI_PROVIDER=anthropic` the same command scores a
  live model. The opt-in adapter check is `MEDATLAS_LIVE_TESTS=1 ... uv run pytest -m live tests/live`.

## 5. What the evaluation shows, and does not
The replay scores (precision, recall, F1 per kind, assertion accuracy, content accuracy, time accuracy, quote-found rate,
fabricated-citation rate, forbidden facts accepted) are computed from answers a person wrote, some deliberately wrong. They
test the validation, time resolution, and scoring code. **They say nothing about how well any model reads notes.**
`tests/db/test_extraction_golden.py` pins them exactly, so a change that moves them must be re-baselined on purpose. The
conditions M5a measured are held to M5a's own numbers: the fourteen notes of golden set v1 are in v2 unchanged, with their
answers carried over, and the new pipeline must score them exactly as M5a reported. With the replay provider this proves the
deterministic condition path is unchanged; it does not prove that a real model reads conditions as well under the combined
prompt. That needs the live evaluation, which M5b did not run (no key, replay-only closure).

## 6. Limitations
- **Injected orders:** a model that obeys an order in a note by quoting the order's own words produces a fact whose
  evidence is that real text, for a condition or a medicine. Validation cannot tell. It is stored unverified with the exact
  words shown, and the golden set counts it (`injection-quoting-the-order`, `injection-in-medication`). Human verification
  (M6) is the control: a reviewer sees the fact beside the words and can reject it, but nothing prevents such a fact from being
  created, and a reviewer who verifies it has confirmed that the document says those words, which is all `verified` means.
- Wrong attributes (negation, family, timing, certainty), a status the words only seem to suggest, a time attached to the
  wrong result, a non-fact listed as one, and an obeyed injected order pass validation. What is checked is that the words
  are the document's, that each stated text is in its own quote, and that a status has words.
- Ambiguous quotes cost recall by design (`quote_ambiguous`, `time_quote_ambiguous`).
- A time stated in a different input group than the result (a group is 6,000 characters) is unknown to the model for that
  call, so the whole proposal is rejected (`time_unknown_segment`).
- **A fact is one mention in one document version** (ADR-0015, decided 2026-10-14). The same wording at several places in
  one version is one fact with every place as evidence; the exception (ADR-0015 amendment, accepted 2026-10-15) is an observation or a
  medication statement whose **time words** differ, which is a different fact. The same wording in another document of
  the same subject (another visit), or in a later version of the same document, is a different fact. Extracting the same
  version again corroborates. Uploading a corrected file as a new version therefore creates that version's facts again.
  Merging across documents is a later, explicit step.
- A fact's time is the reading of the run that created it. A corroborating run, or a later resolver, never changes it.
- A condition has no time; facts extracted under `extract_conditions` (M5a) have none either and never gain one.
- The Anthropic adapter has been exercised only against a local stub, never the real service. A call (retries included) is cut
  off at a 300-second wall-clock deadline, so with the 90-second socket timeout it takes 390 seconds at most, inside the
  worker's 600-second lease.

## 7. Times and the document date
A time in a document is kept honestly: the words as written, how they were resolved, and what they were resolved against
(ADR-0017). The model quotes the words (`time.quote`, with the date words in `time.expression`); the deterministic
`temporal_resolver` (`extraction/service/temporal_resolver.py`, version recorded on every row) turns them into dates. It has no
clock, no database, and no default.

**The document date** is the date a person records for a version when they upload it (optional, with a precision, "as
recorded", never verified, never read from the text). It is the **only** anchor for a relative time.

Accepted (after Unicode compatibility normalisation, case-folding, collapsing whitespace, and dropping trailing `.`, `,`, `;`,
`:`; an optional leading "about", "approximately", "around", or "roughly" marks the result hedged):

| Form | Example | Result |
|---|---|---|
| ISO date, with an optional leading `on`, `in`, `as of`, `dated` | `2024-03-04`, `on 2024-03-04` | that day (a trailing time of day is dropped: see below) |
| ISO month, year | `2024-03`, `2024`, `in 1989` | that month (first to last day), that year |
| Word dates | `4 March 2024`, `March 4, 2024`, `Mar 2024` | that day, that month |
| `since` + one absolute form | `since 2019`, `since March 2024` | a start and **no end** |
| `today`, `yesterday`, `N days ago`, `a day ago` | `3 days ago` | that day (needs a day-precision anchor) |
| `N weeks ago`, `last week` | `two weeks ago` | the Monday-to-Sunday week containing that day (needs a day-precision anchor) |
| `last month`, `N months ago` | `3 months ago` | that calendar month (needs an anchor of month precision or finer) |
| `last year`, `N years ago` | `last year` | that calendar year (any anchor) |

The prefixes `on`, `in`, `as of`, `dated`, and `since` are read only before an absolute date; there is no `from` (`from 2019` is
unresolved). A trailing time of day (`08:15`, `08:15:30`, or after a `T`) is dropped only after a **full-day** date (an ISO day,
`4 March 2024`, `March 4, 2024`); its digits are not validated. After a month or a year alone, or after a relative expression,
the same text is not in the grammar and the whole expression is unresolved. N is digits (1 to 999) or a word from one to
twenty. Everything else is **unresolved**, with the words kept and nothing
guessed: an ambiguous numeric date (`03/04/2024`), a season, another event as the reference (`on admission`, `after the
surgery`), a duration (`for two weeks`), a month with no year (`in March`), a date that is not real, a year outside 1800 to
2199, text in another language or calendar, a relative time with no document date, and a relative time whose unit is finer
than the document date's precision. A relative expression resolves to the calendar unit that contains the shifted date, so
it never claims more than it says.

A time has a **basis**: `stated_date`, `relative_to_document_date`, `unresolved` (the document states a time that cannot be
placed), or `not_stated` (the document gives none). The last two are different and never merged; both differ from a fact that
was never assessed for time (every condition), which has no temporal row. The row also holds the original words (with their
own located evidence), the resolved bounds and precision, the anchor used, a temporal certainty, and the resolver version.
The original words are the model's wording of the date, checked to occur in the located quote after the normalisation above;
they need not match the source's letter case, whereas the quote is the source's exact words. The temporal certainty is the
model's (`stated`, `hedged`, `unknown`) and code only lowers it: a `stated` certainty is recorded as `hedged` when the
expression resolved and began with a hedging word. Code never raises it, and a hedge in other words ("possibly in 2019") is
the model's judgment, which code does not check.
