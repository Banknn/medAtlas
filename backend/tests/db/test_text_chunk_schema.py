"""The database itself must refuse chunks that break the rules (DATA-MODEL 3.16, ADR-0024).

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from uuid import UUID

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.helpers import (
    new_chunk,
    new_chunk_run,
    new_document,
    new_run,
    new_segment,
    new_version,
)

TEXT = "Synthetic note about chest pain and hypertension."


def _parsed(conn: Connection, text: str = TEXT) -> tuple[UUID, UUID, UUID]:
    """A version with one succeeded parse holding one segment: (version, parse run, segment)."""
    version = new_version(conn, new_document(conn), content=text.encode())
    parse = new_run(conn, version, status="succeeded")
    return version, parse, new_segment(conn, version, parse, text=text)


def _chunk_run(conn: Connection, version: UUID, parse: UUID) -> UUID:
    return new_chunk_run(conn, version, parse, status="succeeded")


# --- what a chunk is ----------------------------------------------------------------------------


def test_a_chunk_of_a_whole_segment_can_be_recorded_and_is_searchable(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    chunk = new_chunk(conn, run, version, parse, segment, text=TEXT)
    row = conn.execute(
        "SELECT tsv @@ websearch_to_tsquery('simple', 'Chest PAIN') AS hit, run_stage"
        " FROM text_chunk WHERE id = %s",
        (chunk,),
    ).fetchone()
    assert row is not None
    assert row["hit"] is True
    assert row["run_stage"] == "chunk"


def test_a_chunk_can_be_a_piece_in_the_middle_of_a_segment(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    piece = TEXT[10:21]
    assert new_chunk(conn, run, version, parse, segment, start_offset=10, text=piece)


def test_offsets_count_characters_not_bytes(conn: Connection) -> None:
    text = "Café ไทย note, fever."
    version, parse, segment = _parsed(conn, text)
    run = _chunk_run(conn, version, parse)
    assert new_chunk(conn, run, version, parse, segment, start_offset=5, text=text[5:9])


# --- the text is the segment's text -------------------------------------------------------------


def test_a_chunk_must_be_exactly_the_segment_text_at_its_offsets(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    with pytest.raises(errors.IntegrityError):
        new_chunk(conn, run, version, parse, segment, start_offset=0, text="Another note about p")
    with pytest.raises(errors.IntegrityError):
        # the right words at the wrong place
        new_chunk(conn, run, version, parse, segment, start_offset=1, text=TEXT[:11])


def test_a_chunk_cannot_reach_past_the_end_of_its_segment(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    with pytest.raises(errors.IntegrityError):
        new_chunk(conn, run, version, parse, segment, start_offset=len(TEXT) - 3, text="pressure")


def test_a_chunk_is_never_empty_and_never_too_long_to_index(conn: Connection) -> None:
    long_text = ("word " * 900).strip()  # 4,499 characters
    version, parse, segment = _parsed(conn, long_text)
    run = _chunk_run(conn, version, parse)
    with pytest.raises(errors.CheckViolation):
        new_chunk(conn, run, version, parse, segment, text=long_text)
    with pytest.raises(errors.CheckViolation):
        new_chunk(conn, run, version, parse, segment, start_offset=0, end_offset=0, text="")
    assert new_chunk(conn, run, version, parse, segment, text=long_text[:4000])


# --- where a chunk comes from -------------------------------------------------------------------


def test_a_chunk_must_belong_to_a_chunk_run(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    # the parse run is a run of this version, but it is not a `chunk` run
    with pytest.raises(errors.ForeignKeyViolation):
        new_chunk(conn, parse, version, parse, segment, text=TEXT)


def test_a_chunk_must_name_the_version_its_run_read(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    other_version, _, _ = _parsed(conn, "Another synthetic document.")
    with pytest.raises(errors.ForeignKeyViolation):
        new_chunk(conn, run, other_version, parse, segment, text=TEXT)


def test_a_chunk_must_be_in_the_parse_its_run_read(conn: Connection) -> None:
    version, parse, _ = _parsed(conn)
    later_parse = new_run(conn, version, status="succeeded", component_version="2")
    # a second parse of the same version, with its own segment of the same words
    later_segment = new_segment(conn, version, later_parse, text=TEXT)
    run = _chunk_run(conn, version, parse)
    with pytest.raises(errors.ForeignKeyViolation):
        new_chunk(conn, run, version, parse, later_segment, text=TEXT)  # the run read `parse`
    with pytest.raises(errors.ForeignKeyViolation):
        new_chunk(conn, run, version, later_parse, later_segment, text=TEXT)  # not `later_parse`


def test_one_run_cannot_chunk_the_same_range_twice(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    new_chunk(conn, run, version, parse, segment, text=TEXT)
    with pytest.raises(errors.UniqueViolation):
        new_chunk(conn, run, version, parse, segment, text=TEXT)


def test_two_chunk_runs_can_each_chunk_the_same_segment(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    first = _chunk_run(conn, version, parse)
    second = new_chunk_run(conn, version, parse, status="succeeded", component_version="2")
    assert new_chunk(conn, first, version, parse, segment, text=TEXT)
    assert new_chunk(conn, second, version, parse, segment, text=TEXT)


# --- the stage ----------------------------------------------------------------------------------


def test_a_chunk_run_reads_one_parse_and_names_no_model(conn: Connection) -> None:
    version, parse, _ = _parsed(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, stage="chunk", component_name="chunk_text", component_version="1")
    with pytest.raises(errors.CheckViolation):
        new_chunk_run(conn, version, parse, provider="replay", model="recorded-model-1")


def test_the_parse_a_chunk_run_reads_must_be_a_parse(conn: Connection) -> None:
    version, parse, _ = _parsed(conn)
    chunk_run = _chunk_run(conn, version, parse)
    with pytest.raises(errors.ForeignKeyViolation):
        new_chunk_run(conn, version, chunk_run, component_version="2")


def test_a_parse_still_has_no_parent(conn: Connection) -> None:
    version, parse, _ = _parsed(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, parent_run_id=parse, component_version="2")


# --- derived data is never changed --------------------------------------------------------------


def test_a_chunk_can_never_be_changed_or_deleted(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    chunk = new_chunk(conn, run, version, parse, segment, text=TEXT)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute("UPDATE text_chunk SET text = 'x' WHERE id = %s", (chunk,))
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute("DELETE FROM text_chunk WHERE id = %s", (chunk,))


def test_a_run_that_produced_chunks_cannot_be_deleted(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    new_chunk(conn, run, version, parse, segment, text=TEXT)
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM processing_run WHERE id = %s", (run,))


# --- the indexes --------------------------------------------------------------------------------


def test_the_chunk_index_serves_a_search(conn: Connection) -> None:
    version, parse, segment = _parsed(conn)
    run = _chunk_run(conn, version, parse)
    new_chunk(conn, run, version, parse, segment, text=TEXT)
    conn.execute("SET enable_seqscan = off")  # the database is private to this test
    plan = conn.execute(
        "EXPLAIN SELECT id FROM text_chunk WHERE tsv @@ websearch_to_tsquery('simple', 'pain')"
    ).fetchall()
    assert "text_chunk_tsv_idx" in "\n".join(str(row) for row in plan)
