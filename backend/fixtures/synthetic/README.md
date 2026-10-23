# Synthetic fixtures

**Everything in this directory is synthetic.** It was written by hand for testing and demonstration.
No real person, patient, clinician, hospital, or record was used as a source. Names, identifiers,
dates, places, and clinical details are invented, and any resemblance to a real person or event is
coincidental. Nothing here is medical advice, and nothing here may be replaced with real data
(see `AGENTS.md`, "Synthetic data only").

Every document also states in its first line that it is synthetic.

## What is here

| File | Purpose |
|---|---|
| `manifest.json` | The fixture set: its label, its subjects, which document belongs to which subject, and each document's recorded date |
| `documents/` | The documents themselves (UTF-8 plain text and Markdown) |

Each document's `document_date` is the date the document itself shows (the discharge date, the report date, the visit date, or the
letter date), entered the way a person would record it at upload. It is recorded with the version when the set is loaded, so a
development database that loaded the set before this field existed keeps versions with no document date (a version is immutable).

The set is loaded into a development database with `make seed`. It is recorded as one
`synthetic_batch` named in the manifest, so loading it again changes nothing.

## What the documents are for

They are small but shaped like real clinical documents, so later milestones have realistic material
to work with: negations ("no evidence of"), hedged statements ("possible", "likely"), relative dates
("two weeks ago"), medications that change over time, laboratory values with units and reference
ranges, and a document whose subject is not stated.

| Document | Subject | Notes |
|---|---|---|
| `discharge-summary-syn-0001.txt` | SYN-0001 | Discharge summary with a hospital stay and medication changes |
| `lab-report-syn-0001.txt` | SYN-0001 | Laboratory report with values, units, and flags |
| `progress-note-syn-0002.md` | SYN-0002 | Structured outpatient note in Markdown |
| `referral-letter-syn-0002.txt` | SYN-0002 | Letter with hedged statements and relative dates |
| `clinic-note-syn-0003.md` | SYN-0003 | Short follow-up note in Markdown |
| `unattributed-discharge-summary.txt` | none | Left **unassigned** on purpose: the subject is not stated in the source |

## Adding or changing a fixture

- Keep it synthetic and say so in the document. Invent names; do not adapt real records.
- Add the file under `documents/` and list it in `manifest.json`. The loader checks every file with
  the same validation as a real upload (type, size, UTF-8).
- Changing the manifest `label` creates a new batch the next time it is loaded; existing batches are
  never modified.

## Generated data (M10)

The six documents above are written by hand. Since M10 a generator can also make invented subjects and documents from a seed, deterministically, together with an answer key (`make synthetic`, `python -m medatlas
synthetic generate`, or the **Synthetic data** page). Nothing is checked in under this directory for it: the key is a pure function of the generator, its version, the seed, and the parameters, and two
generated datasets are checked in under `../evaluation/` (see `docs/EVALUATION.md` and ADR-0023). Generated subjects are labelled `GEN-<seed>-<number>`, and every generated document says in its first lines that
it is synthetic.
