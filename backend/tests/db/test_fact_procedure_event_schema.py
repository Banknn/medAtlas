"""The database itself keeps procedures, events, and their time honest.

Migration 0017 (ADR-0021). Each test writes valid rows with the helpers and then breaks one rule.
The rules of observations and medication statements (migration 0014) are tested in
`test_fact_temporal_schema.py`; these are the ones that are new for the two kinds M8 adds, and the
proof that a condition still has no time.
"""

from datetime import date
from typing import Any

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.fact_helpers import (
    PROC_QUOTE,
    PROC_TEXT,
    Scene,
    make_scene,
    shared_span,
    write_event,
    write_fact,
    write_procedure,
)
from tests.db.verification_helpers import (
    insert_decision,
    move_fact,
    write_correction_revision,
)


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn, text=PROC_TEXT)


def _count(conn: Connection, table: str) -> int:
    row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608
    assert row is not None
    return int(row["n"])


# --- a whole procedure and a whole event --------------------------------------------------------


def test_a_whole_procedure_with_its_time_can_be_written(scene: Scene) -> None:
    fact = write_procedure(scene)
    row = scene.conn.execute(
        """
        SELECT f.fact_type, p.procedure_text, t.basis, t.phrase, t.start_date, t.end_date,
               t.precision, l.role
        FROM fact f
        JOIN fact_procedure p ON p.fact_id = f.id
        JOIN fact_temporal t ON t.fact_id = f.id
        JOIN evidence_link l ON l.id = t.phrase_evidence_id
        WHERE f.id = %s
        """,
        (fact,),
    ).fetchone()
    assert row == {
        "fact_type": "procedure",
        "procedure_text": "Appendectomy",
        "basis": "stated_date",
        "phrase": "2024-03-05",
        "start_date": date(2024, 3, 5),
        "end_date": date(2024, 3, 5),
        "precision": "day",
        "role": "context",
    }


def test_a_whole_event_with_its_time_can_be_written(scene: Scene) -> None:
    fact = write_event(scene)
    row = scene.conn.execute(
        """
        SELECT f.fact_type, e.event_text, t.basis, t.start_date
        FROM fact f
        JOIN fact_event e ON e.fact_id = f.id
        JOIN fact_temporal t ON t.fact_id = f.id
        WHERE f.id = %s
        """,
        (fact,),
    ).fetchone()
    assert row == {
        "fact_type": "event",
        "event_text": "Admitted",
        "basis": "stated_date",
        "start_date": date(2024, 3, 4),
    }


def test_a_procedure_or_event_whose_note_gives_no_time_has_a_not_stated_row(scene: Scene) -> None:
    """Unknown stays unknown: no phrase, no evidence, no dates, certainty unknown."""
    unstated: dict[str, Any] = {
        "basis": "not_stated",
        "phrase": None,
        "temporal_certainty": "unknown",
        "start_date": None,
        "end_date": None,
        "precision": None,
    }
    assert write_procedure(scene, phrase_quote=None, temporal=unstated)
    assert write_event(scene, phrase_quote=None, temporal=unstated)


def test_a_procedure_and_an_event_keep_the_unresolved_time_the_note_states(scene: Scene) -> None:
    unresolved: dict[str, Any] = {
        "basis": "unresolved",
        "start_date": None,
        "end_date": None,
        "precision": None,
    }
    assert write_procedure(scene, temporal=unresolved)
    assert write_event(scene, temporal=unresolved)


# --- a fact is written whole --------------------------------------------------------------------


def test_a_procedure_without_its_content_is_refused_at_commit(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="procedure content"):
        write_procedure(scene, with_content=False)


def test_an_event_without_its_content_is_refused_at_commit(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="event content"):
        write_event(scene, with_content=False)


@pytest.mark.parametrize("writer", [write_procedure, write_event])
def test_a_procedure_or_event_without_its_time_is_refused_at_commit(
    scene: Scene, writer: Any
) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="temporal context"):
        writer(scene, with_temporal=False, phrase_quote=None)


@pytest.mark.parametrize("writer", [write_procedure, write_event])
def test_a_procedure_or_event_without_support_is_refused_at_commit(
    scene: Scene, writer: Any
) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="must have evidence"):
        writer(scene, supports=False)


def test_a_condition_still_has_no_time(scene: Scene) -> None:
    """The type check that admits four kinds to `fact_temporal` still refuses a condition."""
    fact = write_fact(scene, span=shared_span(scene, PROC_QUOTE))
    with pytest.raises(errors.CheckViolation, match="fact_temporal_fact_type_check"):
        scene.conn.execute(
            "INSERT INTO fact_temporal (fact_id, revision_number, fact_type, basis, "
            "temporal_certainty, resolver_version) VALUES (%s, 1, 'condition', 'not_stated', "
            "'unknown', '1')",
            (fact,),
        )


# --- the typed content belongs to its own kind ---------------------------------------------------


def test_procedure_content_cannot_be_attached_to_an_event(scene: Scene) -> None:
    """The kind is carried by a composite foreign key: a table cannot hold another kind's fact."""
    event = write_event(scene)
    with pytest.raises(errors.ForeignKeyViolation):
        scene.conn.execute(
            "INSERT INTO fact_procedure (fact_id, revision_number, procedure_text) "
            "VALUES (%s, 1, 'Appendectomy')",
            (event,),
        )


def test_event_content_cannot_be_attached_to_a_procedure(scene: Scene) -> None:
    procedure = write_procedure(scene)
    with pytest.raises(errors.ForeignKeyViolation):
        scene.conn.execute(
            "INSERT INTO fact_event (fact_id, revision_number, event_text) "
            "VALUES (%s, 1, 'Admitted')",
            (procedure,),
        )


def test_a_procedure_and_an_event_have_some_text_but_not_a_book(scene: Scene) -> None:
    for text in ("", "   ", "x" * 501):
        with pytest.raises(errors.CheckViolation):
            write_procedure(scene, procedure={"procedure_text": text}, proposal="a")
        with pytest.raises(errors.CheckViolation):
            write_event(scene, event={"event_text": text}, proposal="b")
    assert write_procedure(scene, procedure={"procedure_text": "x" * 500}, proposal="c")
    assert write_event(scene, event={"event_text": "x" * 500}, proposal="d")


# --- nothing is edited or deleted ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "writer", "column"),
    [
        ("fact_procedure", write_procedure, "procedure_text"),
        ("fact_event", write_event, "event_text"),
    ],
)
def test_the_new_tables_are_never_updated_or_deleted(
    scene: Scene, table: str, writer: Any, column: str
) -> None:
    writer(scene)
    before = _count(scene.conn, table)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute(f"UPDATE {table} SET {column} = 'changed'")  # noqa: S608
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute(f"DELETE FROM {table}")  # noqa: S608
    assert _count(scene.conn, table) == before


# --- a corrected revision has the content of its kind ------------------------------------------


def _correction(
    scene: Scene, fact: Any, *, content_table: str | None, content: dict[str, Any]
) -> None:
    with scene.conn.transaction():
        write_correction_revision(scene.conn, fact, content_table=content_table, content=content)
        insert_decision(
            scene.conn, fact, decision="correct", number=1, from_state="unverified", revision=2
        )
        move_fact(scene.conn, fact, state="corrected", number=1)


@pytest.mark.parametrize(
    ("writer", "table", "content"),
    [
        (write_procedure, "fact_procedure", {"procedure_text": "Appendicectomy, as read"}),
        (write_event, "fact_event", {"event_text": "Admission, as read"}),
    ],
)
def test_a_corrected_procedure_or_event_needs_its_content_at_commit(
    scene: Scene, writer: Any, table: str, content: dict[str, Any]
) -> None:
    fact = writer(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="must have its content"):
        _correction(scene, fact, content_table=None, content=content)


@pytest.mark.parametrize(
    ("writer", "table", "content"),
    [
        (write_procedure, "fact_procedure", {"procedure_text": "Appendicectomy, as read"}),
        (write_event, "fact_event", {"event_text": "Admission, as read"}),
    ],
)
def test_a_corrected_procedure_or_event_with_its_content_is_accepted(
    scene: Scene, writer: Any, table: str, content: dict[str, Any]
) -> None:
    fact = writer(scene)
    _correction(scene, fact, content_table=table, content=content)
    state = scene.conn.execute(
        "SELECT verification_state FROM fact WHERE id = %s", (fact,)
    ).fetchone()
    assert state == {"verification_state": "corrected"}


def test_a_later_revision_cannot_have_a_time_of_its_own(scene: Scene) -> None:
    """ADR-0018 D3: a time is not corrected, for the new kinds as for the old (revision 1 only)."""
    fact = write_procedure(scene)
    with pytest.raises(errors.CheckViolation, match="fact_temporal_revision_one"):
        scene.conn.execute(
            "INSERT INTO fact_temporal (fact_id, revision_number, fact_type, basis, "
            "temporal_certainty, resolver_version) VALUES (%s, 2, 'procedure', 'not_stated', "
            "'unknown', '1')",
            (fact,),
        )
