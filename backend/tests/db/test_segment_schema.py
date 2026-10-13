"""The database itself must refuse segments that break the structure rules (DATA-MODEL 3.4).

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from uuid import UUID, uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.helpers import new_document, new_run, new_segment, new_version


def _parsed_version(conn: Connection, content: bytes = b"Synthetic text.") -> tuple[UUID, UUID]:
    """A document version with one succeeded parse run: (version id, run id)."""
    version = new_version(conn, new_document(conn), content=content)
    return version, new_run(conn, version, status="succeeded")


# --- what a segment is --------------------------------------------------------------------------


def test_a_section_with_a_paragraph_in_it_can_be_recorded(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    section = new_segment(conn, version, run, kind="section", ordinal=1, path="s1", text="Plan")
    assert new_segment(
        conn, version, run, kind="paragraph", ordinal=2, path="s1/p1", parent_id=section
    )


def test_a_segment_needs_a_known_kind_a_positive_ordinal_and_some_text(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, kind="table")
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, ordinal=0)
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, text="")


@pytest.mark.parametrize(
    "path", ["", "p", "p0", "x1", "p1/", "/p1", "p1//p2", "P1", "p01", "p1/p2/"]
)
def test_a_path_must_be_a_chain_of_numbered_steps(conn: Connection, path: str) -> None:
    version, run = _parsed_version(conn)
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, path=path)


def test_a_path_names_the_kind_of_segment_it_addresses(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, kind="paragraph", path="s1")
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, kind="section", path="p1")


def test_a_parse_run_has_one_segment_per_ordinal_and_one_per_path(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    new_segment(conn, version, run, ordinal=1, path="p1")
    with pytest.raises(errors.UniqueViolation):
        new_segment(conn, version, run, ordinal=1, path="p2")
    with pytest.raises(errors.UniqueViolation):
        new_segment(conn, version, run, ordinal=2, path="p1")


def test_two_parses_of_one_version_can_each_have_their_own_segments(conn: Connection) -> None:
    version, first = _parsed_version(conn)
    second = new_run(conn, version, status="succeeded", component_version="2")
    new_segment(conn, version, first)
    assert new_segment(conn, version, second)


# --- which run and version a segment belongs to -------------------------------------------------


def test_a_segment_must_belong_to_a_run_of_the_version_it_names(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    other_version, _ = _parsed_version(conn, b"another version")
    with pytest.raises(errors.ForeignKeyViolation):
        new_segment(conn, other_version, run)
    with pytest.raises(errors.ForeignKeyViolation):
        new_segment(conn, version, uuid4())
    with pytest.raises(errors.ForeignKeyViolation):
        new_segment(conn, uuid4(), run)


# --- parents ------------------------------------------------------------------------------------


def test_a_segment_has_a_parent_exactly_when_its_path_has_more_than_one_step(
    conn: Connection,
) -> None:
    version, run = _parsed_version(conn)
    section = new_segment(conn, version, run, kind="section", ordinal=1, path="s1", text="Plan")
    with pytest.raises(errors.CheckViolation):
        new_segment(conn, version, run, ordinal=2, path="s1/p1")  # nested path, no parent
    with pytest.raises(errors.CheckViolation):
        new_segment(
            conn, version, run, ordinal=3, path="p1", parent_id=section
        )  # parent, root path


def test_a_parent_must_exist(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    with pytest.raises(errors.ForeignKeyViolation):
        new_segment(conn, version, run, ordinal=2, path="s1/p1", parent_id=uuid4())


def test_a_parent_must_belong_to_the_same_parse_run(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    other_run = new_run(conn, version, status="succeeded", component_version="2")
    section_elsewhere = new_segment(
        conn, version, other_run, kind="section", ordinal=1, path="s1", text="Plan"
    )
    with pytest.raises(errors.ForeignKeyViolation):
        new_segment(conn, version, run, ordinal=1, path="s1/p1", parent_id=section_elsewhere)


def test_only_a_section_can_be_a_parent(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    paragraph = new_segment(conn, version, run, kind="paragraph", ordinal=1, path="p1")
    with pytest.raises(errors.ForeignKeyViolation):
        new_segment(conn, version, run, ordinal=2, path="p1/p1", parent_id=paragraph)


def test_sections_can_nest(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    outer = new_segment(conn, version, run, kind="section", ordinal=1, path="s1", text="Outer")
    assert new_segment(
        conn, version, run, kind="section", ordinal=2, path="s1/s1", parent_id=outer, text="Inner"
    )


# --- segments are immutable ---------------------------------------------------------------------


def test_a_segment_can_never_be_changed_or_deleted(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    segment = new_segment(conn, version, run, text="Original wording.")
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute("UPDATE segment SET text = 'Edited wording.' WHERE id = %s", (segment,))
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute("DELETE FROM segment WHERE id = %s", (segment,))
    row = conn.execute("SELECT text FROM segment WHERE id = %s", (segment,)).fetchone()
    assert row == {"text": "Original wording."}


def test_a_run_that_produced_segments_cannot_be_deleted(conn: Connection) -> None:
    version, run = _parsed_version(conn)
    new_segment(conn, version, run)
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM processing_run WHERE id = %s", (run,))
