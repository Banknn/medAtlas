# Recorded AI interactions

**Everything in this directory is synthetic.** The recordings were written by hand for testing the AI
layer. No real person, patient, document, or model session was used as a source. The inputs are invented
notes about pantry shelves and the "answers" were composed by hand, including deliberately bad ones
(cut-off JSON, a wrong type, an invented field, a refusal) to exercise validation and retry. Nothing here
is medical, and nothing here may be replaced with real data (see `AGENTS.md`, "Synthetic data only").

| File | Purpose |
|---|---|
| `smoke-recordings.json` | The answers the replay provider gives to the smoke task over `../evaluation/toy-structured-output.json` |

The file declares `"synthetic": true`, and the replay provider refuses a file that does not. Format, how
an answer is looked up, and how to add or change a recording: [`docs/EVALUATION.md`](../../../docs/EVALUATION.md).
Each recording keeps the full rendered input, so a change to the smoke prompt means re-authoring them.
