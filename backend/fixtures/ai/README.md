# Recorded AI interactions

**Everything in this directory is synthetic.** The recordings were written by hand for testing the AI
layer. No real person, patient, document, or model session was used as a source. The inputs are invented
notes about pantry shelves and the "answers" were composed by hand, including deliberately bad ones
(cut-off JSON, a wrong type, an invented field, a refusal) to exercise validation and retry. Nothing here
is medical, and nothing here may be replaced with real data (see `AGENTS.md`, "Synthetic data only").

| File | Purpose |
|---|---|
| `smoke-recordings.json` | The answers the replay provider gives to the smoke task over `../evaluation/toy-structured-output.json` |
| `extraction-recordings.json` (M5a, re-keyed in M5b) | Hand-authored answers for extracting conditions, observations, medication statements, and times from the six seeded synthetic documents, so the default (replay) provider can serve a demonstration. Not scored |
| `extraction-golden-recordings.json` (M5a) | Hand-authored answers (conditions only, for the prompt `extract_conditions` v1) for golden set v1. Kept unchanged as the M5a baseline: it is not replayed, it is what the M5b baseline test compares v2 with |
| `extraction-golden-recordings-v2.json` (M5b) | Hand-authored answers for golden set v2 (prompt `extract_facts` v1): the 14 v1 notes with their condition answers carried over unchanged, and 15 new notes whose answers are sometimes deliberately wrong (a converted value, a calculated dose, a status with no words, a dropped or fabricated time, an obeyed order) |

The file declares `"synthetic": true`, and the replay provider refuses a file that does not. Format, how
an answer is looked up, and how to add or change a recording: [`docs/EVALUATION.md`](../../../docs/EVALUATION.md).
Each recording keeps the full rendered input, so a change to the smoke prompt means re-authoring them.

The extraction recordings were written by a person from the invented documents; no real note, patient, or model session was
used, and nothing here is medical advice. Each keeps its full rendered input, so a change to the extraction prompt (or to a
seeded document or the parser) means re-authoring them; `tests/db/test_demo_recordings.py` and the golden test fail loudly when one is stale.
