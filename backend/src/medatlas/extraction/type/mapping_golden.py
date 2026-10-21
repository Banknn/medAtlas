"""Types for the golden evaluation of normalization (docs/EVALUATION.md, docs/TERMINOLOGY.md).

A golden file holds invented wordings, such as a note might use for a condition, a measurement, a
medicine, or a unit, and the concept a careful reader would match each one to (or none). That
answer key is ground truth for *scoring only*: it is read by the evaluation and never by the
pipeline it measures, and it is never stored in a table the pipeline reads (AI-ARCHITECTURE 10.1).

For a wording the rules do not match, a case also holds `model_reply`: what the recorded "model"
says when it is asked about that wording. Some replies are right, and the others contain deliberate
mistakes (a wrong concept, a code that is not in the list, a system without a code, a wording the
model should have left alone) to exercise validation and scoring. A reply is a hand-authored
recording, so the scores describe the deterministic layers, not any model.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from medatlas.fact.type.fact import MappableField
from medatlas.terminology.type.terminology import MappingMethod

KEY = r"^[a-z][a-z0-9-]{0,59}$"


class MappingGoldenError(Exception):
    """The golden file is missing, malformed, or contradicts itself. Carries no file content."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConceptRef(_Strict):
    """A concept by its system code and its code."""

    system: str = Field(min_length=1, max_length=50)
    code: str = Field(min_length=1, max_length=100)


class RecordedReply(_Strict):
    """What the recorded model says for one wording: a concept, or `null` for none.

    Both fields are given as the model would give them, so a reply may be incomplete or name a
    code that is not in the list.
    """

    system: str | None
    code: str | None


class GoldenMappingCase(_Strict):
    key: str = Field(pattern=KEY)
    purpose: str = Field(min_length=1, max_length=200)
    field: MappableField
    text: str = Field(min_length=1, max_length=500)
    # The concept a careful reader would choose, or None when the wording should stay unmapped.
    expected: ConceptRef | None
    # How the pipeline should reach it: `exact` or `rule` by the rules, `ai_suggested` by a model,
    # and None when it should stay unmapped.
    expected_method: MappingMethod | None
    # What the recorded model says when it is asked; None when the rules decide, or a unit.
    model_reply: RecordedReply | None = None


class MappingGoldenFile(_Strict):
    synthetic: Literal[True]
    name: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1)
    description: str = Field(min_length=1, max_length=1000)
    # The systems (by code) the key assumes are loaded.
    systems: list[str] = Field(min_length=1)
    cases: list[GoldenMappingCase] = Field(min_length=1)


@dataclass(frozen=True)
class CaseResult:
    key: str
    field: MappableField
    expected: ConceptRef | None
    expected_method: MappingMethod | None
    produced: ConceptRef | None
    produced_method: MappingMethod | None

    @property
    def correct(self) -> bool:
        return self.produced == self.expected

    @property
    def wrong(self) -> bool:
        """A mapping was produced and it is not the answer key's (including where it wants none)."""
        return self.produced is not None and self.produced != self.expected

    @property
    def missed(self) -> bool:
        """The key wants a mapping and none was produced."""
        return self.expected is not None and self.produced is None


@dataclass(frozen=True)
class MappingReport:
    name: str
    version: int
    provider: str
    cases: tuple[CaseResult, ...]
    exact: int
    rule: int
    suggested: int
    ambiguous: int
    unmapped: int
    asked: int
    rejected: int
    rejection_counts: Mapping[str, int]

    @property
    def positives(self) -> int:
        """Cases whose key wants a mapping."""
        return sum(1 for c in self.cases if c.expected is not None)

    @property
    def negatives(self) -> int:
        """Cases whose key wants the wording left unmapped."""
        return sum(1 for c in self.cases if c.expected is None)

    @property
    def produced(self) -> int:
        return sum(1 for c in self.cases if c.produced is not None)

    @property
    def correct(self) -> int:
        """Mappings produced that are the key's."""
        return sum(1 for c in self.cases if c.produced is not None and c.correct)

    @property
    def wrong(self) -> int:
        return sum(1 for c in self.cases if c.wrong)

    @property
    def false_mappings(self) -> int:
        """Wordings the key wants unmapped that were mapped anyway."""
        return sum(1 for c in self.cases if c.expected is None and c.produced is not None)

    @property
    def missed(self) -> int:
        return sum(1 for c in self.cases if c.missed)

    @property
    def method_mismatches(self) -> int:
        """Correct mappings reached by another method than the key expects."""
        return sum(
            1
            for c in self.cases
            if c.produced is not None and c.correct and c.produced_method != c.expected_method
        )

    @property
    def accuracy(self) -> float | None:
        """Of the mappings produced, the share that are right (mapping accuracy)."""
        return self.correct / self.produced if self.produced else None

    @property
    def recall(self) -> float | None:
        """Of the wordings the key wants mapped, the share that were mapped rightly."""
        return self.correct / self.positives if self.positives else None

    @property
    def invalid_code_rate(self) -> float | None:
        """Of the concepts the model named, the share that were not in the list it was shown.

        The target after validation is that none is stored (it is always 0 stored); this is how
        often the model tried.
        """
        invalid = sum(
            count
            for reason, count in self.rejection_counts.items()
            if reason in {"concept_not_found", "incomplete_concept"}
        )
        named = self.suggested + invalid
        return invalid / named if named else None
