# Terminology and normalization (M7)

How the words a fact uses are matched to standard concepts without replacing them: what is loaded and how, how a wording is
matched, where a model takes part and what stops it from inventing a code, how units are normalized, how a person reviews a mapping,
and what is not built. The design and the owner's answers to its five open decisions (2026-10-21) are in
[ADR-0020](adr/0020-terminology-and-normalization.md), which the owner accepted for D1 to D4 on 2026-10-21, with only the mechanisms and consequences they need (D5, the UCUM licence, and the rest of
the ADR are not accepted and stay `Proposed`; several mechanisms described below, among them the privacy protections, the
terminology digest, the refusal messages, and most checks of a model's reply, are built and kept but are not part of the acceptance; the ADR's *Scope of the
acceptance* lists all of this);
the tables are in [`DATA-MODEL.md`](DATA-MODEL.md) 3.12, 3.13 and 3.14. Everything here is synthetic; none of it is clinical, and no
match is advice.

## 1. What it does

For each fact the model extracted (M5a, M5b), up to four of its wordings can be matched to a concept in a loaded coding system:

| Field | The fact's wording | Matched against concepts of kind |
|---|---|---|
| `condition_text` | a condition's text | condition |
| `observation_name` | what was measured | observation (a measurement) |
| `observation_unit` | the unit as written, if any | unit |
| `medication_substance` | the medicine | substance |

The result is a **mapping**: this wording of this revision of this fact means that concept. It is stored beside the fact, never in it.
**The fact's own words are not changed, and no fact response carries a mapping**; mappings have their own endpoints. A mapping
starts **unverified**, says how it was found (`exact`, `rule`, or `ai_suggested`), and becomes **verified** or **rejected** only when a
person decides so on the Mapping review page. Verified means a reviewer confirmed that the concept fits the wording in the document;
it never means the statement is true.

## 2. What is loaded

Nothing, until a person loads it: `make terminology` (or `python -m medatlas terminology load`) loads the two files the project ships;
`--file PATH` loads another (repeat it for several). Loading is safe to repeat.

| File (in `backend/fixtures/terminology/`) | System | Kind | Holds |
|---|---|---|---|
| `medatlas-sample-1.json` | `medatlas-sample` v1 | `local_sample` | 47 concepts with **invented codes** (`COND-`, `OBS-`, `SUBST-` and a slug): 21 conditions, 17 observations, 9 substances, with synonyms. It stands for **no standard**. |
| `ucum-2.2-s1.json` | `ucum` v2.2-s1 | `external_subset` | 52 units by their UCUM codes (UCUM 2.2, our subset 1), with display names and spellings written for MedAtlas. **The codes are UCUM's, which is copyrighted and licensed; see below.** |

**No licensed vocabulary (SNOMED CT, LOINC, RxNorm, ICD) is in the repository, and none may be added from memory.** A person who is
entitled to a subset can load it from a file kept outside the repository; the system's `kind` and `license_note` say what it is, and
the screens show both.

**UCUM: licence and provenance (ADR-0020, D5; not legal advice).** The Unified Code for Units of Measure is © 1999-2024 Regenstrief
Institute, Inc. and is licensed under the *UCUM Copyright Notice and License* (https://ucum.org/license; it is labelled "Version 1.1,
June 2024"). The licence is a worldwide, no-charge, **revocable** grant that, among other conditions, forbids adding, deleting, or
modifying the Work's content and creating Derivative Works, and asks for a copyright notice and the licence link when the Work is
reproduced or distributed in its entirety. It does not say whether a data file that lists some unit codes, with names of its own, is
within the grant. **That is not settled, and no legal review has taken place.** So the repository is treated as an internal project's:
**nothing here approves sharing it, or the UCUM file, beyond the project**, and the file's `license_note` (shown on the Terminology
page) carries the notice and the link. The 52 codes were **written by an AI agent from general knowledge, not copied from the
distribution**; they were then checked against the official `ucum-essence.xml` (version 2.2, revision date 2024-06-17): 13 are entries of
its table and 39 are built from its entries (with a prefix or a quotient; one also has a braced annotation). That is a check that the
parts exist, **not** a check against UCUM's full grammar, and **no person has reviewed the 52 codes or their names**. Thirteen concepts
also have a display name or spelling that equals a plain unit name in the table. The file has no definitions or descriptions, and the
names were compared only with the table's names and properties, **not** with the text of the specification. The licence notice and the
specification page state the copyright differently (1999-2024 Regenstrief Institute, Inc., and 1998-2024 with the UCUM Organization). The page
about a review of the licence could not be read (the official repository's README announces such a review; its outcome is not known), so it
is not known whether the terms will change. Evidence and the questions to put to a licensing adviser:
[`reviews/M7-ucum-licence.md`](reviews/M7-ucum-licence.md).

### 2.1 The file format

One file is one version of one system:

```json
{
  "system": {
    "code": "my-system",            // lower case; with the version, identifies the system
    "version": "1",
    "name": "A readable name",
    "kind": "local_sample",         // or "external_subset"
    "license_note": "Who may use this, and on what terms."
  },
  "concepts": [
    { "code": "C-1", "display": "Fever", "domain": "condition", "synonyms": ["pyrexia"] }
  ]
}
```

`domain` is `condition`, `observation`, `substance`, or `unit`. A code is printable ASCII without spaces (at most 100 characters); a
display text and a synonym are at most 200. Unknown members are refused.

### 2.2 What loading checks, and what it never does

- **Idempotent and append-only.** The same file again changes nothing. A file under a loaded `(code, version)` with **different
  content is refused**: a mapping may already point at one of its concepts, so a change is a new version.
- **A file that contradicts itself is refused whole**, before anything is written: two concepts with one code; a term listed twice for
  one concept; or two concepts of one kind sharing a term, because a match would then be a choice between them. (A code that reads the
  same as the display text is one term, not a repeat.)
- **Loaded rows never change.** The database refuses an update or a delete of a system, a concept, or a term.
- **Only the latest loaded version of each system is used** for matching and shown to a model, so two versions of one system cannot
  make every wording ambiguous. Mappings keep pointing at the concept they were made with.
- Nothing a model says can add a system, a concept, or a term.

## 3. How a wording is matched

### 3.1 The comparison

A wording is compared with the terms of the concepts of the field's kind in this form: Unicode compatibility form, case-folded, runs
of whitespace collapsed to one space (for a **unit**, all whitespace removed, because a unit has no meaningful space: `mm Hg` and
`mmHg` are one unit). Nothing is stemmed, translated, abbreviated, or guessed. An abbreviation matches only if the file lists it as a
synonym of one concept. The terms of a concept are its display text, its code, and its synonyms.

| Outcome | When | Result |
|---|---|---|
| `exact` | the wording is a concept's display text or code | a mapping |
| `rule` | the wording is a synonym the file lists for exactly one concept | a mapping |
| ambiguous | more than one concept has the wording as a term | **nothing is mapped** |
| none | no concept has it | left for the model (conditions, measurements, medicines) or unmapped (units) |

If these rules ever change, stored terms no longer match: the effect is a wording that finds nothing, never a wrong match, and the fix
is to load the system again as a new version. `tests/unit/test_terms.py` pins the rules.

### 3.2 When a model is asked

Only for a wording the rules did not match, and only for **conditions, measurements, and medicines**. A unit is a small closed set, so
rules alone cover it. The prompt (`suggest_concepts` v1, authored in `extraction`) shows the model:

- **every concept of that kind** in the current systems, one line each (`system | code | name`), at most 300 (more fails the run
  `limit_exceeded` rather than show part of the list);
- up to 40 distinct wordings, each with a label (`[w1]`), one per line, **as data**. A wording is shown once however many facts use
  it, and the characters `<` and `>` are removed from the copy shown, so a wording cannot close the data marker. The stored words are
  never changed. **The note itself is never sent.**

It must answer `{"matches": [{"item": "w1", "system": "...", "code": "..."}, ...]}`, with `null` for both when no listed concept
names the wording. It is told that returning `null` is better than guessing.

### 3.3 What is checked in the model's answer

The answer has been parsed and validated against the schema (the usual one retry with the codes of the problem, never its words). Then
each match is judged on its own, so one bad match does not discard the good ones:

| Layer | Reason code | Meaning |
|---|---|---|
| evidence | `unknown_item` | a label it was not shown (a fabricated reference) |
| domain | `duplicate_item` | a label answered twice |
| domain | `incomplete_concept` | a system without a code, or a code without a system |
| domain | `concept_not_found` | the pair is not a concept in the list it was shown (**a code it made up**) |

A rejected match is **discarded and counted**: the run's `proposals_rejected`, and a row in `ai_invocation_rejection` by position and
reason code. It is never stored, shown, or looked up elsewhere. "No concept" is an answer, not a rejection; the wording stays
unmapped. **A valid code can still be the wrong one** (the nearest concept, a broader one): validation cannot know, so it is stored
`unverified` and a person decides. The golden evaluation (section 7) shows how often that happens for the recorded replies it uses.

### 3.4 The stage

`POST /documents/{d}/versions/{v}/normalize` queues a `normalize` run (`202`; `200` once done; `409` if no terminology is loaded,
the document has no subject, or the version has no facts; `503` if no model is configured) and the worker (`make worker`) does it:

1. **prepare**, with no transaction open: read the current wordings of the version's facts that are not rejected and have no mapping
   yet; match by rules; ask the model about what is left; validate;
2. **commit**, in the transaction that marks the run `succeeded`: store the mappings, `unverified`. A run is all or nothing: if any
   batch gets no usable reply, nothing is stored.

A wording that already has a mapping is never redone or overridden, and a decision is never touched. The run's summary reuses the
extraction's columns: `proposals_accepted` is the mappings it made (including any another run had made first), `proposals_corroborated`
those, and `proposals_rejected` the model's matches that were discarded.

**What asking again means.** A run is identified by stage, version, component, provider, and model, and its component version carries
a digest of the terminology in use **and of the wordings it would read** (which facts, not rejected, at which revision). So the same
request with the same code, model, terminology, and facts returns the run that exists, and a request after a system was loaded, or
after a fact was corrected, rejected, or reopened, queues a new run that maps what is still unmapped. The worker runs a request only if the
identity it was queued under still holds: the code version, the provider and model, the terminology digest, the wordings digest, and the
stored prompt. If any one differs when the run is executed (another model or an edited prompt, an update, terminology loaded, or a fact
corrected, rejected, reopened, or added after the request), the run fails `component_unavailable` before any model call, stores nothing,
and is not retried by itself; the screen says "The model, prompt, terminology, or facts have changed since this run was queued, so nothing
was matched." and **Try matching again** is a new request under what exists then, which can still fail for another reason. A fact
corrected after it was normalized is normalized again the same way: its new wording gets a new mapping and the old one stays, labelled
with its revision.

## 4. Units

A unit wording is matched to a UCUM concept by the rules. For a unit mapping onto a UCUM unit that the table below converts, the
mapping response also carries `quantity`: the fact's stated number, multiplied by an **exact decimal factor**, in the canonical unit of
its dimension, **with what it was computed from**: `source_value` (the number as the document states it) and `source_unit` (the code of
the unit concept the wording was mapped to), so a screen shows "90 mg/dL = 0.9 g/L" and not the result alone. The fact's own number
and unit are never replaced. It is **computed when read and never stored**, and it is only as reliable as the unit mapping behind it
(an unverified mapping gives an unverified conversion, and the mapping's state is shown beside it). **A mapping a reviewer rejected
has no `quantity`**: they said the unit does not fit the wording. A number that is not a plain decimal (`<5`, `5-6`), a unit that is
already canonical, a unit outside the table, and a result that cannot be written exactly all give no `quantity`.

| Dimension | Canonical unit | Also converted |
|---|---|---|
| mass concentration | `g/L` | `mg/L`, `ug/L`, `g/dL`, `mg/dL`, `ug/dL`, `ng/dL`, `mg/mL`, `ug/mL`, `ng/mL`, `pg/mL` |
| amount concentration | `mol/L` | `mmol/L`, `umol/L`, `nmol/L`, `pmol/L` |
| cells per volume | `10*9/L` | `10*3/uL`, `10*6/uL`, `10*12/L`, `/uL`, `/mm3` |
| mass | `g` | `kg`, `mg`, `ug`, `[lb_av]` |
| length | `m` | `cm`, `mm`, `[in_i]`, `[ft_i]` |
| volume | `L` | `dL`, `mL`, `uL` |

**Conversions never cross a dimension.** Mass concentration (`mg/dL`) is not converted to amount concentration (`mmol/L`): that needs
the molar mass of the substance measured, which is knowledge about the substance, not the unit, and a guess would be a wrong number
that looks right. The 16 other units in the file (`%`, `mm[Hg]`, `Cel`, `[degF]`, `/min`, `U/L`, `[IU]/L`, `meq/L`, `mosm/kg`, `kPa`,
`mmol/mol`, `mL/min/{1.73_m2}`, `s`, `min`, `h`, `d`) are mapped and left as stated, each with the reason in
`terminology/service/unit_conversion.py`. A unit added to the file must either convert or say why not (a test fails otherwise), and the
table is keyed by UCUM codes, so it applies only to concepts of the `ucum` system. `UNIT_TABLE_VERSION` changes with the table.

**A code being in the table does not make its factor right.** `tests/unit/test_unit_conversion.py` derives every factor a second
time, without reading the table: each code is taken apart into SI prefixes and atoms (the litre as a cubic decimetre; the
international inch, foot, and avoirdupois pound), reduced to a magnitude and a dimension, and the table's factor must equal the
ratio to the canonical unit **and** the dimension must be the same. It relies on those definitions, not on the official UCUM table.

## 5. API

| Endpoint | Purpose |
|---|---|
| `GET /terminology/systems` | the loaded systems (kind, licence note, concept count) |
| `GET /terminology/concepts?q&domain&system` | look concepts up by code, name, or synonym (paged) |
| `POST /documents/{d}/versions/{v}/normalize` | queue a normalization (section 3.4) |
| `GET /documents/{d}/versions/{v}/mappings` | a version's mappings, in fact order (rejected ones, and those of rejected facts, only with `include_rejected`) |
| `GET /facts/{id}/mappings` | every mapping of a fact, of every revision, latest first |
| `GET /review/mappings?state&field` | the queue (`unverified`) or another state; a model's suggestions first, then synonyms, then exact matches |
| `GET /review/mappings/{id}` | one mapping with the fact and its evidence, `decision_number`, and (for a model's suggestion) the prompt's name and version |
| `POST /mappings/{id}/decisions` | `verify`, `reject` (reason required), or `reopen`, with `expected_decision_number` |
| `GET /mappings/{id}/history` | every decision, oldest first |

The decision number is on the review item only, as for facts (ADR-0018 D1). Responses that carry a fact's wording or a reviewer's
words are `private, no-store`, and neither reaches an error or a log.

## 6. Reviewing a mapping

The Mapping review page lists mappings by state, shows the fact, the matched concept, and the paragraph of the document the fact points
to, with the cited words marked, then how it was found, the decision, and the history. A reviewer can **verify** a mapping that fits,
**reject** one that does not (a reason is required; the wording then stays unmapped), or **reopen** a decided one. **There is no way to
pick another concept** (ADR-0020, D1). A decision never changes the fact it is about.

**The limitation to know about (D1).** There is one mapping per wording of a revision of a fact, and normalizing never overrides or
repeats an existing mapping, rejected or not. So **after a mapping is rejected, that wording of that revision cannot be mapped again**,
whatever model is asked and whatever is loaded afterwards. The way to a new mapping is a **new revision of the fact**: a reviewer
corrects the fact's words (fact review), and the next *Match terms* maps the new words. The rejected mapping stays, labelled with its
own revision. Reopening a rejected mapping returns it to `unverified`; it never changes its concept.

**Mappings and corrected facts (D2).** A mapping stays attached to the revision it was made for and is never moved. Each mapping
carries `revision_number` and the fact's `current_revision_number`; where the first is lower, the lists and the review page mark it
**Earlier revision** with a sentence ("Made for revision 1 of the fact. The fact has since been corrected (now revision 2)…"), so it is
not mistaken for a mapping of the fact as it stands.

## 7. Evaluation

`make eval-mapping` (`python -m medatlas eval mapping`) scores matching on 48 invented wordings with a hand-authored answer key
(`backend/fixtures/evaluation/mapping-golden-v1.json`): rules (display text, code, synonym, spacing and case, the micro sign), wordings
in Thai, a recorded "model" that chooses rightly, abstains, or goes wrong (a concept that does not fit, a code that is not in the list, a
system that is not loaded, a system without a code), wordings that try to instruct the model or close its data marker, and units. It
runs the same function the stage runs, and checks its own key (each expected concept is loaded and of the right kind; a wording the
key leaves to the rules must be mapped by them, by the method it names). With the recorded model it reports **mapping accuracy** (of
the mappings made, the share that are right), **recall**, **wrong** and **mapped although the key wants none**, **the invalid-code
rate** (of the concepts the model named, the share that were not in the list), and a line per wording. The scores describe the
deterministic layers on hand-authored replies, **not any model**; run it with a real provider to measure one. Format and numbers:
[`EVALUATION.md`](EVALUATION.md).

## 8. Privacy and limitations

- With a real provider the **wordings of facts leave the machine** (never the note). Use only synthetic documents (ADR-0016).
- The local sample is not a standard. Mapping to it demonstrates the mechanism and its safety properties, not interoperability.
- Matching is exact or by listed synonym. A wording that is more specific or more general than every concept stays unmapped unless a
  model chooses, and a model's choice is a suggestion.
- At most 300 concepts of a kind can be shown to a model; a larger vocabulary needs retrieval (M12 and later).
- A mapping is not corrected (D1), a corrected fact is not remapped until the version is normalized again (D2), and a unit is never
  put to a model (D3). **A rejected mapping blocks its wording for good at that revision** (section 6).
- No hierarchy, no relations between concepts, no cross-system mapping, no FHIR code system handling, no terminology server
  (roadmap M7 "out of scope").
- The Thai strings added in M7 are unreviewed.
