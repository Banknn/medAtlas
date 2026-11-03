"""The types of the M12 comparison of retrieval methods against chance (specification v1)."""

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Literal

Method = Literal["keyword", "semantic", "hybrid"]
Position = Literal["above", "inside", "below"]

# (the key of a note, the path of a segment, the start and the end of a chunk): the same in every
# database, unlike a chunk's id, which is random and must never be used.
PassageKey = tuple[str, str, int, int]

METRICS: tuple[str, ...] = ("recall@1", "recall@5", "recall@10", "mrr")


class ComparisonError(Exception):
    """The comparison cannot be made, or a frozen input is not what the manifest says. Carries no
    file content."""


@dataclass(frozen=True)
class Exact:
    """The exact expected value of each metric of one query under a uniformly random order."""

    recall: dict[int, Fraction]
    mrr: Fraction
    no_hit: Fraction


@dataclass(frozen=True)
class Band:
    """The limits of the chance band of a class's mean (nearest rank), and how well known."""

    lower: Fraction
    upper: Fraction
    odd: tuple[Fraction, Fraction]  # the limits from the odd-numbered draws alone
    even: tuple[Fraction, Fraction]  # and from the even-numbered draws alone
    mean_of_draws: Fraction

    @property
    def half_width(self) -> Fraction:
        return (self.upper - self.lower) / 2

    @property
    def halves_agree(self) -> bool:
        """The two halves agree on both limits to three decimals (the rule of section 6)."""
        return all(round(a, 3) == round(b, 3) for a, b in zip(self.odd, self.even, strict=True))


@dataclass(frozen=True)
class QueryRow:
    """One query of the comparison set, resolved against one dataset, and what each method did."""

    ident: str
    cls: str
    passages: int  # N
    places: int  # P
    relevant_passages: int  # M
    exact: Exact
    values: dict[Method, dict[str, Fraction]]  # method -> metric -> value
    first_rank: dict[Method, int | None]
    mentions: dict[str, int]  # both, key_only, mention_only: descriptive counts only
    bands: dict[str, Band]  # metric -> the band of this single query (shown, never used)


@dataclass(frozen=True)
class Cell:
    """One (class, metric) cell: the chance value, its band, and each method's value and place."""

    metric: str
    chance: Fraction  # the mean of the queries' exact values
    band: Band
    values: dict[Method, Fraction]
    positions: dict[Method, Position]
    beats: tuple[tuple[Method, Method], ...]  # (A, B): A beats B under EV-03


@dataclass(frozen=True)
class ClassRow:
    name: str
    queries: tuple[str, ...]
    dropped: tuple[str, ...]
    cells: tuple[Cell, ...]
    no_hit: dict[Method, int]
    expected_no_hit: float


@dataclass(frozen=True)
class Absent:
    """What each method returned for an `absent_concept` query: a property check, not a metric."""

    ident: str
    returned: dict[Method, int]
    top_score: dict[Method, float | None]


@dataclass(frozen=True)
class ComparisonReport:
    dataset: str
    version: int
    dataset_sha256: str
    passages: int
    draws: int  # K actually used
    escalated: bool
    classes: tuple[ClassRow, ...]
    queries: tuple[QueryRow, ...]
    absent: tuple[Absent, ...]
    dropped: tuple[str, ...]
    frozen: dict[str, str] = field(default_factory=dict)  # name -> SHA-256 of each frozen file
