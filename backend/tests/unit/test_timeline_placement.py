"""Where a fact sits on the timeline, from its time as stored (ADR-0021).

The reasons a fact is off the line are three different facts about the record and are never
merged: this kind of fact is not read for a time, the document states no time, or it states words
that code could not place.
"""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from medatlas.fact.type.fact import (
    ConditionContent,
    EventContent,
    Fact,
    FactProducer,
    Temporal,
)
from medatlas.timeline.service.timeline_service import place


def _temporal(basis: str, **values: object) -> Temporal:
    defaults: dict[str, object] = {
        "certainty": "stated",
        "phrase": "2024-03-04",
        "phrase_evidence_id": uuid4(),
        "start": None,
        "end": None,
        "precision": None,
        "anchor_start": None,
        "anchor_precision": None,
        "resolver_version": "1",
    }
    return Temporal(basis=basis, **{**defaults, **values})  # type: ignore[arg-type]


def _fact(temporal: Temporal | None) -> Fact:
    content = ConditionContent("x") if temporal is None else EventContent("Admitted")
    return Fact(
        id=uuid4(),
        subject_id=uuid4(),
        fact_type="condition" if temporal is None else "event",
        origin="ai_extracted",
        verification_state="unverified",
        certainty="stated",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        content=content,
        temporal=temporal,
        revision_number=1,
        decision_number=None,
        created_at=datetime(2024, 3, 18, tzinfo=UTC),
        producer=FactProducer(uuid4(), "extract_facts", "2", "replay", "m", None),
        evidence=(),
    )


def test_a_fact_that_is_never_read_for_a_time_is_not_read() -> None:
    assert place(_fact(None)) == ("undated", "not_read")


def test_a_document_that_states_no_time_is_not_stated() -> None:
    assert place(_fact(_temporal("not_stated", phrase=None, certainty="unknown"))) == (
        "undated",
        "not_stated",
    )


def test_words_that_could_not_be_placed_are_unresolved_and_not_the_same_as_not_stated() -> None:
    assert place(_fact(_temporal("unresolved", phrase="on admission"))) == (
        "undated",
        "unresolved",
    )


@pytest.mark.parametrize("basis", ["stated_date", "relative_to_document_date"])
def test_a_time_placed_by_a_date_is_dated(basis: str) -> None:
    placed = _temporal(basis, start=date(2024, 3, 4), end=date(2024, 3, 4), precision="day")
    assert place(_fact(placed)) == ("dated", None)


def test_a_period_with_only_a_start_or_only_an_end_is_dated() -> None:
    since = _temporal("stated_date", start=date(2019, 1, 1), precision="year")
    until = _temporal("stated_date", end=date(2019, 12, 31), precision="year")
    assert place(_fact(since)) == ("dated", None)
    assert place(_fact(until)) == ("dated", None)


def test_a_placed_time_with_no_date_is_a_broken_record_not_a_place() -> None:
    with pytest.raises(ValueError, match="no date"):
        place(_fact(_temporal("stated_date", precision="day")))
