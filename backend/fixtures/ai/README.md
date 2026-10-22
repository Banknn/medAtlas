# Recorded AI interactions

**Everything in this directory is synthetic.** The recordings were written by hand for testing the AI
layer. No real person, patient, document, or model session was used as a source. The inputs are invented
notes about pantry shelves and the "answers" were composed by hand, including deliberately bad ones
(cut-off JSON, a wrong type, an invented field, a refusal) to exercise validation and retry. Nothing here
is medical, and nothing here may be replaced with real data (see `AGENTS.md`, "Synthetic data only").

| File | Purpose |
|---|---|
| `smoke-recordings.json` | The answers the replay provider gives to the smoke task over `../evaluation/toy-structured-output.json` |
| `extraction-recordings.json` (M5a, re-keyed in M5b and M8) | Hand-authored answers for extracting conditions, observations, medication statements, procedures, events, and times from the six seeded synthetic documents (prompt `extract_facts` v2), so the default (replay) provider can serve a demonstration. Not scored |
| `normalization-recordings.json` (M7) | Hand-authored replies for matching the wordings of the facts of the six seeded synthetic documents to concepts (prompt `suggest_concepts` v1), so the default (replay) provider can serve a demonstration. Most wordings are matched by rules and never reach a model; these are the ones that did not match. Fourteen recordings; most choose no concept and three choose one. Served together with `extraction-recordings.json` by the default configuration. Not scored |
| `extraction-golden-recordings-v3.json` (M8) | Hand-authored answers for golden set v3 (prompt `extract_facts` v2): the answers of v2's recordings carried over and re-keyed (with two empty lists added to every valid reply), and thirteen new ones, some deliberately wrong (a declined procedure read as done, a dropped time, invented time words, the wrong kind of fact, an obeyed order, an invented event, an unknown segment) |
| `extraction-golden-recordings.json` (M5a) | Hand-authored answers (conditions only, for the prompt `extract_conditions` v1) for golden set v1. Kept unchanged as the M5a baseline: it is not replayed, it is what the M5b baseline test compares v2 with |
| `extraction-golden-recordings-v2.json` (M5b) | Kept unchanged as the M5b baseline (not replayed: the prompt changed). Hand-authored answers for golden set v2 (prompt `extract_facts` v1): the 14 v1 notes with their condition answers carried over unchanged, and 15 new notes whose answers are sometimes deliberately wrong (a converted value, a calculated dose, a status with no words, a dropped or fabricated time, an obeyed order) |

The file declares `"synthetic": true`, and the replay provider refuses a file that does not. Format, how
an answer is looked up, and how to add or change a recording: [`docs/EVALUATION.md`](../../../docs/EVALUATION.md).
Each recording keeps the full rendered input, so a change to the smoke prompt means re-authoring them.

The extraction recordings were written by a person from the invented documents; no real note, patient, or model session was
used, and nothing here is medical advice. Each keeps its full rendered input, so a change to the extraction prompt (or to a
seeded document or the parser) means re-authoring them; `tests/db/test_demo_recordings.py` and the golden test fail loudly when one is stale.
The normalization recordings are the same kind of thing: each keeps the full rendered prompt (the list of concepts and the wordings), so a change
to the prompt, to the sample terminology, or to an extraction recording means writing them again; `tests/db/test_demo_normalization.py` fails
until they are. (They were generated once by seeding the fixtures, extracting them with the default recordings, and running the normalization
pipeline over each version with a provider that answers from a short list of wordings and keeps what it was asked; that script is not in
the repository.)
