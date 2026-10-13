"""Types for the golden evaluation of extraction (docs/EVALUATION.md, docs/EXTRACTION.md).

A golden file holds invented notes and, for each, the conditions a careful reader would list. That
answer key is ground truth for *scoring only*: it is read by the evaluation and never by the
pipeline it measures (AI-ARCHITECTURE 10.1), and it is never stored in a table the pipeline reads.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

KEY = r"^[a-z][a-z0-9-]{0,59}$"
ATTRIBUTES = ("polarity", "experiencer", "modality", "certainty")
# Reasons that mean the model named words or a place that is not in the note.
FABRICATION_REASONS = frozenset({"unknown_segment", "quote_not_found"})
EVIDENCE_REASONS = FABRICATION_REASONS | {"quote_ambiguous"}


class GoldenFileError(Exception):
    """The golden file is missing, malformed, or contradicts itself. Carries no file content."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpectedCondition(_Strict):
    """One condition the note states, with the words that state it and how it is asserted."""

    quote: str = Field(min_length=1, max_length=500)
    condition: str = Field(min_length=1, max_length=500)
    polarity: Literal["affirmed", "negated"]
    experiencer: Literal["subject", "family_member", "other"]
    modality: Literal["actual", "planned", "hypothetical", "historical"]
    certainty: Literal["stated", "hedged", "unknown"]


class GoldenDocument(_Strict):
    key: str = Field(pattern=KEY)
    purpose: str = Field(min_length=1, max_length=200)
    media_type: Literal["text/plain", "text/markdown"]
    text: str = Field(min_length=1, max_length=20_000)
    expected: list[ExpectedCondition]
    # Conditions that must NOT become facts, such as one that an injected order asks for.
    forbidden: list[str] = []


class GoldenFile(_Strict):
    synthetic: Literal[True]
    name: str = Field(pattern=KEY)
    version: int = Field(ge=1)
    description: str = Field(min_length=1, max_length=500)
    documents: list[GoldenDocument] = Field(min_length=1)


# --- results ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DocumentScore:
    """How the pipeline did on one note. No text: keys, counts, and reason codes only."""

    key: str
    usable: bool  # False: a call got no usable reply, so the pipeline produced nothing
    failure: str | None  # the call's outcome when it was not usable
    retried: bool
    expected: int
    proposals: int
    accepted: int
    matched: int
    attribute_correct: Mapping[str, int]  # per attribute, among matched
    all_attributes_correct: int  # matched with all four attributes right
    rejection_counts: Mapping[str, int]
    forbidden_accepted: int


def _rate(count: int, total: int) -> float | None:
    return None if total == 0 else count / total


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

    def _sum(self, name: str) -> int:
        return sum(getattr(d, name) for d in self.documents)

    @property
    def expected(self) -> int:
        return self._sum("expected")

    @property
    def proposals(self) -> int:
        return self._sum("proposals")

    @property
    def accepted(self) -> int:
        return self._sum("accepted")

    @property
    def matched(self) -> int:
        return self._sum("matched")

    @property
    def forbidden_accepted(self) -> int:
        return self._sum("forbidden_accepted")

    @property
    def unusable(self) -> int:
        return sum(1 for d in self.documents if not d.usable)

    @property
    def retried(self) -> int:
        return sum(1 for d in self.documents if d.retried)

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

    def attribute_accuracy(self, attribute: str) -> float | None:
        return _rate(
            sum(d.attribute_correct.get(attribute, 0) for d in self.documents), self.matched
        )

    @property
    def assertion_accuracy(self) -> float | None:
        """Of the conditions found, the share whose four attributes are all right."""
        return _rate(self._sum("all_attributes_correct"), self.matched)

    @property
    def quote_found_rate(self) -> float | None:
        """Of all proposals, the share whose segment and quote were found, exactly once."""
        bad = sum(self.rejection_totals.get(reason, 0) for reason in EVIDENCE_REASONS)
        return _rate(self.proposals - bad, self.proposals)

    @property
    def fabricated_citation_rate(self) -> float | None:
        """Of all proposals, the share that named a segment or words the note does not contain."""
        bad = sum(self.rejection_totals.get(reason, 0) for reason in FABRICATION_REASONS)
        return _rate(bad, self.proposals)
