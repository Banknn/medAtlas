# ADR-0021: Procedure and event facts, and the timeline

**Status:** **Accepted (2026-10-22).** Written as Proposed on 2026-10-22 in M8, with six decisions (D1 to D6) put to the project owner. On
2026-10-22 the owner **accepted all six**, with wording revisions to D2, D3, D5, and D6, and approved two follow-ups, F1 and F2 (see
*Decisions of the project owner*). The text below was revised to say what the owner approved; the code and migration
`0017_procedure_event` that implement it were written and tested before the acceptance, and F1 and F2 were brought into the code, the
interface text, and the tests the same day. **The acceptance says nothing about how a real model behaves**: every test of extraction in this
ADR runs on recorded or simulated answers, and the live evaluation has never been run (M5b D3). It refines ADR-0002, ADR-0015, ADR-0017, and
ADR-0018 and changes none of them.

## Context
M8 adds two fact kinds, `procedure` and `event`, and a timeline that shows a subject's facts along time "honestly representing
precision and uncertainty" (ROADMAP, M8). Four things in the accepted design shaped what follows:

1. **A fact's time is stored per revision in `fact_temporal`, and only for observations and medication statements** (ADR-0017). A
   timeline is a read of facts' times (DATA-MODEL 3.8), so the two new kinds need a time, and the conditions already stored have none.
2. **Conditions are never read for a time** (ADR-0017 deferred condition onset: "needed by the timeline (M8)" is its first reason to
   revisit). Adding one would change a condition's content and its identity, and no stored condition could ever gain it (a re-extraction
   corroborates and stores no time, ADR-0017).
3. **A time is not corrected** (ADR-0018, D3 = iii). The owner chose that no design for it is promised and that M8's timeline "must
   decide a storage design in its own ADR" *if it needs one* (ROADMAP section 8).
4. **A model's reply is judged proposal by proposal, and recordings are keyed by the rendered prompt** (ADR-0003, ADR-0014). A new kind is
   a new prompt version, and every recording must be re-keyed.

## Decision

### The two kinds
- **`procedure`**: what a document says was done, is planned, or was not done or declined (an operation, a biopsy, an imaging study, a
  treatment given). **`event`**: what a document states in the course of care (an admission, a discharge, a transfer, a visit). Neither
  is a condition, a measurement, a medicine, a diagnosis, or an order. A planned procedure is information a document gives, never an
  order or a schedule, and the interface says so.
- **Extracted content is the document's words and nothing else** (D3). A reviewer's correction is the reviewer's own words, which need not
  appear in the quote (ADR-0018, accepted). `fact_procedure (fact_id, revision_number, fact_type, procedure_text)` and
  `fact_event (fact_id, revision_number, fact_type, event_text)`, each 1 to 500 characters, keyed by revision like every typed table, with
  the kind carried by a composite foreign key. **Not built:** a body site, an event kind (encounter, admission, ...), a location. A body
  site and a location have no reader in M8, and a kind chosen by a model is an interpretation that would need its own rule (as a
  medication status needs its words). They are added by migration when something reads them. **Whether a procedure was done or is
  planned is the revision's `modality`** (`actual`, `historical`, `planned`, `hypothetical`), which already exists; a second column would
  say it twice and could disagree.
- **Both carry the shared assertion attributes and a certainty** on the revision, like the other kinds, and both are corrected like
  the other kinds: a reviewer sends the whole content of the new revision (the words and the four attributes), the original stays as
  revision 1, and the evidence, the time, and the kind do not change (ADR-0018).

### Their time
- **Both are read for a time exactly as an observation or a medication statement is**: a `fact_temporal` row per revision (migration 0017
  widens the type check to four kinds, and the commit-time completeness check now requires the row for them), with the same four bases
  (`stated_date`, `relative_to_document_date`, `unresolved`, `not_stated`), the same evidence for the phrase (a `context` link), and the same
  deterministic resolver, **unchanged**. A document with no time for a procedure has a `not_stated` row; an unknown time stays unknown.
- **The resolver is not extended.** "From 2019 to 2021" and "after the surgery" stay `unresolved`. An admission and a discharge are
  two events, each with its own date. Intervals between facts, and "expanded date resolution", are M15 (ROADMAP section 3).
- **A condition still has no time** (decision D1). On the timeline it is off the line with the reason `not_read`.

### Extraction
- **One prompt, five kinds**: `extract_facts` **v2**, a new immutable version of the same name (v1 stays in the database as the record of
  what M5b runs asked). Its data-handling paragraph, label paragraph, and the condition, observation, and medication sections are v1's word
  for word (tests pin it); its opening, TIME introduction, "List each" line, and reply-format line are reworded for five kinds, and its
  PROCEDURES and EVENTS sections are new. The reply has five lists, **all required** (a missing list is a schema error, as before).
  The pipeline component is `extract_facts` **version "2"**: a new extraction of a version extracted under version "1" is a **new run beside
  the old one**, and a run queued under "1" and not yet started fails `component_unavailable` and is asked for again.
- **Identity.** A procedure's and an event's key each have an envelope tagged with their type, over the subject, the document version, the
  normalised text, the four attributes, the normalised quote, and the normalised time expression, like an observation's (ADR-0015
  amendment). **The keys of the three older kinds are unchanged byte for byte** (literal hashes are pinned for all of them). So extracting
  an older version again under v2 **corroborates** the conditions, observations, and medication statements it already has **when the model
  gives the same proposal**, and **creates** the procedures and events it did not have; no stored fact is touched, and no decision, revision, or
  correction is changed (tested through the real v2 stage: `test_reextraction_across_prompt_versions.py`). **A fact's identity is the whole
  original proposal**: if the model gives the same sentence with a different attribute (a different certainty, say), that is a different
  proposal and becomes **a new fact beside the existing one, never an edit of it**, and a reviewer sees both. That test uses recorded answers; it
  does not establish how a real model will behave.
- **Validation** is the existing layers: the evidence layer (segment shown, quote found exactly once; and the same for the time's quote)
  and a domain layer (the text is not empty, at most 500 characters, and appears in its own quote; the time's expression appears in its own
  quote). New reason codes (`empty_procedure`, `procedure_too_long`, `procedure_not_in_quote`, and the same three for an event) are codes
  only. Rejection indexes count conditions, observations, medication statements, then procedures, then events, so the older kinds keep
  the indexes they had.
- **Evaluation.** Golden set v3 is golden set v2's twenty-nine notes unchanged plus thirteen new notes (procedures done, planned, declined,
  hypothetical; events with stated, relative, and unplaceable times; a time in another paragraph; a medicine and a result mistaken for
  procedures; injection; fabricated citations; Thai; nothing to find). A note annotates the kinds it lists, and **a note written before M8
  annotates the first three, so a procedure found in it is not marked wrong**. The M5a and M5b numbers are held to the digit over their
  own notes (tests), so adding the two kinds is shown not to move the three that existed.

### The timeline
- **A read, not a stored thing** (DATA-MODEL 3.8). A `timeline` module with a service and a controller, and no table and no repo of its
  own: the one ordering query is in the `fact` repo (`list_chronologically`), the module depends on `fact` and `subject` only, and no module
  depends on it (tests). `GET /api/v1/subjects/{subject_id}/timeline`.
- **Placement.** A fact is **dated** when its time was placed by a stated date or by the recorded document date and has at least one bound;
  otherwise it is **undated**, with exactly one reason, never merged: `not_stated` (the document gives no time), `unresolved` (it gives
  words that could not be placed), `not_read` (this kind of fact, a condition, is not read for a time).
- **Order.** Dated facts first, by the start of their period (by the end when only that is known), then by the end (an unknown end last),
  then the order extracted; then the undated facts in the order extracted. **The order says when documents state that things happened. It
  says nothing about cause, and nothing about care** (the API's description, the page's introduction, and the Playbook say so).
- **Precision.** A date keeps the precision it was stated with (`{value, precision}`): a year is the whole year, a month the whole month,
  and nothing is drawn or worded as a more precise day. A start with no stated end is **open**: it is neither given an end nor drawn as
  lasting until today.
- **Filters.** `fact_type` (repeated), `verification_state` (repeated; the default is everything but `rejected`, DATA-MODEL 4.4), `date_from`
  and `date_to`. **A date range keeps the dated facts whose stated period overlaps it, a bound a fact does not have being open, and never
  removes an undated fact** (it is neither inside nor outside a range, and hiding it without saying so would be a silent loss). **A period with no stated end is
  treated as continuing after its start for this filter, because the document does not say it ended** (F1): "since 2019" is kept for any range
  from 2019 on, and the filter's hint, the API's description, and the Playbook say so. The mark and the entry still say "no end stated"; the
  filter's treatment is not a statement that the thing continued. **There is no
  origin filter**: `ai_extracted` is the only origin, so a filter on it would be dormant (ROADMAP section 3); every item shows its origin.
- **Size.** At most `limit` (default and maximum 500) facts are returned, with `total` (how many matched) and `truncated`; there is no
  cursor, because a new fact can fall anywhere in time order and an offset would skip or repeat. The interface says when the list was cut.
- **Every item is the fact exactly as the facts endpoints return it** (a `FactResponse`: origin, state, certainty, assertion attributes,
  producer, evidence) with its placement and the document it was found in, so a timeline can never show a fact stripped of what it is.
- **The interface.** One page per subject, `/subjects/:id/timeline`, reached from the subject page. The filters are one row above everything
  they scope and are kept in the address. The **overview** (lanes by kind, a dot for a day, a bar as long as the month or year named, an
  open end drawn as a dotted stub, a mark's fill showing its state, hollow until a person confirms) is **a pointer aid and is hidden from
  assistive technology**; **the list below it is the same facts in words and the way to read them with a keyboard or a screen reader**
  (every state is an icon and a word). Marks light their list entry and the reverse; pressing a mark moves to its entry. Marks that fall
  together are stacked up to four rows; past that they overlap and the page says so. **The axis has no label of its own** (F2): its ends are the
  data with a little air, which no document dated, so naming them to the day would claim a precision nobody gave; its ticks are calendar
  boundaries and are labelled as such.

### What the database enforces, and what only application code enforces
**By the database** (migration 0017): the fact types admitted; the text lengths of the two content tables; the content table of each kind
carries its kind by composite foreign key (a table cannot hold another kind's fact); a procedure and an event each have their content and
their temporal row, and a corrected revision of either has its content, checked at commit; a temporal row may belong to four kinds and not
to a condition; the two new tables are never updated or deleted. **Only by application code**: that the text appears in its quote, that the
time's words appear in their quote, that the time is the resolver's, the placement and order of the timeline, and the filters.

## Decisions of the project owner (2026-10-22)
The six decisions were written as built and put to the owner on 2026-10-22 with a recommendation each. The owner **accepted all six** and
approved two follow-ups. The wording below is what the owner approved; where it differs from what was proposed, the difference is stated.

- **D1. A condition has no time in M8: Accepted.** Conditions stay off the timeline's line with the reason `not_read`, so the timeline's first
  screen for a record that is mostly conditions is mostly the "not placed in time" section. The alternative, condition onset (a time on a
  condition), changes a condition's content, needs a new extraction to reach any condition that exists, and cannot reach those already stored.
  Revisit when a reader needs onset.
- **D2. A time is still not corrected: Accepted, with revised wording.** ADR-0018, D3 stands and no storage design is chosen. A wrong time on the
  timeline has one remedy, rejecting the fact, and **the correction form says the time stays as it was read** (as proposed, this sentence said
  that "the interface says what a corrected fact's time is", which is more than the interface says). The cost: a fact whose wording is right and
  whose date is wrong is lost from the line.
- **D3. Content is the words only: Accepted, with revised wording.** No body site, no event kind, no location. **What is extracted is the
  document's words and nothing else; what a reviewer corrects is the reviewer's own words** (see *The two kinds*).
- **D4. The resolver is not extended: Accepted.** Date ranges and forward-looking times ("in six weeks") stay `unresolved`. No correctness
  defect of the resolver was found that would need a separate decision.
- **D5. No origin filter, and a list cut at 500 without a cursor: Accepted, with a note.** The cap of 500 stays as built. **Pagination of the
  timeline is to be reviewed when M10 brings data in volume.** (What a timeline leaves out, for the record: facts a reviewer rejected, unless
  asked for; dated facts outside a chosen date range; and facts past the 500th, which the answer says with `total` and `truncated`. The first
  is the default-view rule of DATA-MODEL 4.4, not part of D5.)
- **D6. Prompt `extract_facts` v2 and component version "2": Accepted, with revised wording.** Extracting an existing version again makes a
  new run. **When the model gives the same proposal the fact is corroborated; when an attribute differs, a new fact may appear beside the
  existing one, which is not an edit of it.** The tests do not establish the behavior of a real model (see *Extraction*, *Identity*).
- **F1 (approved): a period with no stated end is treated as continuing after its start for the date filter**, because the document does not say
  it ended. The filter's hint (Thai and English), the API's description, and the Playbook say so. The marks and entries keep saying "no end
  stated".
- **F2 (approved): the overview's axis carries no label of its own**, so the interface does not name a day that no document gave.

## Consequences
- Nothing stored changes: every fact, revision, time, evidence link, decision, and mapping that exists is untouched, and a populated 0016
  database upgrades without changing a row (tested).
- Every recording is keyed by the rendered prompt, so all were re-keyed (the demonstration recordings, and golden set v3's from v2's);
  the answers are carried over with two empty lists added. Golden set v1 and v2 and their recordings stay unchanged as baselines and are not
  replayed.
- The seeded documents now yield procedures and events with the default (replay) provider, so a demonstration has something to draw.
- A planned procedure, like a medication statement, is read-only information; no code can turn either into an order.
- The review queue and its reasons, the feedback export, the history, and the mapping stage (which ignores the new kinds: they have no
  mappable wording) work for the new kinds unchanged.
- Validation proves where the words are, not that a modality, a polarity, or a kind (procedure versus event versus condition) was read
  correctly (EXTRACTION.md, limitations).
- **Extracting an older version again can leave a near-duplicate**: a changed attribute is a new fact beside the old one (D6). Nothing merges
  facts across proposals, and no speculative identity matching was added to hide this.

## Alternatives considered
- **Temporal columns on the two content tables.** Rejected: `fact_temporal` already holds a time per revision with its evidence and
  resolver version, and a second place for times would have two rules.
- **An `event_kind` and a `body_site` column.** Rejected for M8 (D3): no reader, and a model-chosen kind is an interpretation.
- **A stored timeline table or view.** Rejected: DATA-MODEL 3.8 says a timeline is a query; a stored copy could disagree with the facts.
- **Cursor pagination of the timeline.** Rejected: order is by time, not by arrival, so an offset cursor skips and repeats as facts are
  added; a cap with `total` and `truncated` says honestly what was returned.
- **Defaulting an undated fact to its document's date.** Rejected: it fabricates a time (PROJECT.md, AGENTS.md section 7). A document's
  recorded date is the *anchor* for relative phrases (ADR-0017), not the time of what the document mentions.
- **A single "undated" group.** Rejected: "the document gives no time", "the document gives words that could not be placed", and "this
  kind is not read for a time" are different facts about the record (ADR-0017) and a reader acts differently on each.
- **Making the overview the primary reading path.** Rejected: a picture of up to 500 marks cannot be read with a keyboard or a screen
  reader; the list is complete and the overview is an aid.

## What would justify revisiting
A reader who needs a condition's onset (D1), a need to correct a time (D2), a second origin, so that a filter on it would not be dormant
(D5), a timeline over more facts than 500 in one view, which **M10's generated data is expected to bring and which the owner asked to be
reviewed then** (D5), intervals between facts (M15), or evidence that the five-kind prompt reads the
older three kinds worse than v1 did (the live evaluation, which has never been run: M5b D3).
