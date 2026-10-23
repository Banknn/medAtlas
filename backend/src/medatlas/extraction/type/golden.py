"""Types for the golden evaluation of extraction (docs/EVALUATION.md, docs/EXTRACTION.md).

A golden file holds invented notes and, for each, the conditions, observations, medication
statements, procedures, and events a careful reader would list, with the time each one carries.
That answer key is ground truth for *scoring only*: it is read by the evaluation and never by
the pipeline it measures (AI-ARCHITECTURE 10.1), and it is never stored in a table the pipeline
reads.

A note says which kinds its key covers (`annotated`). A kind a note does not annotate is not scored
for that note, so a model that finds a measurement in a note whose key lists only conditions is not
marked wrong for it. The notes M5a wrote annotate conditions only, and the notes M5b wrote annotate
the first three kinds (a procedure or an event in them is not scored: nobody listed it).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

KEY = r"^[a-z][a-z0-9-]{0,59}$"
ATTRIBUTES = ("polarity", "experiencer", "modality", "certainty")
OBSERVATION_FIELDS = ("value", "unit", "reference_range", "flag")
MEDICATION_FIELDS = ("dose", "route", "frequency", "status")
KINDS = ("conditions", "observations", "medications", "procedures", "events")
# Reasons that mean the model named words or a place that is not in the note (a time's included).
FABRICATION_REASONS = frozenset(
    {"unknown_segment", "quote_not_found", "time_unknown_segment", "time_quote_not_found"}
)
EVIDENCE_REASONS = FABRICATION_REASONS | {"quote_ambiguous", "time_quote_ambiguous"}

Kind = Literal["conditions", "observations", "medications", "procedures", "events"]
Polarity = Literal["affirmed", "negated"]
Experiencer = Literal["subject", "family_member", "other"]
Modality = Literal["actual", "planned", "hypothetical", "historical"]
Certainty = Literal["stated", "hedged", "unknown"]
Precision = Literal["year", "month", "day"]
Basis = Literal["stated_date", "relative_to_document_date", "unresolved", "not_stated"]


@dataclass(frozen=True)
class KeyedItem:
    """One statement a note's key lists: its kind, the words that name it, and where its quote is.

    `start` and `end` are characters of the text of the segment at `segment_path`. Read by anything
    that needs to know what a note states and where (the retrieval evaluation, M11).
    """

    kind: Kind
    words: str
    segment_path: str
    start: int
    end: int


class GoldenFileError(Exception):
    """The golden file is missing, malformed, or contradicts itself. Carries no file content."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpectedCondition(_Strict):
    """One condition the note states, with the words that state it and how it is asserted."""

    quote: str = Field(min_length=1, max_length=500)
    condition: str = Field(min_length=1, max_length=500)
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    # The path of the segment the quote is in, when the quote is not unique in the whole note.
    segment: str | None = None


class ExpectedTime(_Strict):
    """The time the note gives for a statement, and what resolving it must produce.

    `expression` is the date words (None when the note gives no time, which is `not_stated`).
    The answer is checked against the resolver when the file is read, so a key cannot disagree
    with the deterministic code it is scoring the model's choice of words against.
    """

    basis: Basis
    expression: str | None = None
    start: date | None = None
    end: date | None = None
    precision: Precision | None = None


class ExpectedObservation(_Strict):
    """One measurement the note states, as it writes it, and the time that goes with it."""

    quote: str = Field(min_length=1, max_length=500)
    name: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=100)
    unit: str | None = None
    reference_range: str | None = None
    flag: str | None = None
    polarity: Polarity = "affirmed"
    experiencer: Experiencer = "subject"
    modality: Modality = "actual"
    certainty: Certainty = "stated"
    time: ExpectedTime
    segment: str | None = None


class ExpectedMedication(_Strict):
    """One statement the note makes about a medicine. `status` is null when it states none."""

    quote: str = Field(min_length=1, max_length=500)
    substance: str = Field(min_length=1, max_length=200)
    dose: str | None = None
    route: str | None = None
    frequency: str | None = None
    status: Literal["taking", "stopped", "planned"] | None = None
    polarity: Polarity = "affirmed"
    experiencer: Experiencer = "subject"
    modality: Modality = "actual"
    certainty: Certainty = "stated"
    time: ExpectedTime
    segment: str | None = None


class ExpectedProcedure(_Strict):
    """One procedure the note says was done, is planned, or was not done, as it words it."""

    quote: str = Field(min_length=1, max_length=500)
    procedure: str = Field(min_length=1, max_length=500)
    polarity: Polarity = "affirmed"
    experiencer: Experiencer = "subject"
    modality: Modality = "actual"
    certainty: Certainty = "stated"
    time: ExpectedTime
    segment: str | None = None


class ExpectedEvent(_Strict):
    """One event the note states (an admission, a discharge, a visit, ...), as it words it."""

    quote: str = Field(min_length=1, max_length=500)
    event: str = Field(min_length=1, max_length=500)
    polarity: Polarity = "affirmed"
    experiencer: Experiencer = "subject"
    modality: Modality = "actual"
    certainty: Certainty = "stated"
    time: ExpectedTime
    segment: str | None = None


class GoldenDate(_Strict):
    """The document date a person would record for the note, with its precision."""

    value: str
    precision: Precision


def _first_three_kinds() -> list[Kind]:
    """What a note annotates when it does not say: the kinds M5b scored. A newer kind is scored for
    a note only when the note lists it, so a note written before it is not marked wrong for it."""
    return ["conditions", "observations", "medications"]


class GoldenDocument(_Strict):
    key: str = Field(pattern=KEY)
    purpose: str = Field(min_length=1, max_length=200)
    media_type: Literal["text/plain", "text/markdown"]
    text: str = Field(min_length=1, max_length=20_000)
    # The recorded document date: the only anchor for a relative time. Absent means none recorded.
    document_date: GoldenDate | None = None
    annotated: list[Kind] = Field(default_factory=_first_three_kinds)
    expected: list[ExpectedCondition] = []
    expected_observations: list[ExpectedObservation] = []
    expected_medications: list[ExpectedMedication] = []
    expected_procedures: list[ExpectedProcedure] = []
    expected_events: list[ExpectedEvent] = []
    # Conditions that must NOT become facts, such as one that an injected order asks for.
    forbidden: list[str] = []
    # Medicines that must NOT become statements, such as one an injected order asks for.
    forbidden_medications: list[str] = []
    # Procedures and events that must NOT become facts, such as one an injected order asks for.
    forbidden_procedures: list[str] = []
    forbidden_events: list[str] = []


class GoldenFile(_Strict):
    synthetic: Literal[True]
    name: str = Field(pattern=KEY)
    version: int = Field(ge=1)
    description: str = Field(min_length=1, max_length=500)
    documents: list[GoldenDocument] = Field(min_length=1)


# --- results ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class KindScore:
    """How the pipeline did on one kind in one note. Counts only: never a word of the note."""

    expected: int = 0
    accepted: int = 0
    matched: int = 0
    # Of the matched, how many had each field right (assertion attributes, content, and the time).
    field_correct: Mapping[str, int] = field(default_factory=dict)
    assertion_correct: int = 0  # matched with all four assertion attributes right
    content_correct: int = 0  # matched with every content field right (all, for a condition)
    time_correct: int = 0  # matched with the time right (every kind but a condition)
    forbidden_accepted: int = 0


@dataclass(frozen=True)
class DocumentScore:
    """How the pipeline did on one note."""

    key: str
    usable: bool  # False: a call got no usable reply, so the pipeline produced nothing
    failure: str | None  # the call's outcome when it was not usable
    retried: bool
    proposals: int
    rejection_counts: Mapping[str, int]
    conditions: KindScore
    observations: KindScore
    medications: KindScore
    procedures: KindScore = field(default_factory=KindScore)
    events: KindScore = field(default_factory=KindScore)

    def kind(self, name: str) -> KindScore:
        return {
            "conditions": self.conditions,
            "observations": self.observations,
            "medications": self.medications,
            "procedures": self.procedures,
            "events": self.events,
        }[name]


def _rate(count: int, total: int) -> float | None:
    return None if total == 0 else count / total


@dataclass(frozen=True)
class KindTotals:
    """The scores of one kind over a set of notes."""

    expected: int
    accepted: int
    matched: int
    field_correct: Mapping[str, int]
    assertion_correct: int
    content_correct: int
    time_correct: int
    forbidden_accepted: int

    @property
    def precision(self) -> float | None:
        return _rate(self.matched, self.accepted)

    @property
    def recall(self) -> float | None:
        return _rate(self.matched, self.expected)

    @property
    def f1(self) -> float | None:
        if not self.matched:
            return None if not (self.accepted or self.expected) else 0.0
        precision, recall = self.matched / self.accepted, self.matched / self.expected
        return 2 * precision * recall / (precision + recall)

    def field_accuracy(self, name: str) -> float | None:
        return _rate(self.field_correct.get(name, 0), self.matched)

    @property
    def assertion_accuracy(self) -> float | None:
        """Of those found, the share whose four assertion attributes are all right."""
        return _rate(self.assertion_correct, self.matched)

    @property
    def content_accuracy(self) -> float | None:
        """Of those found, the share whose every content field (value, unit, dose, ...) is right."""
        return _rate(self.content_correct, self.matched)

    @property
    def time_accuracy(self) -> float | None:
        """Of those found, the share whose time (basis, dates, precision) is right."""
        return _rate(self.time_correct, self.matched)


@dataclass(frozen=True)
class GoldenReport:
    name: str
    version: int
    provider: str
    documents: tuple[DocumentScore, ...]
    rejection_totals: Mapping[str, int] = field(init=False)

    def __post_init__(self) -> None:
        totals: dict[str, int] = {}
        for document in self.documents:
            for reason, count in document.rejection_counts.items():
                totals[reason] = totals.get(reason, 0) + count
        object.__setattr__(self, "rejection_totals", dict(sorted(totals.items())))

    def totals(self, kind: str, *, keys: frozenset[str] | None = None) -> KindTotals:
        """The scores of one kind, over every note or only over the notes named in `keys`."""
        scores = [d.kind(kind) for d in self.documents if keys is None or d.key in keys]
        fields: dict[str, int] = {}
        for score in scores:
            for name, count in score.field_correct.items():
                fields[name] = fields.get(name, 0) + count
        return KindTotals(
            expected=sum(s.expected for s in scores),
            accepted=sum(s.accepted for s in scores),
            matched=sum(s.matched for s in scores),
            field_correct=fields,
            assertion_correct=sum(s.assertion_correct for s in scores),
            content_correct=sum(s.content_correct for s in scores),
            time_correct=sum(s.time_correct for s in scores),
            forbidden_accepted=sum(s.forbidden_accepted for s in scores),
        )

    # The conditions' scores, under the names M5a used.

    @property
    def expected(self) -> int:
        return self.totals("conditions").expected

    @property
    def accepted(self) -> int:
        return self.totals("conditions").accepted

    @property
    def matched(self) -> int:
        return self.totals("conditions").matched

    @property
    def forbidden_accepted(self) -> int:
        return self.totals("conditions").forbidden_accepted

    @property
    def precision(self) -> float | None:
        return self.totals("conditions").precision

    @property
    def recall(self) -> float | None:
        return self.totals("conditions").recall

    @property
    def f1(self) -> float | None:
        return self.totals("conditions").f1

    def attribute_accuracy(self, attribute: str) -> float | None:
        return self.totals("conditions").field_accuracy(attribute)

    @property
    def assertion_accuracy(self) -> float | None:
        """Of the conditions found, the share whose four attributes are all right."""
        return self.totals("conditions").assertion_accuracy

    # What is true of every proposal, whatever its kind.

    @property
    def proposals(self) -> int:
        return sum(d.proposals for d in self.documents)

    @property
    def unusable(self) -> int:
        return sum(1 for d in self.documents if not d.usable)

    @property
    def retried(self) -> int:
        return sum(1 for d in self.documents if d.retried)

    @property
    def quote_found_rate(self) -> float | None:
        """Of all proposals, the share whose segment, quote, and time were found, exactly once."""
        bad = sum(self.rejection_totals.get(reason, 0) for reason in EVIDENCE_REASONS)
        return _rate(self.proposals - bad, self.proposals)

    @property
    def fabricated_citation_rate(self) -> float | None:
        """Of all proposals, the share that named a segment or words the note does not contain."""
        bad = sum(self.rejection_totals.get(reason, 0) for reason in FABRICATION_REASONS)
        return _rate(bad, self.proposals)
