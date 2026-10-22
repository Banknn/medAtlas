# Evaluation datasets

**Everything in this directory is synthetic.** The datasets were written by hand for testing the
evaluation harness. No real person, patient, or document was used as a source. Nothing here is medical,
and nothing here may be replaced with real data (see `AGENTS.md`, "Synthetic data only").

| File | Purpose |
|---|---|
| `mapping-golden-v1.json` (M7) | 48 invented wordings of conditions, measurements, medicines, and units with a hand-authored answer key (the concept a careful reader would choose, or none, and how it should be reached), and for the wordings the rules do not match, the reply a recorded "model" gives, some deliberately wrong. The key is checked against the loaded terminology and the matching rules when it is evaluated, and is read by the evaluation and never by the pipeline |
| `extraction-golden-v3.json` (M8) | 42 invented notes with a hand-authored answer key: the twenty-nine notes of v2 unchanged, and thirteen new ones for the procedures and events a careful reader would list (done, long past, planned, declined, possible; with stated, relative, and unplaceable times), a test result and a medicine that are not procedures, injection, fabricated citations, Thai, and a note with nothing to find. A note annotates the kinds it lists; a note that does not say annotates the first three. The key is checked against the deterministic resolver when the file is read, and is read by the evaluation and never by the pipeline |
| `extraction-golden-v2.json` (M5b) | 29 invented notes with a hand-authored answer key: the conditions, observations, and medication statements a careful reader would list, and the time of each observation and medication statement (checked against the deterministic resolver when the file is read). The fourteen notes of v1 are in it unchanged, annotating conditions only. Kept unchanged as the M5b baseline: the M8 tests hold the three kinds the new pipeline finds in these notes to M5b's own numbers. The key is read by the evaluation and never by the pipeline |
| `extraction-golden-v1.json` (M5a) | Fourteen invented notes with a hand-authored answer key (the conditions only). Kept unchanged as the M5a baseline: the M5b tests hold the conditions the new pipeline finds in these notes to M5a's own numbers |
| `toy-structured-output.json` | Eight invented pantry notes (no medical content) for checking that structured output is requested, validated, retried, and recorded |

A dataset file declares `"synthetic": true`, and loading refuses one that does not. A dataset is
**immutable once loaded**: changing a case means raising `version`, because loading changed content under
the same name and version is refused. A dataset holds inputs only; it has no expected outputs. Format and
commands: [`docs/EVALUATION.md`](../../../docs/EVALUATION.md).
