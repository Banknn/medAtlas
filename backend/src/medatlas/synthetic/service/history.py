"""The made-up history of one subject: what is "true" before any document says it.

The documents of a subject are written from this, so they agree with each other (the same
conditions, the same medicines with the same starts and stops, the same past procedures). The
history is the generator's own working record and is not stored: what a document states, in the
words it states it, is the answer key, and the key lives in the dataset file (ADR-0023, D1).

Dates are drawn between 2018 and 2025; nothing here is tied to a real calendar of events.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from medatlas.synthetic.service.rng import Rng
from medatlas.synthetic.service.vocabulary import (
    CONDITIONS,
    DRUGS,
    LABS,
    PROCEDURES,
    ConditionTerm,
    Drug,
    ProcedureTerm,
)
from medatlas.synthetic.type.generator import DocumentKind


@dataclass(frozen=True)
class DrugCourse:
    drug: Drug
    dose: str
    frequency: str
    start: date
    stop: date | None


@dataclass(frozen=True)
class PastProcedure:
    term: ProcedureTerm
    day: date


@dataclass(frozen=True)
class SubjectHistory:
    chronic: tuple[tuple[ConditionTerm, int], ...]  # a condition and the year it was diagnosed
    family: tuple[ConditionTerm, ...]  # conditions a relative has or had
    courses: tuple[DrugCourse, ...]
    past_procedures: tuple[PastProcedure, ...]
    planned_procedure: ProcedureTerm | None
    admission: tuple[date, date] | None  # admitted, discharged
    baselines: tuple[int, ...]  # one starting value per lab, in the lab's own steps


# No generated document is dated after this, whatever the seed and however many documents a subject
# has. A document date in the future is refused when a document is recorded, so a date drawn from
# the clock would make a set loadable today and not tomorrow; a fixed ceiling keeps it a function of
# the parameters alone.
LAST_DAY = date(2025, 12, 31)


def document_dates(rng: Rng, count: int) -> list[date]:
    """Strictly increasing dates for one subject's documents, the last on or before `LAST_DAY`."""
    gaps = [rng.between(18, 110) for _ in range(count)]
    day = LAST_DAY - timedelta(days=sum(gaps) + rng.below(365))
    dates: list[date] = []
    for gap in gaps:
        day += timedelta(days=gap)
        dates.append(day)
    return dates


def document_kinds(rng: Rng, count: int, *, has_admission: bool) -> list[DocumentKind]:
    """The kinds of one subject's documents, in date order: a cycle that begins with a visit.

    A subject without an admission has a second visit where a discharge summary would be.
    """
    cycle: list[DocumentKind] = [
        "visit",
        "lab",
        "discharge" if has_admission else "visit",
        "referral",
    ]
    offset = rng.below(len(cycle)) if count > len(cycle) else 0
    return [cycle[(index + offset) % len(cycle)] for index in range(count)]


def build(rng: Rng, dates: list[date], kinds: list[DocumentKind]) -> SubjectHistory:
    first, last = dates[0], dates[-1]
    own = [term for term in CONDITIONS if term.kind == "chronic" and term.name != "breast cancer"]
    chronic = tuple(
        (term, rng.between(2008, first.year - 1)) for term in rng.sample(own, rng.between(2, 4))
    )
    taken = {term.name for term, _ in chronic}
    relatives = [term for term in CONDITIONS if term.kind == "chronic" and term.name not in taken]
    family = tuple(rng.sample(relatives, rng.between(1, 2)))

    courses: list[DrugCourse] = []
    for drug in rng.sample(DRUGS, rng.between(1, 4)):
        start = first - timedelta(days=rng.below(900))
        stop: date | None = None
        roll = rng.below(100)
        if roll < 25:  # begun during the period the documents cover
            start = first + timedelta(days=rng.between(20, max(21, (last - first).days)))
        elif roll < 55:  # stopped at some point
            stop = start + timedelta(days=rng.between(100, 800))
        courses.append(
            DrugCourse(
                drug=drug,
                dose=rng.choice(drug.doses),
                frequency=rng.choice(drug.frequencies),
                start=start,
                stop=stop,
            )
        )

    procedures = rng.sample(PROCEDURES, rng.between(1, 3))
    past = tuple(
        PastProcedure(term, first - timedelta(days=rng.between(40, 3000)))
        for term in procedures[:-1]
    )
    planned = procedures[-1] if rng.chance(70) else None

    admission: tuple[date, date] | None = None
    if "discharge" in kinds:
        discharge = dates[kinds.index("discharge")]
        admission = (discharge - timedelta(days=rng.between(3, 9)), discharge)

    return SubjectHistory(
        chronic=chronic,
        family=family,
        courses=tuple(courses),
        past_procedures=past,
        planned_procedure=planned,
        admission=admission,
        baselines=tuple(rng.between(lab.low, lab.high) for lab in LABS),
    )
