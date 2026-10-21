# Terminology files

**One file here is ours; the other lists codes that belong to someone else.** `medatlas-sample-1.json` is synthetic and ours.
`ucum-2.2-s1.json` lists unit codes of the Unified Code for Units of Measure, which is **copyrighted and licensed** (see below), with display
names and spellings that are ours. No licensed *vocabulary* (SNOMED CT, LOINC, RxNorm, ICD) is here. These files are the coding systems
that `make terminology` (`python -m medatlas terminology load`) loads, so the words of facts can be matched to concepts
([`docs/TERMINOLOGY.md`](../../../docs/TERMINOLOGY.md), [ADR-0020](../../../docs/adr/0020-terminology-and-normalization.md)).

| File | System | Kind | What it is |
|---|---|---|---|
| `medatlas-sample-1.json` | `medatlas-sample` v1 | `local_sample` | 47 concepts (conditions, measurements, medicines) with **codes invented for MedAtlas** (`COND-`, `OBS-`, `SUBST-` and a slug) and the synonyms a careful reader would accept. It stands for **no standard**: a match to it says what this file says, never that a standard code applies. |
| `ucum-2.2-s1.json` | `ucum` v2.2-s1 | `external_subset` | 52 common units by their UCUM codes (UCUM 2.2, our subset 1), with display names and spellings written for MedAtlas. No text of the UCUM specification is copied. See *UCUM* below. |

## UCUM: copyright, licence, provenance (ADR-0020, D5)

- **Copyright.** The Unified Code for Units of Measure (UCUM) is © 1999-2024 Regenstrief Institute, Inc. All rights reserved. Its terms are
  the *UCUM Copyright Notice and License* (labelled "Version 1.1, June 2024"): https://ucum.org/license . The same notice is in the
  file's `license_note`, which the Terminology page shows.
- **Not settled.** The licence is a worldwide, no-charge, **revocable** grant with conditions (no adding, deleting, or modifying the Work's
  content; no Derivative Works; a copyright notice and the licence link when the Work is reproduced or distributed in its entirety). It
  does not say whether a file that lists some unit codes with names of its own is within the grant. **No legal review has taken place, and
  nothing here approves sharing this repository, or this file, beyond the project.** This is not legal advice.
- **Provenance.** The 52 codes were **written by an AI agent from general knowledge, not copied from the distribution.** They were then
  compared, as strings, with the list in the official `ucum-essence.xml` (`version="2.2"`, `revision-date="2024-06-17"`; read through a
  subagent), and all 52 were found. That is a comparison of codes with a list; it is **not** a check against UCUM's full grammar and not a
  person's review. The display names and spellings were not compared with anything. The label was `2.1-s1` until this comparison.
- **Do not add more UCUM material** (definitions, descriptions, tables) to this directory without the licence question settled by the
  owner.

**Do not add a licensed vocabulary here** (SNOMED CT, LOINC, RxNorm, ICD), and never write a code from memory: a wrong code that looks real
is worse than a plainly local one. (The UCUM file's codes were written that way and checked afterwards, as said above; that is the
exception to explain, not the pattern to repeat.) A person who is entitled to a subset can load it from a file kept outside the repository with
`python -m medatlas terminology load --file PATH`.

A file is one version of one system and is **immutable once loaded**: changing a concept means raising `version`, because loading changed
content under the same code and version is refused. A file that contradicts itself (two concepts with one code, or two concepts of one
kind sharing a term) is refused before anything is stored. Format and rules: [`docs/TERMINOLOGY.md`](../../../docs/TERMINOLOGY.md).
