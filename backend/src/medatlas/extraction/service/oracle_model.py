"""A "model" that reads the answer key: a perfect reader of a golden file, for testing the plumbing.

Given a golden file, `KeyOracle` answers each extraction request with exactly the items the key
lists for the passage it was shown, in the reply format the real prompt asks for. It makes no
network call and uses no recording. What it is for:

* running documents the **generator** made through the real stages (parse, extract) end to end,
  where there are far too many to hand-record answers for;
* showing that a key agrees with the pipeline it will score: a perfect reader of the key must score
  1.000 on everything, so a key entry the pipeline would reject, locate elsewhere, or read
  differently shows up as a score below 1.000 (`tests/db/test_synthetic_end_to_end.py` asserts
  none);
* filling a database with facts at volume, to measure how the application behaves with them.

It is **not** a measure of any model: its scores say the key and the validation, resolution, and
scoring code agree with each other. The key is read here, by the evaluation, and by nothing the
pipeline runs (AI-ARCHITECTURE 10.1): this file is imported by the `eval` command and by tests only.
"""

import re
from collections.abc import Sequence
from typing import Any

from medatlas.ai.type.provider import (
    Completion,
    GenerationRequest,
    ProviderCapabilities,
    ProviderFailure,
    ProviderResult,
)
from medatlas.document.type.segment import Segment
from medatlas.extraction.service.golden_eval import _read_key, _segments_of
from medatlas.extraction.service.quote_locator import Located, locate_quote
from medatlas.extraction.service.validation import in_quote, token_in_quote
from medatlas.extraction.type.extraction import (
    ConditionProposal,
    EventProposal,
    FactExtraction,
    MedicationProposal,
    ObservationProposal,
    ProcedureProposal,
    TimeProposal,
)
from medatlas.extraction.type.golden import ExpectedTime, GoldenDocument, GoldenFile

ORACLE_MODEL = "oracle-model-1"

_NOTE = re.compile(r"<note>\n(.*)\n</note>", re.DOTALL)
_ENTRY = re.compile(r"(?m)^\[((?:[sp][0-9]+)(?:/[sp][0-9]+)*)\] ")

# The words by which a note says what is being done with a medicine (the prompt's own list: taking,
# stopped, planned). A status is answered only together with the words that state it.
_STATUS_WORDS: dict[str, tuple[str, ...]] = {
    "taking": ("continues", "started", "resumed", "takes"),
    "stopped": ("stopped", "held", "discontinued"),
    "planned": ("to be started",),
}


def _entries(prompt: str) -> dict[str, str]:
    """The labelled entries of the prompt's note, by label."""
    block = _NOTE.search(prompt)
    if block is None:
        return {}
    note = block.group(1)
    starts = list(_ENTRY.finditer(note))
    found: dict[str, str] = {}
    for position, start in enumerate(starts):
        end = starts[position + 1].start() - 2 if position + 1 < len(starts) else len(note)
        found[start.group(1)] = note[start.end() : end]
    return found


class KeyOracle:
    """A provider that answers from a golden file's own answer key."""

    name = "oracle"
    capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

    def __init__(self, golden: GoldenFile, *, name: str = "oracle") -> None:
        # A run records the provider that must answer it; a test that queues runs through the API
        # (which records the configured provider) gives the oracle that provider's name.
        self.name = name
        self._documents: dict[str, GoldenDocument] = {}
        self._segments: dict[str, list[Segment]] = {}
        self._by_entry: dict[tuple[str, str], list[str]] = {}
        for document in golden.documents:
            segments = _segments_of(document)
            self._documents[document.key] = document
            self._segments[document.key] = segments
            for segment in segments:
                self._by_entry.setdefault((segment.path, segment.text), []).append(document.key)

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        entries = _entries(request.prompt)
        if not entries:
            return ProviderFailure("no_recorded_response")
        longest = max(entries, key=lambda label: len(entries[label]))
        for key in self._by_entry.get((longest, entries[longest]), []):
            by_path = {segment.path: segment for segment in self._segments[key]}
            if all(
                label in by_path and by_path[label].text == text for label, text in entries.items()
            ):
                reply = self._reply(key, [by_path[label] for label in entries])
                return Completion(text=reply.model_dump_json(), model=ORACLE_MODEL)
        return ProviderFailure("no_recorded_response")

    # --- one reply ----------------------------------------------------------------------------

    def _reply(self, key: str, shown: Sequence[Segment]) -> FactExtraction:
        document = self._documents[key]
        wanted = _read_key(document, self._segments[key])
        paths = {segment.path for segment in shown}

        def time(expected: ExpectedTime, own_quote: str, own_path: str) -> TimeProposal | None:
            return _time_proposal(expected, own_quote, own_path, shown)

        conditions = [
            ConditionProposal(
                segment=w.segment.path,
                quote=w.item.quote,
                condition=w.item.condition,
                polarity=w.item.polarity,
                experiencer=w.item.experiencer,
                modality=w.item.modality,
                certainty=w.item.certainty,
            )
            for w in wanted.conditions
            if w.segment.path in paths
        ]
        observations = [
            ObservationProposal(
                segment=w.segment.path,
                quote=w.item.quote,
                name=w.item.name,
                value=w.item.value,
                unit=w.item.unit,
                reference_range=w.item.reference_range,
                flag=w.item.flag,
                polarity=w.item.polarity,
                experiencer=w.item.experiencer,
                modality=w.item.modality,
                certainty=w.item.certainty,
                time=time(w.item.time, w.item.quote, w.segment.path),
            )
            for w in wanted.observations
            if w.segment.path in paths
        ]
        medications = []
        for w in wanted.medications:
            if w.segment.path not in paths:
                continue
            status, words = _status(w.item.status, w.item.quote)
            medications.append(
                MedicationProposal(
                    segment=w.segment.path,
                    quote=w.item.quote,
                    substance=w.item.substance,
                    dose=w.item.dose,
                    route=w.item.route,
                    frequency=w.item.frequency,
                    status=status,
                    status_words=words,
                    polarity=w.item.polarity,
                    experiencer=w.item.experiencer,
                    modality=w.item.modality,
                    certainty=w.item.certainty,
                    time=time(w.item.time, w.item.quote, w.segment.path),
                )
            )
        procedures = [
            ProcedureProposal(
                segment=w.segment.path,
                quote=w.item.quote,
                procedure=w.item.procedure,
                polarity=w.item.polarity,
                experiencer=w.item.experiencer,
                modality=w.item.modality,
                certainty=w.item.certainty,
                time=time(w.item.time, w.item.quote, w.segment.path),
            )
            for w in wanted.procedures
            if w.segment.path in paths
        ]
        events = [
            EventProposal(
                segment=w.segment.path,
                quote=w.item.quote,
                event=w.item.event,
                polarity=w.item.polarity,
                experiencer=w.item.experiencer,
                modality=w.item.modality,
                certainty=w.item.certainty,
                time=time(w.item.time, w.item.quote, w.segment.path),
            )
            for w in wanted.events
            if w.segment.path in paths
        ]
        return FactExtraction(
            conditions=conditions,
            observations=observations,
            medications=medications,
            procedures=procedures,
            events=events,
        )


def _status(wanted: Any, quote: str) -> tuple[Any, str | None]:
    """The status and the words of the quote that state it (both None when the key has none)."""
    if wanted is None:
        return None, None
    for words in _STATUS_WORDS[wanted]:
        if token_in_quote(words, quote):
            return wanted, words
    return None, None


def _time_proposal(
    expected: ExpectedTime, own_quote: str, own_path: str, shown: Sequence[Segment]
) -> TimeProposal | None:
    """Where the note states a time, in the pipeline's terms: a segment and a quote found once.

    The time words are usually in the statement's own quote. When they are somewhere else (a
    "Collected:" line above a table) the first line of a shown segment that has them and is unique
    in its segment is used. A key whose time words cannot be found gets no time, which the score
    shows.
    """
    if expected.basis == "not_stated" or expected.expression is None:
        return None
    expression = expected.expression
    if in_quote(expression, own_quote):
        return TimeProposal(
            segment=own_path, quote=own_quote, expression=expression, certainty="stated"
        )
    for segment in shown:
        for line in segment.text.split("\n"):
            candidate = line.strip()
            if (
                candidate
                and in_quote(expression, candidate)
                and isinstance(locate_quote(candidate, segment.text), Located)
            ):
                return TimeProposal(
                    segment=segment.path,
                    quote=candidate,
                    expression=expression,
                    certainty="stated",
                )
    return None
