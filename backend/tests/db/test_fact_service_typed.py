"""Recording observations and medication statements, and reading every type back (ADR-0017).

The scene is one paragraph of invented text in which the same lab line appears under two collection
dates, so the identity rule of the ADR-0015 amendment can be tested on real offsets.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import UUID

import psycopg
import pytest

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    ConditionContent,
    ConditionToRecord,
    FactToRecord,
    LocatedSpan,
    MedicationContent,
    MedicationToRecord,
    ObservationContent,
    ObservationToRecord,
    TemporalToRecord,
)
from medatlas.platform.db import Connection, Database
from tests.db.fact_helpers import Scene, make_scene
from tests.db.helpers import new_extract_run

TEXT = (
    "Collected 2024-03-04. Creatinine 92 umol/L high. "
    "Collected 2024-03-18. Creatinine 92 umol/L high. "
    "Metformin 500 mg orally twice daily was restarted on 2024-03-07."
)
ROW = "Creatinine 92 umol/L high"
MED = "Metformin 500 mg orally twice daily"


def span(scene: Scene, quote: str, after: int = 0) -> LocatedSpan:
    start = scene.text.index(quote, after)
    return LocatedSpan(scene.segment, start, start + len(quote), quote)


def stated(
    scene: Scene,
    phrase: str,
    day: date,
    *,
    after: int = 0,
    certainty: str = "stated",
) -> TemporalToRecord:
    return TemporalToRecord(
        basis="stated_date",
        certainty=certainty,  # type: ignore[arg-type]
        phrase=phrase,
        phrase_span=span(scene, phrase, after),
        start=day,
        end=day,
        precision="day",
        anchor_start=None,
        anchor_precision=None,
        resolver_version="1",
    )


NOT_STATED = TemporalToRecord(
    basis="not_stated",
    certainty="unknown",
    phrase=None,
    phrase_span=None,
    start=None,
    end=None,
    precision=None,
    anchor_start=None,
    anchor_precision=None,
    resolver_version="1",
)


def creatinine(scene: Scene, *, row_after: int, time: TemporalToRecord) -> ObservationToRecord:
    return ObservationToRecord(
        name="Creatinine",
        value_text="92",
        value_numeric=Decimal("92"),
        unit="umol/L",
        reference_range=None,
        flag="high",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        span=span(scene, ROW, row_after),
        temporal=time,
    )


def metformin(scene: Scene, **changes: object) -> MedicationToRecord:
    base = MedicationToRecord(
        substance="Metformin",
        dose="500 mg",
        route="orally",
        frequency="twice daily",
        status="taking",
        status_text="restarted",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        span=span(scene, MED),
        temporal=stated(scene, "2024-03-07", date(2024, 3, 7)),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def record(db: Database, scene: Scene, *facts: FactToRecord, run: UUID | None = None):  # type: ignore[no-untyped-def]
    with db.transaction() as conn:
        return fact_service.record_extracted_facts(
            conn,
            subject_id=scene.subject,
            document_version_id=scene.version,
            run_id=run or scene.run,
            facts=facts,
        )


def count(conn: Connection, table: str, where: str = "true") -> int:
    row = conn.execute(f"SELECT count(*) AS n FROM {table} WHERE {where}").fetchone()  # noqa: S608
    assert row is not None
    n: int = row["n"]
    return n


def listing(db: Database, scene: Scene, **filters: object):  # type: ignore[no-untyped-def]
    return fact_service.list_facts_for_version(
        db,
        scene.document,
        scene.version,
        limit=50,
        cursor=None,
        **filters,  # type: ignore[arg-type]
    )


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn, text=TEXT)


def first_date(scene: Scene) -> TemporalToRecord:
    return stated(scene, "2024-03-04", date(2024, 3, 4))


def second_date(scene: Scene) -> TemporalToRecord:
    return stated(scene, "2024-03-18", date(2024, 3, 18))


# --- recording ----------------------------------------------------------------------------------


def test_an_observation_is_one_unverified_fact_with_its_content_time_and_two_kinds_of_evidence(
    db: Database, scene: Scene
) -> None:
    first_row = TEXT.index(ROW)
    result = record(db, scene, creatinine(scene, row_after=first_row, time=first_date(scene)))
    assert (result.created, result.corroborated) == (1, 0)
    c = scene.conn
    assert count(c, "fact", "fact_type = 'observation'") == 1
    assert (count(c, "fact_revision"), count(c, "fact_observation"), count(c, "fact_temporal")) == (
        1,
        1,
        1,
    )
    assert count(c, "source_span") == 2  # the quote, and the words of the time
    assert count(c, "evidence_link", "role = 'supports'") == 1
    assert count(c, "evidence_link", "role = 'context'") == 1

    (fact,) = listing(db, scene).items
    assert (fact.fact_type, fact.origin, fact.verification_state) == (
        "observation",
        "ai_extracted",
        "unverified",
    )
    assert fact.content == ObservationContent(
        name="Creatinine",
        value_text="92",
        value_numeric=Decimal("92"),
        unit="umol/L",
        reference_range=None,
        flag="high",
    )
    assert fact.temporal is not None
    assert (fact.temporal.basis, fact.temporal.phrase, fact.temporal.start) == (
        "stated_date",
        "2024-03-04",
        date(2024, 3, 4),
    )
    context = [e for e in fact.evidence if e.role == "context"]
    assert [e.quote for e in context] == ["2024-03-04"]
    assert fact.temporal.phrase_evidence_id == context[0].id


def test_a_medication_statement_is_recorded_as_stated_and_never_as_an_order(
    db: Database, scene: Scene
) -> None:
    record(db, scene, metformin(scene))
    (fact,) = listing(db, scene).items
    assert fact.fact_type == "medication_statement"
    assert fact.content == MedicationContent(
        substance="Metformin",
        dose="500 mg",
        route="orally",
        frequency="twice daily",
        status="taking",
        status_text="restarted",
    )
    assert fact.verification_state == "unverified"


def test_a_time_the_document_does_not_state_is_recorded_as_not_stated(
    db: Database, scene: Scene
) -> None:
    record(db, scene, creatinine(scene, row_after=0, time=NOT_STATED))
    (fact,) = listing(db, scene).items
    assert fact.temporal is not None
    assert (fact.temporal.basis, fact.temporal.phrase, fact.temporal.start) == (
        "not_stated",
        None,
        None,
    )
    assert count(scene.conn, "evidence_link", "role = 'context'") == 0


def test_a_medication_with_no_status_words_has_no_status(db: Database, scene: Scene) -> None:
    record(db, scene, metformin(scene, status=None, status_text=None))
    (fact,) = listing(db, scene).items
    assert isinstance(fact.content, MedicationContent)
    assert (fact.content.status, fact.content.status_text) == (None, None)


# --- identity: the same words under different times --------------------------------------------


def test_repeated_values_on_different_collection_dates_are_distinct_facts(
    db: Database, scene: Scene
) -> None:
    first_row = TEXT.index(ROW)
    second_row = TEXT.index(ROW, first_row + 1)
    result = record(
        db,
        scene,
        creatinine(scene, row_after=first_row, time=first_date(scene)),
        creatinine(scene, row_after=second_row, time=second_date(scene)),
    )
    assert (result.created, result.corroborated) == (2, 0)
    facts = listing(db, scene).items
    assert len(facts) == 2
    assert [f.temporal.phrase for f in facts if f.temporal] == ["2024-03-04", "2024-03-18"]
    # The same value, unit, and quote: only the time tells them apart, and each keeps its own.
    assert {
        (f.content.value_text, f.content.unit)
        for f in facts
        if isinstance(f.content, ObservationContent)
    } == {("92", "umol/L")}


def test_the_same_value_under_the_same_time_at_two_places_is_one_fact_with_both_places(
    db: Database, scene: Scene
) -> None:
    first_row = TEXT.index(ROW)
    second_row = TEXT.index(ROW, first_row + 1)
    same_time = first_date(scene)
    result = record(
        db,
        scene,
        creatinine(scene, row_after=first_row, time=same_time),
        creatinine(scene, row_after=second_row, time=same_time),
    )
    assert (result.created, result.corroborated) == (1, 0)
    (fact,) = listing(db, scene).items
    supports = [e for e in fact.evidence if e.role == "supports"]
    assert len(supports) == 2
    assert count(scene.conn, "fact_temporal") == 1


def test_a_value_with_a_time_and_the_same_value_with_none_are_different_facts(
    db: Database, scene: Scene
) -> None:
    first_row = TEXT.index(ROW)
    result = record(
        db,
        scene,
        creatinine(scene, row_after=first_row, time=first_date(scene)),
        creatinine(scene, row_after=first_row, time=NOT_STATED),
    )
    assert result.created == 2


def test_the_resolved_dates_are_not_part_of_the_identity(db: Database, scene: Scene) -> None:
    """A better resolver must not change which facts exist: the words decide, not the result."""
    first_row = TEXT.index(ROW)
    before = creatinine(scene, row_after=first_row, time=first_date(scene))
    record(db, scene, before)
    later_run = new_extract_run(
        scene.conn, scene.version, scene.parse_run, scene.prompt, status="running", model="m-2"
    )
    resolved_differently = replace(
        before,
        temporal=replace(
            before.temporal,
            start=date(2024, 3, 1),
            end=date(2024, 3, 31),
            precision="month",
            resolver_version="2",
        ),
    )
    result = record(db, scene, resolved_differently, run=later_run)
    assert (result.created, result.corroborated) == (0, 1)


# --- corroboration ------------------------------------------------------------------------------


def test_a_second_run_corroborates_and_stores_no_time_of_its_own(
    db: Database, scene: Scene
) -> None:
    first_row = TEXT.index(ROW)
    fact = creatinine(scene, row_after=first_row, time=first_date(scene))
    record(db, scene, fact)
    second = new_extract_run(
        scene.conn, scene.version, scene.parse_run, scene.prompt, status="running", model="m-2"
    )
    result = record(db, scene, fact, run=second)
    assert (result.created, result.corroborated) == (0, 1)
    c = scene.conn
    assert count(c, "fact") == 1
    assert count(c, "fact_temporal") == 1  # revision 1 is immutable: the first reading stands
    assert count(c, "evidence_link", "role = 'context'") == 1
    assert count(c, "evidence_link", "role = 'supports'") == 2  # one per run
    assert {
        r["processing_run_id"]
        for r in c.execute(
            "SELECT processing_run_id FROM evidence_link WHERE role = 'context'"
        ).fetchall()
    } == {scene.run}


def test_a_condition_and_an_observation_never_share_an_identity(db: Database, scene: Scene) -> None:
    first_row = TEXT.index(ROW)
    as_condition = ConditionToRecord(
        condition_text="Creatinine",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        span=span(scene, ROW, first_row),
    )
    result = record(
        db, scene, as_condition, creatinine(scene, row_after=first_row, time=first_date(scene))
    )
    assert result.created == 2


# --- reading every type -------------------------------------------------------------------------


def _record_one_of_each(db: Database, scene: Scene) -> None:
    record(
        db,
        scene,
        ConditionToRecord(
            condition_text="Creatinine",
            polarity="affirmed",
            experiencer="subject",
            modality="actual",
            certainty="hedged",
            span=span(scene, "Creatinine"),
        ),
        creatinine(scene, row_after=0, time=first_date(scene)),
        metformin(scene),
    )


def test_a_listing_shows_every_type_in_the_order_extracted(db: Database, scene: Scene) -> None:
    _record_one_of_each(db, scene)
    facts = listing(db, scene).items
    assert [f.fact_type for f in facts] == ["condition", "observation", "medication_statement"]
    assert isinstance(facts[0].content, ConditionContent)
    assert facts[0].temporal is None  # a condition has no time: it was never assessed for one
    assert all(f.temporal is not None for f in facts[1:])


def test_a_listing_can_be_limited_to_one_type_and_its_cursor_counts_only_that_type(
    db: Database, scene: Scene
) -> None:
    first_row = TEXT.index(ROW)
    second_row = TEXT.index(ROW, first_row + 1)
    record(
        db,
        scene,
        ConditionToRecord(
            condition_text="Creatinine",
            polarity="affirmed",
            experiencer="subject",
            modality="actual",
            certainty="stated",
            span=span(scene, "Creatinine"),
        ),
        creatinine(scene, row_after=first_row, time=first_date(scene)),
        creatinine(scene, row_after=second_row, time=second_date(scene)),
        metformin(scene),
    )
    only = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=1, cursor=None, fact_type="observation"
    )
    assert [f.fact_type for f in only.items] == ["observation"]
    assert only.next_cursor == "1"
    rest = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=1, cursor=only.next_cursor, fact_type="observation"
    )
    assert [f.fact_type for f in rest.items] == ["observation"]
    assert rest.next_cursor is None
    assert only.items[0].id != rest.items[0].id
    assert [f.fact_type for f in listing(db, scene, fact_type="medication_statement").items] == [
        "medication_statement"
    ]


def test_a_single_fact_is_read_with_its_content_and_time(db: Database, scene: Scene) -> None:
    _record_one_of_each(db, scene)
    by_type = {f.fact_type: f for f in listing(db, scene).items}
    one = fact_service.get_fact(db, by_type["medication_statement"].id)
    assert one.content == by_type["medication_statement"].content
    assert one.temporal == by_type["medication_statement"].temporal


def test_a_document_with_only_an_observation_still_cannot_be_reassigned(
    db: Database, scene: Scene
) -> None:
    record(db, scene, creatinine(scene, row_after=0, time=NOT_STATED))
    with db.transaction() as conn:
        assert fact_service.document_has_facts(conn, scene.document) is True


# --- all or nothing -----------------------------------------------------------------------------


def test_a_bad_fact_in_the_run_leaves_nothing_behind(db: Database, scene: Scene) -> None:
    good = metformin(scene)
    bad = creatinine(scene, row_after=0, time=first_date(scene))
    bad = replace(bad, value_numeric=Decimal("93"))  # not the parse of "92": the database refuses
    with pytest.raises(psycopg.errors.CheckViolation):
        record(db, scene, good, bad)
    for table in ("fact", "fact_temporal", "evidence_link", "source_span", "fact_observation"):
        assert count(scene.conn, table) == 0, table
