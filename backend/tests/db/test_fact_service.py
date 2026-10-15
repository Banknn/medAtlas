"""Recording extracted facts, and reading them back (ADR-0015)."""

import threading
from dataclasses import replace
from uuid import UUID

import pytest

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import ConditionToRecord, LocatedSpan
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from tests.db.fact_helpers import QUOTE, TEXT, Scene, condition_text, make_scene, new_span
from tests.db.helpers import new_extract_run, new_run, new_segment


def condition(scene: Scene, quote: str = QUOTE, **changes: object) -> ConditionToRecord:
    start = scene.text.index(quote)
    base = ConditionToRecord(
        condition_text=quote,
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        span=LocatedSpan(scene.segment, start, start + len(quote), quote),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def record(db: Database, scene: Scene, *conditions: ConditionToRecord, run: UUID | None = None):  # type: ignore[no-untyped-def]
    with db.transaction() as conn:
        return fact_service.record_extracted_facts(
            conn,
            subject_id=scene.subject,
            document_version_id=scene.version,
            run_id=run or scene.run,
            facts=conditions,
        )


def another_run(scene: Scene, **columns: object) -> UUID:
    return new_extract_run(
        scene.conn, scene.version, scene.parse_run, scene.prompt, status="running", **columns
    )


def count(scene: Scene, table: str) -> int:
    row = scene.conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608
    assert row is not None
    n: int = row["n"]
    return n


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn)


# --- recording ----------------------------------------------------------------------------------


def test_a_new_condition_becomes_one_unverified_fact_with_its_revision_and_evidence(
    db: Database, scene: Scene
) -> None:
    result = record(db, scene, condition(scene))
    assert (result.created, result.corroborated) == (1, 0)
    for table, expected in (
        ("fact", 1),
        ("fact_revision", 1),
        ("fact_condition", 1),
        ("source_span", 1),
        ("evidence_link", 1),
    ):
        assert count(scene, table) == expected, table
    fact = scene.conn.execute(
        "SELECT origin, verification_state, processing_run_id FROM fact"
    ).fetchone()
    assert fact == {
        "origin": "ai_extracted",
        "verification_state": "unverified",
        "processing_run_id": scene.run,
    }


def test_several_conditions_are_recorded_in_the_order_given(db: Database, scene: Scene) -> None:
    result = record(
        db, scene, condition(scene, "type 2 diabetes mellitus"), condition(scene, "chest pain")
    )
    assert result.created == 2
    page = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=10, cursor=None
    )
    assert [condition_text(f) for f in page.items] == ["type 2 diabetes mellitus", "chest pain"]


# --- idempotent re-extraction -------------------------------------------------------------------


def test_extracting_again_creates_no_fact_and_records_the_new_run_as_corroboration(
    db: Database, scene: Scene
) -> None:
    record(db, scene, condition(scene))
    before = scene.conn.execute("SELECT * FROM fact").fetchall()
    second = another_run(scene, model="another-model-1")

    result = record(db, scene, condition(scene), run=second)

    assert (result.created, result.corroborated) == (0, 1)
    assert count(scene, "fact") == 1
    assert scene.conn.execute("SELECT * FROM fact").fetchall() == before  # the fact is untouched
    links = scene.conn.execute(
        "SELECT processing_run_id FROM evidence_link ORDER BY created_at"
    ).fetchall()
    assert [row["processing_run_id"] for row in links] == [scene.run, second]


def test_the_same_run_recording_twice_changes_nothing(db: Database, scene: Scene) -> None:
    record(db, scene, condition(scene))
    again = record(db, scene, condition(scene))
    assert (again.created, again.corroborated) == (0, 1)
    assert (count(scene, "fact"), count(scene, "evidence_link")) == (1, 1)


def test_a_new_parse_of_the_same_document_finds_the_same_fact(db: Database, scene: Scene) -> None:
    record(db, scene, condition(scene))
    new_parse = new_run(scene.conn, scene.version, status="succeeded", component_version="2")
    segment = new_segment(scene.conn, scene.version, new_parse, text=TEXT)
    run = new_extract_run(
        scene.conn, scene.version, new_parse, scene.prompt, status="running", component_version="2"
    )
    start = TEXT.index(QUOTE)
    moved = replace(condition(scene), span=LocatedSpan(segment, start, start + len(QUOTE), QUOTE))

    result = record(db, scene, moved, run=run)

    assert (result.created, result.corroborated) == (0, 1)
    assert count(scene, "fact") == 1
    assert count(scene, "source_span") == 2  # the same words, in the new parse's own segment
    assert count(scene, "evidence_link") == 2


def test_a_different_assertion_about_the_same_words_is_a_different_fact(
    db: Database, scene: Scene
) -> None:
    record(db, scene, condition(scene))
    result = record(
        db, scene, condition(scene, polarity="negated"), run=another_run(scene, model="m-2")
    )
    assert (result.created, result.corroborated) == (1, 0)
    assert count(scene, "fact") == 2


def test_the_same_condition_for_another_subject_is_a_separate_fact(
    db: Database, conn: Connection
) -> None:
    one, two = make_scene(conn, label="SYN-0001"), make_scene(conn, label="SYN-0002")
    assert record(db, one, condition(one)).created == 1
    assert record(db, two, condition(two)).created == 1
    assert count(one, "fact") == 2


def test_two_runs_recording_the_same_proposal_at_once_make_one_fact(
    db: Database, scene: Scene
) -> None:
    runs = [scene.run, another_run(scene, model="m-2"), another_run(scene, model="m-3")]
    results = []
    errors: list[BaseException] = []
    barrier = threading.Barrier(len(runs))

    def work(run: UUID) -> None:
        try:
            barrier.wait()
            results.append(record(db, scene, condition(scene), run=run))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(run,)) for run in runs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert sum(r.created for r in results) == 1
    assert sum(r.corroborated for r in results) == 2
    assert (count(scene, "fact"), count(scene, "evidence_link")) == (1, 3)


# --- all or nothing -----------------------------------------------------------------------------


def test_a_failure_part_way_through_leaves_none_of_the_run_s_facts(
    db: Database, scene: Scene
) -> None:
    good = condition(scene)
    broken = replace(
        condition(scene, "chest pain"),
        span=LocatedSpan(scene.segment, 0, 10, "not the text"),  # the database refuses this span
    )
    with pytest.raises(Exception, match="exactly the segment text"):
        record(db, scene, good, broken)
    for table in ("fact", "fact_revision", "fact_condition", "source_span", "evidence_link"):
        assert count(scene, table) == 0, table


# --- reading ------------------------------------------------------------------------------------


def test_a_fact_is_listed_with_origin_state_certainty_and_where_it_came_from(
    db: Database, scene: Scene
) -> None:
    record(db, scene, condition(scene, certainty="hedged"))
    (fact,) = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=10, cursor=None
    ).items
    assert (fact.origin, fact.verification_state, fact.certainty) == (
        "ai_extracted",
        "unverified",
        "hedged",
    )
    assert (fact.polarity, fact.experiencer, fact.modality) == ("affirmed", "subject", "actual")
    assert (condition_text(fact), fact.revision_number, fact.fact_type) == (QUOTE, 1, "condition")
    assert (fact.producer.run_id, fact.producer.provider, fact.producer.model) == (
        scene.run,
        "replay",
        "recorded-model-1",
    )
    (evidence,) = fact.evidence
    assert (evidence.quote, evidence.segment_path, evidence.segment_text) == (QUOTE, "p1", TEXT)
    assert TEXT[evidence.start_offset : evidence.end_offset] == QUOTE


def test_a_version_lists_only_the_facts_evidenced_in_it(db: Database, scene: Scene) -> None:
    record(db, scene, condition(scene))
    other = make_scene(scene.conn, label="SYN-0002", text="Another note about asthma only.")
    record(db, other, condition(other, "asthma"))
    mine = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=10, cursor=None
    )
    assert [condition_text(f) for f in mine.items] == [QUOTE]


def test_facts_are_paged_in_a_stable_order(db: Database, scene: Scene) -> None:
    record(db, scene, condition(scene, "type 2 diabetes mellitus"), condition(scene, "chest pain"))
    first = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=1, cursor=None
    )
    assert [condition_text(f) for f in first.items] == ["type 2 diabetes mellitus"]
    assert first.next_cursor == "1"
    second = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=1, cursor=first.next_cursor
    )
    assert [condition_text(f) for f in second.items] == ["chest pain"]
    assert second.next_cursor is None


@pytest.mark.parametrize(
    "cursor", ["abc", "-1", "1.5", " 1", "\u0661"]
)  # the last: an Arabic-Indic digit
def test_a_malformed_cursor_is_refused(db: Database, scene: Scene, cursor: str) -> None:
    with pytest.raises(AppError) as error:
        fact_service.list_facts_for_version(
            db, scene.document, scene.version, limit=1, cursor=cursor
        )
    assert error.value.code == "invalid_cursor"


def test_an_unknown_version_is_not_found(db: Database, scene: Scene) -> None:
    with pytest.raises(AppError) as error:
        fact_service.list_facts_for_version(db, scene.document, scene.run, limit=1, cursor=None)
    assert error.value.code == "document_version_not_found"


def test_a_version_with_no_facts_has_an_empty_page(db: Database, scene: Scene) -> None:
    page = fact_service.list_facts_for_version(
        db, scene.document, scene.version, limit=10, cursor=None
    )
    assert (page.items, page.next_cursor) == ([], None)


def test_one_fact_is_read_with_all_its_evidence(db: Database, scene: Scene) -> None:
    record(db, scene, condition(scene))
    fact_id = scene.conn.execute("SELECT id FROM fact").fetchone()
    assert fact_id is not None
    record(db, scene, condition(scene), run=another_run(scene, model="m-2"))
    fact = fact_service.get_fact(db, fact_id["id"])
    assert len(fact.evidence) == 2
    assert {e.processing_run_id for e in fact.evidence} >= {scene.run}


def test_an_unknown_fact_is_not_found(db: Database) -> None:
    with pytest.raises(AppError) as error:
        fact_service.get_fact(db, UUID(int=1))
    assert error.value.code == "fact_not_found"


# --- reassignment -------------------------------------------------------------------------------


def test_a_document_with_a_fact_is_reported_as_having_derived_data(
    db: Database, scene: Scene
) -> None:
    with db.transaction() as conn:
        assert fact_service.document_has_facts(conn, scene.document) is False
    record(db, scene, condition(scene))
    with db.transaction() as conn:
        assert fact_service.document_has_facts(conn, scene.document) is True


def test_a_document_that_is_only_cited_by_a_fact_also_has_derived_data(
    db: Database, conn: Connection
) -> None:
    """Evidence in another document ties that document to the fact too.

    Keys are per document version, so extraction does not cite a second document today. The
    reassignment rule does not depend on that: it looks at every evidence link.
    """
    from tests.db.helpers import new_document, new_version

    first = make_scene(conn)
    record(db, first, condition(first))
    document = new_document(conn, subject_id=first.subject)
    version = new_version(conn, document, content=b"second document")
    parse = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse, text=TEXT)
    run = new_extract_run(conn, version, parse, first.prompt, status="running")
    start = TEXT.index(QUOTE)
    span = new_span(conn, segment, start, start + len(QUOTE), QUOTE)
    row = conn.execute("SELECT id FROM fact WHERE subject_id = %s", (first.subject,)).fetchone()
    assert row is not None
    conn.execute(
        "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id) "
        "VALUES (%s, %s, %s)",
        (row["id"], span, run),
    )
    with db.transaction() as tx:
        assert fact_service.document_has_facts(tx, document) is True


def test_the_same_wording_in_another_document_of_the_subject_is_a_separate_fact(
    db: Database, conn: Connection
) -> None:
    """Two visits that both say it are two mentions, not one shared fact (ADR-0015, 2026-10-14)."""
    from tests.db.helpers import new_document, new_version

    first = make_scene(conn)
    record(db, first, condition(first))
    document = new_document(conn, subject_id=first.subject)
    version = new_version(conn, document, content=b"second visit")
    parse = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse, text=TEXT)
    run = new_extract_run(conn, version, parse, first.prompt, status="running")
    start = TEXT.index(QUOTE)
    cited = replace(condition(first), span=LocatedSpan(segment, start, start + len(QUOTE), QUOTE))
    with db.transaction() as tx:
        result = fact_service.record_extracted_facts(
            tx,
            subject_id=first.subject,
            document_version_id=version,
            run_id=run,
            facts=[cited],
        )
    assert (result.created, result.corroborated) == (1, 0)
    assert count(first, "fact") == 2
    with db.transaction() as tx:
        assert fact_service.document_has_facts(tx, document) is True


def _two_places(conn: Connection, scene: Scene) -> tuple[ConditionToRecord, ConditionToRecord]:
    """The same negated condition, worded alike, in the scene's paragraph and in a second one."""
    second = new_segment(
        conn,
        scene.version,
        scene.parse_run,
        ordinal=2,
        path="p2",
        text="Again: no chest pain today.",
    )
    here = ConditionToRecord(
        condition_text="chest pain",
        polarity="negated",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        span=LocatedSpan(scene.segment, 0, 13, "No chest pain"),
    )
    there = replace(here, span=LocatedSpan(second, 7, 20, "no chest pain"))
    return here, there


def test_the_same_wording_at_a_second_place_in_one_version_is_more_evidence_for_one_fact(
    db: Database, conn: Connection
) -> None:
    scene = make_scene(conn, text="No chest pain at rest.")
    here, there = _two_places(conn, scene)
    result = record(db, scene, here, there)
    assert (result.created, result.corroborated) == (1, 0)  # found by this run, not "already known"
    assert (count(scene, "fact"), count(scene, "evidence_link")) == (1, 2)
    assert count(scene, "source_span") == 2


def test_a_later_run_on_the_same_version_corroborates_a_fact_with_two_places(
    db: Database, conn: Connection
) -> None:
    scene = make_scene(conn, text="No chest pain at rest.")
    here, there = _two_places(conn, scene)
    record(db, scene, here, there)
    again = record(db, scene, here, there, run=another_run(scene, model="recorded-model-2"))
    assert (again.created, again.corroborated) == (0, 2)
    assert count(scene, "fact") == 1
