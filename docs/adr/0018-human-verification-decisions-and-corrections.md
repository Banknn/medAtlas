# ADR-0018: Human verification: decisions, corrections as revisions, and what "verified" means

**Status:** Accepted (2026-10-20). Written as Proposed on 2026-10-16 in M6 and revised the same day after the M6 closure review.
On 2026-10-20 the project owner resolved all six open decisions and this ADR is accepted with them: **D1 = C, D2 = A, D3 = (iii),
D4 = A, D5 = C, D6 = A** (see *Decisions of the project owner*). It refines ADR-0002 and ADR-0015 and changes neither. It defers
**corrected times** a second time (ADR-0017 deferred them to M6; see *Relationship with ADR-0017*), and by D1 = C it **leaves
every fact response as ADR-0017 accepted it**: the number of a fact's latest decision is carried on the review endpoints only.
The code and migration `0015_verification` that implement this ADR were present in the working tree when M6 was started
(uncommitted, no ADR written); this text was written from them and checked against them and their tests **before** D1 was
decided. **Implementation status of D1: aligned on 2026-10-20.** D2, D3, D4, D5 (the file), and D6 are what that code already
did. D1 was not: the first build carried a required, nullable `decision_number` on the three fact response types and relaxed a
pinning test to allow it. On 2026-10-20, in a separate step the owner authorised after accepting this ADR, the code, the
generated contract, and the tests were brought in line with D1 = C (see *API compatibility*); the full `make check` passed.

**Revised 2026-10-16 after the closure review.** The first text (a) did not say that `decision_number` changes the fact JSON
that ADR-0017 promised was unchanged, (b) did not say that the roadmap's "model/prompt/version" requirement was only partly met
(the API did not carry a prompt version), (c) described corrected times as a limit without setting out the alternatives, (d) did
not say that nothing stops a person verifying their own correction, and (e) compared the feedback export with `eval_case` only
in one sentence. This text corrects those, and records one code change made with it: the review item now names the prompt
(*The prompt a reviewer sees*).

**Resolved 2026-10-20.** The owner answered D1 to D6 and accepted the ADR. The text was changed only to record those answers:
the status above; *Who may verify*, *Reviewer feedback as evaluation data*, and *The prompt a reviewer sees* now name the decision
that settles each of them; *API compatibility* now records D1 = C (and, since the same day's alignment step, that the code matches);
*Relationship with ADR-0017* records D3; *Open decisions for the project owner* became *Decisions of the project owner*, with the
rejected options kept as history; and two *Consequences* bullets and *What would justify revisiting* were brought in line. No
implementation, test, migration, or generated file was touched when this was done; the alignment of D1 followed as its own step
(recorded under *API compatibility*), and changed the implementation-status notes in this ADR and nothing else in its decisions.

## Context
ADR-0002 fixes the verification vocabulary (`unverified`, `verified`, `corrected`, `rejected`), says that `verified` and
`corrected` need a `verification_decision` row **enforced by the database**, and that facts are never deleted or overwritten.
DATA-MODEL 3.6, 3.7, and 3.13 describe the lifecycle and the decision record in words, and leave the shape to the milestone.
M5a and M5b built facts that can only be `unverified`, revision 1 only, in rows that nothing may change (migration 0012's
`fact_immutable` trigger refused every update). M6 is the only legitimate path to `verified`, `corrected`, and `rejected`.

Four questions are not answered by the existing documents and are decided here:

1. What legal moves exist between the four states, and how is "the state agrees with the latest decision" made a property of
   the database rather than of the code that writes it?
2. What a correction may change, who writes the revision, and how the original is protected.
3. How two reviewers (or one reviewer clicking twice, or a client that never saw the answer) are kept from corrupting a
   fact's history.
4. What the review queue puts first, and what reviewer decisions become as evaluation data.

## Decision

### The moves
Only an `unverified` fact can be **verified**, **corrected**, or **rejected**. Only a decided fact can be **reopened**, which
returns it to `unverified` and keeps the decision it undoes. A verified fact is reopened before it is corrected: there is no
direct move between two decided states. The same table is in the code (`verification/service/transitions.py`) and in a check
constraint on `verification_decision`, and a test runs every decision from every state through both. `verified` means **a
reviewer confirmed the fact against the document**. It never means the statement is clinically true, and the interface says so.
Nothing verifies automatically: no model confidence, no agreement between runs, no re-extraction, and no code path other than a
request that carries a decision.

### The decision record
`verification_decision (id, fact_id, decision_number, decision, from_state, to_state, revision_number, reviewer_id, reason,
decided_at)`, append-only (update and delete are refused). A decision is **numbered per fact**, one after another, so "the
latest decision" never depends on a clock. It records the state it started from and the one it produced, the revision it is
about, who decided, and the reviewer's own words. A reason (1 to 1,000 characters) is required for `correct` and `reject` and
optional otherwise. The target is a fact, by an ordinary foreign key; a mapping target is added by M7's migration.

### A fact's state is its latest decision's
- `fact.last_decision_number` is new. A **composite foreign key** `(id, last_decision_number, verification_state)` ->
  `verification_decision (fact_id, decision_number, to_state)` ties the stored state to the decision that produced it, and a
  check requires every state other than `unverified` to have a decision. So the database cannot hold a decided state without a
  decision, or a state the decision did not produce.
- Two **deferred constraint triggers** require that, at commit, a fact points at its **latest** decision: a decision cannot be
  recorded without the fact moving onto it, and the fact cannot be moved back onto an old one.
- A decision must start from the fact's current state, be the next number, and concern the fact's **current** revision (a
  `BEFORE INSERT` trigger).
- `fact` may change **only** `verification_state` and `last_decision_number` (the guard compares whole rows, so a column added
  later is protected until a migration says otherwise); it is never deleted. This replaces migration 0012's trigger that
  refused every update.
- The only code that writes the state is `fact_service.apply_decision`, called by the `verification` service inside the
  transaction that records the decision.

### Corrections are revisions
- A correction writes **revision n+1**; revision 1 (the extraction's, exactly as validated) and every earlier revision are
  never changed (the revision tables stay immutable). `fact_revision` gains `created_by_user_id`; `created_by_run_id` becomes
  nullable. A check requires revision 1 to be written by a run and every later one by a reviewer, never both. Revisions are
  numbered one after another, and a deferred trigger requires a revision after the first to have its typed content and to be the
  result of a `correct` decision by the reviewer who wrote it. A revision is the result of at most one correction.
- **What a reviewer may change:** the four assertion attributes (polarity, experiencer, modality, certainty) and the typed
  content of the fact's own kind, sent as the whole content the new revision should have. **What stays:** the evidence (the
  quoted words and where they are), the kind of fact, the origin, and the time (below). The reviewer's words are the reviewer's
  own and need not appear in the quote (that check is for what a model claims); they must be whole texts within the database's
  limits, a medication status comes with the words that state it, and an observation's numeric value is derived by code with the
  extraction's rule (a plain decimal, else none). A correction that says what the current revision already says is refused, so
  a revision always means something changed.
- Reading: a fact's content is the content of its **current (latest) revision**; its origin stays `ai_extracted` and the
  interface shows both that and the correction. The history shows every revision side by side.

### Concurrency and repeats
A decision takes a row lock on the fact (`FOR UPDATE`), so two reviewers take turns, and carries `expected_decision_number`,
the number of the latest decision the reviewer saw (null if none). If the fact has moved on, the request is refused with `409
decision_conflict`, **unless** it is the very request that made the latest decision sent again (same decision, same reviewer,
same reason, same correction content): that is answered with `200` and the decision it made, and applied once. A transition the
current state does not allow is `409 invalid_transition`. The interface sends the number it was shown, so a fact decided
elsewhere is refused instead of overwritten.

### The default view, and the queue
- A **rejected** fact is left out of the default list of a version's facts. `include_rejected` brings it back. A fact read by
  id, the review lists, and the history always show it. The reassignment check counts a fact in any state (unchanged).
- The **review queue** is the `unverified` list. Facts with a reason to look closer come first, then the rest, each group in
  extraction order, with a keyset cursor so a fact decided between pages cannot make a page skip or repeat another. The reasons
  are facts about the stored record, returned with each item so the order can always be explained: the document itself is unsure
  (`certainty_hedged`), does not make it clear (`certainty_unknown`), its time could not be placed (`time_unresolved`), or its
  time is doubtful (`time_uncertain`: a placed time whose own certainty is not `stated`). The model's confidence is never used.
  The other states are listed in extraction order so a decision can be found and reopened.
- Re-extraction never changes a decision. A run that finds a fact again adds its own evidence to it (ADR-0015), in any state,
  and a rejected fact is not made again.

### Reviewer feedback as evaluation data
`python -m medatlas review export --output FILE` writes a new JSON file (it never overwrites one) of the facts a person has
**settled** (`verified`, `corrected`, `rejected`), in a fixed order: for each, the label, the original and the final content,
the time, the quoted words and their paragraph, the component, prompt (name and version), provider, and model that produced it,
and every decision with its reviewer and reason. A reopened fact has lost its label and is not exported. The file says it is
synthetic. It is a local developer export: the API does not serve it, nothing reads it back in M6, and **no evaluation table is
written** (the scorer and the regression gate are M17). Counts are printed, never text.

**How this differs from inserting `eval_case` rows.** The roadmap says reviewer decisions "export as evaluation cases". The
evaluation tables (M4, migration 0009) cannot hold them as they are:

| | `eval_dataset` / `eval_case` (M4) | the reviewer-feedback file (M6) |
|---|---|---|
| what a case is | `case_key` and `input_text` only (at most 10,000 characters); **no expected output** | the model's proposal, the reviewer's final content, the label, the evidence, the time |
| who decided | nobody: no reviewer, no reason, no date | the reviewer, their reason, and the time of every decision, in order |
| mutability | a dataset is immutable and versioned, with a content hash, so a change is a new version | built fresh from the current state each time: a **reopened fact loses its label** and drops out |
| what links to it | `eval_run` (one prompt version, one provider) and `eval_result` (one per case, tied to an AI call) | nothing; no table, no foreign key, no reader |
| text it holds | the case's input | the document's quoted words and their paragraph, and the reviewer's own words |
| where it lives | the database | a file the developer chose, never overwritten, never served by the API |

Inserting would need a new migration (an expected-output representation, label provenance, a rule that each export becomes a new
immutable dataset version, and how a segment longer than 10,000 characters becomes a case), and that is the design work of the
regression gate (M17). The file keeps the data without choosing that design. **Decided (D5 = C):** the file stays as the form of
reviewer feedback for now, and a loader that turns it into an immutable evaluation-dataset version is planned for M17. The loader
is not built and no evaluation table is added. It is recorded as planned work in a dated entry of ROADMAP section 6 (2026-10-20),
which leaves M17's entry in section 5 and the earliest-milestone table unchanged; M17's own plan must pick the loader up or say why
not.

### Who may verify (and the rule that does not exist)
Nothing in the service or the database compares **who verifies** with **who wrote the revision**. A correction is itself a
human-reviewed state (`corrected`, which DATA-MODEL counts as human-verified); to *verify* a corrected fact a reviewer reopens it
(which returns it to `unverified`) and verifies it, and the same reviewer may do all three steps. With one local actor, that is
what happens. `test_the_reviewer_who_wrote_a_correction_can_reopen_and_verify_it` pins this as the **current behaviour**, so that
changing it is a decision that must change a test and this ADR. DATA-MODEL 3.6 states a different rule for `human_entered` facts
(verified only by a user other than `entered_by`); no milestone produces those yet and the rule was never extended to corrections.
**Decided (D4 = A):** a reviewer may verify their own correction under the current workflow. Revisiting that belongs to
authentication and roles (M19), when there is a second identity to compare with.

### Privacy
A reviewer's reason and corrected words are never logged and never appear in an error (a test checks the response bodies and the
log). Every response that carries them is `Cache-Control: private, no-store`. The actor is the local user until authentication
exists (M19); the decision records it.

### The prompt a reviewer sees
The roadmap asks the review screen to show model, prompt, and version information (and AI-ARCHITECTURE 12: "model/prompt
version"). The first implementation showed the pipeline component and its version (`extract_facts 1`), the provider, and the
model, but **not the prompt**: a fact's `producer` has never carried one, and the component name coincides with the prompt name
only because M5b chose one combined prompt and gave its component the same name (ADR-0017). They are different things and the
coincidence is not a contract.

- **Source.** The producing run names its prompt: `processing_run.prompt_version_id` references `prompt_version (name,
  version)`. Migration 0010 requires that column to be non-null exactly for `extract` runs, and a fact's producing run is an
  `extract` run (a composite foreign key), so **every fact has one, enforced by the database**. Nothing is inferred, defaulted,
  or made up, and no migration is needed.
- **What is exposed.** The **name and version only**, on the review item (`ReviewItemResponse.prompt`), as `{name, version}`.
  Never the prompt's text, its hash, its output schema, the rendered input, or any invocation payload (AI-ARCHITECTURE 13.1,
  ARCHITECTURE 4: no raw model input or output in a response). The review screen shows it on its own line, **Prompt**, beside
  **Method** (the component) and **Model** (provider and model), so the four are never merged.
- **What is not changed.** The prompt is **not** a member of a fact (`producer` is unchanged), so ADR-0017's pinned fact JSON is
  not touched a second time, and the facts-of-a-version page does not show it. A reviewer sees it where decisions are made.
- **Also in the export.** `extracted_by` in the feedback export gains `prompt: {name, version}` (the module had always said the
  export held "which prompt and model produced it").
- **Evidence.** A database test with a run whose prompt (`the_prompt`, 7) differs in name and version from its component
  (`extract_conditions`, 1), provider, and model; API tests for both review endpoints and for the absence of a prompt on a fact
  and in its contract; web tests for the row, in English and Thai. **Decided (D2 = A):** the prompt's name and version are shown
  on the review item only. They are not added to a fact's `producer` or to the facts page.

### API compatibility
**Decided (D1 = C): a fact response carries no decision number.** A reviewer's page must say which decision it last saw
(`expected_decision_number`), so the number of a fact's latest decision (or `null` if nobody has decided it) is carried on the
**review endpoints only**, on the review item. `ConditionFactResponse`, `ObservationFactResponse`, and
`MedicationStatementFactResponse` keep the properties they had when ADR-0017 was accepted, so ADR-0017's statement that *a
condition's JSON is unchanged: `ConditionFactResponse` has exactly the properties and the required fields that the M5a
`FactResponse` had, pinned by a test* stays true, and the pinning test is not relaxed. A decision record keeps its own
`decision_number`: it is part of the record, not a member of a fact.

**What the code does (aligned 2026-10-20).** The first implementation did what the rejected option A describes: `decision_number`
was a required, nullable member of the three fact response types, and `tests/api/test_facts_typed.py` had been relaxed to
`M5A_CONDITION_KEYS | M6_ADDED_KEYS` to allow it. That departed from this decision and from ADR-0017, and it was tolerable only
because nothing was committed or pushed. On 2026-10-20 it was brought in line with D1 = C, in a separate step: the member was moved
from the fact response types and their mapper to the review item (`ReviewItemResponse`, read from the domain `Fact` that the review
queries already return, so no query and no migration changed); `useDecisionFlow` and the fake review server now read it from the
review item; the contract was regenerated with `make api-spec` and differs from before only by that move and its descriptions; the
pinning test is restored to exactly the M5a members; and the tests that read the number from a fact now read it from the review
item. New tests prove that no fact response, listed or read by id, and no fact schema carries it, that the review item requires it
(nullable, never absent), and the stale-decision path through the review item. The decision records keep their own number.

## Relationship with ADR-0017: correcting a time (decided: deferred again)
ADR-0017 deferred how a corrected time is stored to M6 and listed five M5b constraints a migration would have to revisit; the
M5b report and the roadmap's next-milestone notes told M6 to plan that migration. The M6 roadmap entry itself says only
"corrections as revisions" and does not name a time. **M6 does not correct a time**, which is smaller than the roadmap's ceiling
and avoids those five changes. This is a second deferral of the same decision, not a decision about how a time should be
corrected. The options were these (decision D3); the owner chose **(iii)**, and (i) and (ii) are kept so that a milestone that
needs a corrected time starts from them:
- **(i)** a revision may carry its own `fact_temporal` row, with a basis for a person-entered or person-confirmed time, which
  needs all five constraints below revisited and a rule for the phrase's evidence;
- **(ii)** a separate table of time corrections beside `fact_temporal`, which leaves the five constraints alone and gives a
  reader two places to look;
- **(iii)** keep rejecting a fact whose time is wrong (what M6 does). **Chosen (D3 = iii).**

What M6 does:
- a correction changes no time and says so in the form ("The time stays as it was read. If it is wrong, reject the fact");
- `fact_temporal` is limited by a check to revision 1, and a later revision has no time row of its own: readers take the time
  of the **latest revision that has one**, which is the extraction's, so a corrected observation keeps the time it was made on;
- the five constraints of ADR-0017 (revision rules, `UNIQUE (phrase_evidence_id)`, the phrase-evidence/run trigger, the
  extract-run requirement on evidence links, the closed `basis` vocabulary) are untouched.

A wrong time therefore has one remedy, **reject the fact**, and the database refuses a time row on any revision after the first
(`fact_temporal_revision_one`). **This ADR does not promise that a corrected time will ever be supported.** It is a limit to be
revisited when a milestone needs a corrected time (M8's timeline is the likely one); that milestone must then choose a storage
design in its own ADR or amendment, and its migration would remove the `fact_temporal_revision_one` check and revisit the five
constraints, with the original reading staying in revision 1.

**ADR-0017's decisions are not edited.** Its text still says the correction is "deferred to M6", and that stays as written. A
dated amendment at the end of ADR-0017, in an `Amendments` section (the convention ADR-0015's amendment followed), records the
second deferral and that its promise about a condition's JSON stands. It was written as Proposed on 2026-10-16 and is **Accepted
(2026-10-20)** together with this ADR. It changes none of ADR-0017's decisions.

## Decisions of the project owner (2026-10-20)
These six questions were open when this ADR was written as Proposed. The owner answered them on 2026-10-20. The rejected options
are kept as history, with what choosing each would have meant. These are design decisions only: they do not by themselves change
code, tests, the generated contract, migrations, or any database. Only D1 differs from the code as it is (see *API
compatibility*).

| # | Question | Decision | What it means | Not chosen (history) |
|---|---|---|---|---|
| D1 | How a client learns the number of a fact's latest decision (`decision_number`) | **C.** Only on the review endpoints (`ReviewItemResponse`) | No fact schema changes, and ADR-0017's promise about a condition's JSON stays literally true. The code does this since 2026-10-20 (*API compatibility*). | **A.** A required, nullable member of every fact response (what the first build did; it relaxed ADR-0017's pinning test and is not safe for a strict validator that rejects unknown members). **B.** An optional member, absent until someone decides (a never-decided fact's JSON would be M5b's, but the schema would still change). |
| D2 | Where the prompt is shown | **A.** The review item only | Name and version on the review item (`ReviewItemResponse.prompt`); a fact's `producer` and the facts page are unchanged. The code already does this. | **B.** Also on a fact's `producer`: both screens, but it relaxes ADR-0017's pinned shape a second time (two members on `FactProducerResponse`, `M5A_PRODUCER_KEYS` relaxed). **C.** Nowhere until needed. |
| D3 | Correcting a time | **(iii).** Keep rejecting a fact whose time is wrong; correct no time in M6 | M6 supports no temporal correction; a correction changes no time, and a wrong time has one remedy, rejecting the fact. No way of storing a corrected time is chosen or promised; a milestone that needs one starts from options (i) and (ii) with its own ADR or amendment and a forward migration. The code already does this. | **(i)** and **(ii)** (above), and building either now. |
| D4 | Whether a person may verify a correction they wrote | **A.** Allow, under the current workflow | Pinned by `test_the_reviewer_who_wrote_a_correction_can_reopen_and_verify_it`; changing it means changing that test and this ADR. Revisit at M19, when there is a second identity. The code already does this. | **B.** Refuse when the verifier wrote the current revision, once there are two identities (it needs roles first; with one local user it would make a corrected fact unverifiable). **C.** Allow but record and show "verified by the author of the correction" (one derived field and a label). |
| D5 | Reviewer feedback as a file or as evaluation tables | **C.** The file now, and a loader planned for M17 that turns it into an immutable dataset version | `python -m medatlas review export` and its JSON file stay as they are; no evaluation table and no loader are added now. The loader is planned for M17 in a dated entry of ROADMAP section 6 (2026-10-20), not built; M17's section 5 entry is unchanged. The code already does the file. | **A.** The file alone, with no plan for a loader. **B.** Evaluation tables now (a migration and a design of expected output, which is the regression-gate work of M17). |
| D6 | May a **verified** fact be corrected directly | **A.** It must be reopened first | The move table has one entry, `unverified`; there is no direct move between two decided states. The code already does this. | **B.** Allow `verified` to `corrected` (it would change the move table in the service, the database check, and the Playbook). |

Two things are decided in code and are **not** presented as options, because the roadmap and the safety rules already settle
them: nothing verifies automatically (ADR-0003, ROADMAP M6 out of scope), and a decision needs a reason for a correction or a
rejection. A third, that a reviewer's corrected words are not checked against the quote (they are the reviewer's own), is stated
under *Consequences*.

## Consequences
- The question "was it verified or corrected, and by whom?" (AI-ARCHITECTURE 13) is answered by `verification_decision` and
  `fact_revision`; all ten provenance questions are now answerable from stored links.
- The database refuses a verified fact with no decision, a state its decision did not produce, a decision from the wrong state or
  number or revision, a second correction of one revision, a revision written by the wrong kind of author, and any change to a
  fact other than its state. Application code decides what is *allowed* and what the reviewer is told; the database holds what
  must be true whatever the code does.
- Migration 0015 changes no existing row: every fact that exists is `unverified` with no decision, as the new constraints
  require (`tests/db/test_verification_upgrade.py` applies 0001 to 0014, writes facts of every kind, applies 0015, and compares
  every row).
- A decision is two writes (the decision, then the fact's state) in one transaction, and the fact points at its latest decision.
  This costs a deferred check but means the current state can be read from the fact alone, without a join.
- A single local actor means "a second reviewer" is simulated in tests (the actor is injected); **nothing stops one person
  from correcting a fact, reopening it, and verifying their own correction** (pinned by a test; accepted as D4 = A). Roles and
  consensus are out of scope (ROADMAP M6).
- By D1 = C the contract adds the review endpoints (with `prompt`, and the decision number, on a review item) and changes no
  existing fact schema, which keeps ADR-0017's promise for a condition. The code matches this since 2026-10-20 (*API
  compatibility*). A client generated from the contract is regenerated by `make api-spec`; one written by hand is
  not told.
- A reviewer sees the prompt that produced a fact, as a name and a version. They do not see what it said: a reviewer who needs the
  text reads the prompt in the repository, where it is authored and immutable by version.
- A reviewer who records a wrong correction cannot delete it. They reopen the fact and correct it again, and the history keeps
  both. This is intended (append-only), not an oversight.
- The model's wording of a time (`phrase`) and a reviewer's correction can disagree with the quote, and nothing re-checks the
  reviewer's words against the document. A verification records that a person looked; it is not a second validation.

## Alternatives considered
- **Derive the state from the latest decision with a view** (no state column on `fact`). Rejected: every fact read would need
  the join, and the "default views exclude rejected" rule and indexes would be on a derived value. The composite foreign key gets
  the same guarantee with a stored value.
- **A mutable fact with an audit log.** Rejected by ADR-0002.
- **Correcting in place**, or **correcting a verified fact directly**. Rejected: the first loses the original, and the second
  would let a verified fact change without passing through an unverified state that the decision history shows.
- **Allowing verify/correct/reject from any state.** Rejected: the diagram in DATA-MODEL 3.6 has one entry (`unverified`) and
  one exit (`reopen`); it keeps "what state was it decided from" meaningful.
- **Ordering decisions by timestamp.** Rejected: clocks tie and move; a per-fact number does neither.
- **Pessimistic concurrency only** (lock, no expected number). Rejected: two reviewers each seeing the same unverified fact
  would silently overwrite each other's judgment in turn.
- **Correcting the time now.** Deferred (above).
- **Writing reviewer feedback straight into `eval_case`.** Rejected for M6: M4's evaluation tables have no expected output
  (DATA-MODEL 3.18), and designing one is the regression-gate work of M17. A file keeps the data without choosing that design.
- **Roles, a second-reviewer rule, auto-verification of "obvious" facts.** Out of scope (ROADMAP M6, ADR-0003).

## What would justify revisiting
A milestone that needs a corrected time (M8; D3); authentication and roles (M19), which change who may decide and add a rule that
a `human_entered` fact is verified by someone else (DATA-MODEL 3.6), and are the point to revisit D4; mappings and relations
reusing the machinery (M7, M14), which extend the decision's target by migration; the evaluation design of M17, which plans the
loader for the reviewer-feedback file (D5) and may want reviewer labels in tables.
