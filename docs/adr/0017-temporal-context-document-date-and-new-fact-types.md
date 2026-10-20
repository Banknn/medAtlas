# ADR-0017: Temporal context, the document date, and the observation and medication statement fact types

**Status:** Accepted (2026-10-15), on the project owner's instruction of that date to accept it if its text matched the
implementation, after the text was checked against the resolver, the validator, migrations 0013 and 0014, and the generated
API contract (the corrections that check required are listed at the end). Written as Proposed in M5b on 2026-10-14. On
2026-10-14 the owner approved the **M5b plan** with three decisions it rests on: **D1** (an optional document date with
precision, recorded on `document_version`), **D2** (temporal context stored per revision in `fact_temporal`, with its own
evidence and resolver metadata), and **D3** (closure on replay only, no live provider). It refines ADR-0002, ADR-0003, and
ADR-0015 and changes none of them; the matching amendment to ADR-0015 is recorded there and was accepted on the same date.
How a person will **correct** a time is not decided here: it is deferred to M6 (see *Deferred: corrected times*).
**Amended 2026-10-20** (see *Amendments*): M6 did not build that correction and it stays deferred, and this ADR's promise about a
condition's JSON stands. The amendment changes none of the decisions below.

## Context
M5b extends extraction from conditions to **observations** and **medication statements** and adds honest **temporal
context** to them (ROADMAP, M5b). Four things in the existing design shaped the decisions below:

1. **No document date exists.** DATA-MODEL 3.3 describes "document date as stated in the source", M2 did not build it, and
   `document_version` is immutable. A phrase like "two weeks ago" can only be resolved against an explicit anchor.
2. **DATA-MODEL 3.6 and 3.8 say temporal context is "on the fact", but a fact is immutable** (migration 0012), and a
   correction is a revision (3.7). A date that a reviewer later corrects (M6) could never be stored on the fact itself.
3. **A time may be stated away from the value it belongs to.** In the seeded lab report, "Collected: 2024-03-18" is a
   different paragraph from the table of results, so the evidence for a time cannot be assumed to lie in the value's quote.
4. **ADR-0015 makes a fact one mention in one document version.** The same words at two places are one fact. For a lab
   value that is wrong when the two places belong to different collection dates.

## Decision

### The document date (D1)
- `document_version` gains `document_date date` and `document_date_precision` (`year`, `month`, `day`), both null or both
  set, with the same start-of-period rule as a subject's birth date (migration 0013). It is **recorded by the person who
  uploads**, optional, and set only when the version is inserted (a version is immutable). It is "as recorded", like a
  birth date: nothing verifies it, and the interface says so. Versions that exist now, and versions uploaded without one,
  have none. The service also refuses a date that is not real or is in the future (`invalid_document_date`); that rule is
  not in the database, and the current date is used for it only, never as an anchor.
- Uploading bytes a document already has stores nothing, so it cannot add a date to the existing version; the existing
  version, with its own date, is returned (ADR-0005 and M2 idempotency are unchanged).
- It is **the only anchor** for resolving relative phrases. The upload time, the extraction time, and the current date are
  never used. A date read out of the document text by a model is not used either: an untrusted value must not feed a
  deterministic resolver.

### Temporal context per revision (D2)
- A new table `fact_temporal (fact_id, revision_number, ...)` holds the time of a revision of an **observation** or a
  **medication statement**. In M5b only revision 1 exists (`fact_revision.revision_number` is checked to be 1, migration
  0012), so there is one row per fact. A condition has none: M5b adds no temporal context to conditions, so every shipped
  condition fact, revision, and key is untouched, and condition onset waits until a milestone needs it. The database requires
  the row of revision 1 for the two new types (a deferred check, as for typed detail) and refuses a row for a condition (the
  type is carried by a composite foreign key and a check).
- **Basis** says how the time was obtained, and only the values used exist: `stated_date` (an absolute date the
  document states), `relative_to_document_date` (a phrase resolved against the recorded document date), `unresolved` (the
  document states a time that code cannot place: no anchor, an anchor too coarse, an ambiguous or unsupported form,
  another event as reference), and `not_stated` (the document gives no time). `not_stated` and `unresolved` are different
  facts about the document and are never merged; both differ from "not assessed", which is a fact with no `fact_temporal`
  row (every condition).
- **Bounds and precision.** `start_date` and `end_date` (each nullable, inclusive) and `precision` (`year`, `month`, `day`;
  time of day is not kept). Bounds are period edges: a year-precision start is January 1st, an end is December 31st, and
  likewise for a month. A basis that places a time has at least one bound and a precision; `unresolved` and `not_stated`
  have neither.
- **Provenance of the resolution.** A row records the **phrase** (the date words, see below), the `resolver_version`, the
  **anchor** (date and precision) when one was used, and a temporal **certainty** (`stated`, `hedged`, `unknown`, the
  vocabulary of fact certainty, proposed by the model and unverified).
- **Independent evidence.** The time has its own located quote: a `source_span` and an `evidence_link` with the new role
  `context`, found by the same run, in the same parse, for the same subject (the existing triggers apply). It may lie in a
  different segment from the fact's quote. `fact_temporal` points at that link by a composite foreign key that forces the
  link to belong to the same fact and to have role `context`, and a trigger requires it to come from the run that created
  the revision. A `context` link may exist only as a temporal phrase's evidence in M5b (a deferred check). A fact still
  needs at least one `supports` link. The unique key of `evidence_link` gains the role, because one span can both support a
  fact and be its time.

### The phrase, and the quote that is its evidence
For a time the model gives a **quote** (`time.quote`, with the label of its segment) and an **expression** (`time.expression`),
the date words inside the quote. They are checked differently, and the difference matters:
- **The quote is evidence.** Code locates it exactly as it locates any evidence (ADR-0003): it must occur exactly once in the
  segment, runs of whitespace being the only tolerated difference. The stored span and the `context` link hold the
  **source's own words** at that range.
- **The expression is the model's wording of the date.** Code collapses its runs of whitespace, limits it to 200
  characters, and requires only that it occurs in the quote when both are compared after Unicode compatibility
  normalisation (NFKC), case folding, and whitespace collapse. It is stored as `phrase` as the model gave it (letter case
  kept). It is therefore **not guaranteed to be a byte-exact substring of the source**: it may differ from the source in
  letter case or compatibility form. The exact words are the evidence quote.
- The identity key of an observation or a medication statement uses the expression after the same normalisation
  (ADR-0015, amendment of 2026-10-14).

### The resolver (deterministic code)
- `temporal_resolver` is pure and versioned (`resolver_version` `1`). It takes the expression and the anchor and returns a
  basis, bounds, precision, the anchor used, and whether the words were hedged. It has a **closed grammar**
  (docs/EXTRACTION.md section 7 lists it). Anything outside it is `unresolved`, never guessed.
- **Normalisation.** Before matching, the expression is put in NFKC form, case-folded, its whitespace collapsed, and trailing
  `.`, `,`, `;`, `:` removed.
- **Prefixes.** After an optional leading qualifier (below), one optional prefix is read: `on`, `in`, `as of`, `dated`, or
  `since`. There is no `from`: `from 2019` is `unresolved`. A prefix is meaningful only before an absolute date; before a
  relative form the expression is `unresolved`. `since` gives a start and no end.
- **Absolute forms:** `YYYY-MM-DD`, `YYYY-MM`, `YYYY`, `D Month YYYY`, `Month D, YYYY`, `Month YYYY` (month names in full or
  abbreviated; ordinal suffixes such as `4th` accepted). Years outside 1800 to 2199 are `unresolved`, so a Buddhist Era year
  of today's records is `unresolved` too. A numeric form such as `03/04/2024` is ambiguous and is `unresolved`. An impossible
  date is `unresolved`.
- **Time of day.** A trailing time of day (`HH:MM` or `HH:MM:SS`, after a space or a `T`) is **dropped** only when it follows
  a full-day absolute date: an ISO day, `D Month YYYY`, or `Month D, YYYY`, with or without `since`. Precision then stops at
  the day. The digits of the time are not validated, only their shape. After a month-only or a year-only date, or after a
  relative form, the same text does not match the grammar and the whole expression is `unresolved`. The dropped time is not
  stored in the resolved bounds; the phrase keeps the model's words as it gave them.
- **Relative forms,** only with an anchor whose precision is at least as fine as the phrase's unit: `today`, `yesterday`,
  `N days ago`, `N weeks ago`, `last week`, `last month`, `last year`, `N months ago`, `N years ago` (N is digits or a word
  from one to twenty; "a" and "an" mean one). A relative phrase resolves to the **calendar unit that contains the shifted
  date**, so it never claims more than it says: a day for days, a Monday-to-Sunday week for weeks (day precision), a month,
  a year. A coarser anchor (a month-precision document date and "yesterday") is `unresolved`.
- **Hedging words.** An optional leading `about`, `approximately`, `around`, or `roughly` marks the resolution as hedged.
- **Temporal certainty.** The model proposes `stated`, `hedged`, or `unknown`. Code can only **lower** it: when the expression
  resolves and carries one of the hedging words above, a proposed `stated` is recorded as `hedged`. A proposed `hedged` or
  `unknown` is kept as given. Neither the resolver nor the validator ever raises certainty. An expression that stays
  `unresolved` keeps the model's certainty even if it contains a hedging word, and a hedge in other words ("possibly in
  2019", "circa") is the model's judgment, which code does not check.
- **Unknown stays unknown.** No time is `not_stated`. No anchor with a relative phrase is `unresolved`. The resolver has no
  access to a clock and no default.
- Dates are English forms; other languages and calendars are `unresolved` (document language support is unscheduled,
  ROADMAP section 7).

### The new fact types
- **Observation.** `fact_observation`: `name`, `value_text` (required, as the document states it), `value_numeric` (exactly
  the parse of `value_text` when it is a plain decimal, else null; a check holds the two together), `unit`,
  `reference_range`, `flag`, all text **as stated**. Code checks that the name, value, unit, range, and flag each appear
  in the quote (value, unit, and flag as whole tokens, so `1` is not found in `118` and `g/L` is not found in `mg/L`).
  There is no unit allowlist, no conversion, no normalisation, and no reading of a range or flag: unit normalisation is M7.
  A flag is never computed.
- **Medication statement.** `fact_medication_statement`: `substance`, `dose`, `route`, `frequency`, `status`
  (`taking`, `stopped`, `planned`), and `status_text`, all **as stated**. A statement in a document, never an order. No dose
  is computed, converted, totalled, or checked; the substance, route, and frequency must appear in the quote, and the dose
  as a whole token (`00 mg` is not found in `500 mg`). **A status is stored only with the words that state it**: `status`
  and `status_text` are both set or both null, and the words must appear in the quote as a whole token, so an unstated
  status is null and is never inferred from a heading or from context. A medication with no status words has no status.
- Both carry the shared assertion attributes (polarity, experiencer, modality, certainty) on the revision, like a condition.

### What the database enforces, and what only application code enforces
The two are different guarantees. Nothing below should be read as the database checking more than it does.

**Enforced by the database** (migrations 0013 and 0014, and the 0012 triggers they build on):
- A document date and its precision are set together or not at all, and the date is the first day of its precision's period.
  A version cannot be changed after insertion, so a date cannot be added later.
- The vocabularies of `fact_type`, evidence `role`, medication `status`, and the temporal `basis`, `temporal_certainty`,
  `precision`, and `anchor_precision`; text lengths; the format of `resolver_version`.
- A numeric observation value is exactly the parse of a plain-decimal `value_text`, and is null otherwise. A medication
  `status` and `status_text` are both set or both null.
- The shape each basis requires: `not_stated` has no phrase, evidence, dates, or anchor and certainty `unknown`;
  `unresolved` has a phrase and evidence and no dates or anchor; the two resolved bases have at least one bound, a precision,
  and a phrase and evidence; `relative_to_document_date` also has an anchor, and `stated_date` has none.
- `start_date` is not after `end_date`, and each is a period edge that agrees with `precision`. An anchor's date and
  precision are set together, and the anchor date is the first day of its precision's period.
- A temporal row cannot belong to a condition. Its phrase evidence is a `context` link of the same fact (composite foreign
  key), is the evidence of at most one temporal row (unique key), and was found by the run that created the revision
  (trigger). A `context` link exists only as some temporal phrase's evidence (deferred check). At commit every fact has
  revision 1, the typed content of its type, for the two new types its temporal row, and a `supports` link (deferred check).
- Inherited from 0012 and applying to `context` links too: a stored quote is the exact substring of its segment, the span
  lies in the parse the run read, and the document's subject equals the fact's subject.
- The three new tables are immutable.

**Enforced only by application code** (service, validator, resolver), and covered by tests, not by constraints:
- That the **anchor is the version's recorded document date and precision**. The database requires an anchor of valid shape
  where the basis is relative; `fact_temporal` has no link to `document_version.document_date`, so the database cannot tell
  whether the anchor equals it. The extract stage reads the recorded date and passes it to the resolver.
- That the **phrase occurs in its evidence quote**. The database stores both and compares neither.
- That the **dates and precision are the right resolution of the phrase.** The database checks that they are well formed and
  consistent, not that they follow from the words. Only the resolver computes them, and the resolver version is recorded.
- That the temporal certainty is only ever lowered (above).
- That the observation's name, value, unit, range, and flag, the medication's substance, dose, route, frequency, and status
  words, each occur in the quote.
- That the document date is not in the future, and the rejection of a whole proposal whose time cannot be located.
- That a corroborating run stores no time of its own, and the composition of the identity key
  (the database requires only a unique 64-character hexadecimal key per subject).

### Extraction and the API
- **One prompt, one run.** One prompt `extract_facts` (the first version of that name, the successor to `extract_conditions`
  v1) returns conditions, observations, and medication statements in one reply, because one run uses one prompt version
  (DATA-MODEL 3.15). The run's component changes (`extract_facts`), so a new extraction is a new run beside a finished
  `extract_conditions` run (the unique key includes the component); a run queued under the old component and not yet started
  fails `component_unavailable` and is asked for again.
- **Per-proposal rejection** as before. A time that cannot be located (an unknown segment, a quote not found or ambiguous),
  or whose expression is empty, too long, or not in its quote, rejects **the whole proposal**: the document is not claimed
  to state no time when the model said it did. New reason codes are codes only. The proposal index counts conditions, then
  observations, then medication statements.
- **API.** A fact response is a union discriminated by `fact_type`. An observation and a medication statement add their own
  content and a required `temporal` object. The list endpoint gains an optional `fact_type` filter.
- **Compatibility for conditions.** A condition's JSON is unchanged: `ConditionFactResponse` has exactly the properties and
  the required fields that the M5a `FactResponse` had (compared in the generated contract, and pinned by a test). The
  **generated contract and types change more widely**, and a client generated from it must be regenerated: the schema
  `FactResponse` is renamed `ConditionFactResponse`; the fact list's items and `GET /facts/{fact_id}` are a `oneOf` union
  (with the new `ObservationFactResponse`, `MedicationStatementFactResponse`, `TemporalResponse`, and `TemporalDateResponse`)
  instead of one schema; and the evidence `role`, shared by every fact type, is the enum `supports` or `context` instead of
  the constant `supports` (a condition has no `context` link in M5b, but its generated type admits one). Version responses
  gain `document_date`, and both upload endpoints gain two optional form fields.

## Deferred: corrected times (M6)
**Human-corrected temporal evidence is deferred to M6.** M5b stores the time that extraction found, once, at revision 1, and
nothing in M5b lets a person correct a time or its evidence. This ADR does **not** decide how M6 will store a corrected time,
whether a correction keeps the original phrase and evidence, takes a new phrase, or has no phrase evidence, or how it is
verified. Per-revision storage was chosen so that a correction need not rewrite an immutable row; it does not by itself
make a correction possible.

M5b's constraints do shape that work, and M6 should expect a **new forward migration** (migration 0014 is never edited) that
revisits at least:
1. **Revision-number and creation rules:** `fact_revision.revision_number` is checked to be 1 and `created_by_run_id` is
   required (migration 0012), and the completeness check demands a temporal row for revision 1 only.
2. **Uniqueness on `phrase_evidence_id`:** one evidence link can be the evidence of one temporal row, so a corrected revision
   cannot point at the original revision's link.
3. **The phrase-evidence/run trigger:** it requires the link to come from the run that created the revision, which a
   person-made revision does not have.
4. **Evidence-link extraction-run requirements:** an `evidence_link` must name an `extract` run (migration 0012), and a
   `context` link must be some temporal row's phrase evidence (migration 0014).
5. **The temporal basis vocabulary:** the closed set `stated_date`, `relative_to_document_date`, `unresolved`, `not_stated`
   has no value for a time a person entered or confirmed.

## Consequences
- Every shipped condition, its revision, evidence, and key is untouched, and a re-extraction of an M5a version adds no
  duplicate condition (it corroborates).
- A time is stored per revision, so the original reading stays in revision 1 whatever M6 later adds. How a correction is
  stored is M6's decision (above).
- Repeated values on different collection dates are different facts (ADR-0015 amendment); the same value, quote, and time
  expression at two places is one fact with both places as evidence.
- A fact whose time lies in another input group than the fact is rejected (`time_unknown_segment`), because the model is not
  shown that segment. Groups are 6,000 characters; this costs recall, and the golden set counts it.
- A corroborating run's reading of the time is not stored: revision 1 is immutable and temporal evidence belongs to the run
  that created the revision. A resolver upgrade therefore never changes an existing row.
- A person may record a wrong document date. The resolution shows the anchor it used, so a reader can see it.
- Validation proves where the words are, not that a status, a polarity, or a unit was read correctly (EXTRACTION.md).
- Upload gains an optional field, so the Playbook changes.

## Alternatives considered
- **Temporal columns on `fact`** (the roadmap's wording). Rejected: `fact` is immutable, so a corrected date could not be
  stored without rewriting an immutable row.
- **Nullable temporal columns on `fact_revision`.** Workable, but it cannot tell "not assessed" from "unknown" without
  conventions on null, and it would give conditions columns they never use.
- **A document date read by the model.** Rejected: an untrusted anchor feeding a deterministic resolver.
- **Defaulting a missing anchor to the upload date.** Rejected: it fabricates a time (PROJECT.md, AGENTS.md section 7).
- **Requiring the time inside the fact's own quote.** Rejected: most lab values would have no time.
- **Dropping a time that cannot be located and keeping the fact.** Rejected: it records "no time stated" when the model
  claimed one.
- **A unit allowlist or conversion now.** Rejected: that is terminology and normalisation, M7.
- **Separate prompts per type** (conditions untouched). Rejected: one run would use several prompts, against DATA-MODEL 3.15.

## What would justify revisiting
Condition onset needed by the timeline (M8), a reviewer correcting a date (M6), a need for time of day, a second language of
documents, or evidence that the group boundary rejects too many times.

## Corrections made before acceptance (2026-10-15)
The text written on 2026-10-14 was checked against the implementation, and these statements were corrected:
1. The prefixes are `on`, `in`, `as of`, `dated`, and `since`; the text had listed `from`, which the resolver does not read.
2. Time of day is dropped only after a full-day date, not after any absolute form (it was described as an "optional trailing
   `HH:MM`").
3. Certainty is only lowered, and only for a resolved expression with a hedging word; the text had described the recorded
   certainty as never more certain than the words.
4. The phrase is the model's wording, checked against the quote after normalisation; it had been described as the date
   words "as the document has them".
5. API compatibility now separates the unchanged condition schema from the wider contract change; it had been described as
   "additive for conditions".
6. The database/application split was added; the text had said the database checks "the period alignment" without saying
   that it does not check the anchor against the document date, the phrase against its evidence, or the resolution.
7. The claim that a time "can be corrected by a revision in M6 without touching immutable rows" was replaced by the deferral
   above.

## Amendments

### 2026-10-16: corrected times deferred again, and a condition's JSON stays as accepted (written Proposed; Accepted 2026-10-20)
**Status of this amendment: Accepted (2026-10-20).** Written in M6 on 2026-10-16 as Proposed, taking effect only if the project
owner accepted [ADR-0018](0018-human-verification-decisions-and-corrections.md), which holds the reasoning and the alternatives.
The owner resolved ADR-0018's six decisions and it was accepted on 2026-10-20, so this amendment is accepted with it. Its first
text recorded that M6 had added a member to every fact response; the owner chose in ADR-0018 (D1 = C) not to, so the text was
revised on 2026-10-20 to record that decision instead. It changes none of the decisions above. It records what became of two
statements this ADR made.

- *Deferred: corrected times (M6)* said M6 would plan how a corrected time is stored. M6 did not build it, and the owner chose in
  ADR-0018 (D3 = iii) that it does not: M6 supports no temporal correction. A correction changes the wording and the four
  assertion attributes only, `fact_temporal` is limited by a check to revision 1 (so the database refuses a time row on a later
  revision), and a wrong time has one remedy, rejecting the fact. The five constraints listed above are untouched. This is a
  deferral, not a design: no way of storing a corrected time is chosen, nothing here promises one will be supported, and the first
  milestone that needs it (M8's timeline is the likely one) must decide it in its own ADR or amendment and a forward migration.
- *Compatibility for conditions* said a condition's JSON is unchanged and pinned by a test. **That statement stands.** By
  ADR-0018 (D1 = C) the number of a fact's latest decision is carried on the review endpoints only, so no fact response type, a
  condition's included, gains a member, and the pinning test is not to be relaxed. **Implementation status: aligned on 2026-10-20.**
  The first M6 build had carried `decision_number` as a required, nullable member of the three fact response types and had
  relaxed `tests/api/test_facts_typed.py` to allow it (`M5A_CONDITION_KEYS | M6_ADDED_KEYS`), which departed from this ADR while
  uncommitted and unpushed. That was removed the same day: the three fact response types and the generated contract no longer
  have the member, it is on the review item, and the pinning test is back to exactly the M5a members.
