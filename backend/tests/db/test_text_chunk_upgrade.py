"""Migrating a database that holds M10's runs, segments, and facts must not change any (0019).

Migrations 0001 to 0018 are applied to an empty database; documents with their parses, and facts of
all five kinds with a decision and a correction, are written; then migration 0019 is applied.
Every row of the runs, the segments, and the fact tables must be identical afterwards; the old
facts must be found by a search at once (the new indexes are built over rows that already exist);
and the old parse must then be chunkable, with the new rules holding beside the old rows (ADR-0024).
"""

import shutil
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.rows import dict_row

from medatlas.platform import migrations
from medatlas.platform.db import Database
from medatlas.processing.service import worker_service
from medatlas.search.service import chunk_service, search_service
from medatlas.search.type.search import SearchFilters
from tests.db.fact_helpers import (
    MED_TEXT,
    OBS_TEXT,
    PROC_TEXT,
    TEXT,
    make_scene,
    write_event,
    write_fact,
    write_medication,
    write_observation,
    write_procedure,
)
from tests.db.helpers import new_chunk, new_chunk_run
from tests.db.verification_helpers import correct, decide

LAST_M10_MIGRATION = "0018_synthetic_generator"

# Every column a run, a segment, and a fact had before 0019. A column added later is not listed.
SNAPSHOT = {
    "processing_run": "id, stage, document_version_id, status, attempt, retry_of_run_id, "
    "component_name, component_version, queued_at, started_at, finished_at, error_code, "
    "parent_run_id, prompt_version_id, provider, model, proposals_accepted, "
    "proposals_corroborated, proposals_rejected",
    "segment": "id, document_version_id, parse_run_id, kind, ordinal, path, parent_id, text",
    "fact": "id, subject_id, fact_type, origin, verification_state, last_decision_number, "
    "processing_run_id, proposal_key, created_at",
    "fact_revision": "fact_id, revision_number, fact_type, polarity, experiencer, modality, "
    "certainty, created_by_run_id, created_by_user_id, created_at",
    "fact_condition": "fact_id, revision_number, fact_type, condition_text",
    "fact_observation": "fact_id, revision_number, fact_type, name, value_text, value_numeric, "
    "unit, reference_range, flag",
    "fact_medication_statement": "fact_id, revision_number, fact_type, substance, dose, route, "
    "frequency, status, status_text",
    "fact_procedure": "fact_id, revision_number, fact_type, procedure_text",
    "fact_event": "fact_id, revision_number, fact_type, event_text",
    "verification_decision": "id, fact_id, decision_number, decision, from_state, to_state, "
    "revision_number, reviewer_id, reason, decided_at",
}


def _snapshot(conn: psycopg.Connection[Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        table: conn.execute(
            f"SELECT {columns} FROM {table} ORDER BY 1, 2"  # noqa: S608  (constant names)
        ).fetchall()
        for table, columns in SNAPSHOT.items()
    }


def _older_migrations(target: Path) -> Path:
    older = [m for m in migrations.available_ids() if m <= LAST_M10_MIGRATION]
    target.mkdir()
    for migration_id in older:
        shutil.copy(migrations.MIGRATIONS_DIR / f"{migration_id}.sql", target)
    return target


def _write_old_data(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """A subject with a condition (verified, then a correction on another), an observation, a
    medication statement, a procedure, and an event, each in a document with a parse."""
    condition = make_scene(conn, text=TEXT, label="SYN-0001")
    corrected_scene = make_scene(conn, text=TEXT, label="SYN-0002")
    corrected = write_fact(corrected_scene, proposal="other")
    verified = write_fact(condition)
    write_observation(make_scene(conn, text=OBS_TEXT, label="SYN-0003"))
    write_medication(make_scene(conn, text=MED_TEXT, label="SYN-0004"))
    procedures = make_scene(conn, text=PROC_TEXT, label="SYN-0005")
    write_procedure(procedures)
    write_event(procedures)
    decide(conn, verified, "verify")
    correct(conn, corrected, revision=2)
    return {"condition": condition, "verified": verified}


def test_migrating_a_database_with_runs_segments_and_facts_changes_none_of_them(
    empty_database_url: str, tmp_path: Path
) -> None:
    older = migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m10"))
    assert older[-1] == LAST_M10_MIGRATION
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        _write_old_data(conn)
        before = _snapshot(conn)
    assert len(before["processing_run"]) == 10  # a parse and an extract run in each of five scenes
    assert len(before["fact"]) == 6

    applied = migrations.apply_pending(empty_database_url)
    assert applied == [m for m in migrations.available_ids() if m > LAST_M10_MIGRATION]
    assert applied[0] == "0019_text_chunk"

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert _snapshot(conn) == before  # not one row of the old tables changed
        assert conn.execute("SELECT count(*) AS n FROM text_chunk").fetchone() == {"n": 0}


def test_facts_written_before_the_upgrade_are_found_by_a_search_at_once(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m10"))
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        _write_old_data(conn)
        conn.execute("ANALYZE")
        subjects = {
            r["display_label"]: r["id"]
            for r in conn.execute("SELECT id, display_label FROM subject")
        }
    migrations.apply_pending(empty_database_url)

    database = Database(empty_database_url)
    database.open()
    try:

        def found(label: str, words: str) -> tuple[int, int]:
            results = search_service.search_subject(
                database, subjects[label], words, filters=SearchFilters(), limit=20
            )
            return results.passages.total, results.facts.total

        # Facts need no chunk to be found; no version has been prepared, so no passage is.
        assert found("SYN-0001", "diabetes") == (0, 1)
        assert found("SYN-0003", "haemoglobin") == (0, 1)
        assert found("SYN-0004", "metformin") == (0, 1)
        assert found("SYN-0005", "appendectomy") == (0, 1)
        # A fact is found by its current words: SYN-0002's correction is its latest revision.
        assert found("SYN-0002", "reviewer") == (0, 1)
        assert found("SYN-0002", "diabetes") == (0, 1)
        # ... and never in another subject.
        assert found("SYN-0001", "reviewer") == (0, 0)
        assert found("SYN-0002", "haemoglobin") == (0, 0)
    finally:
        database.close()


def test_an_old_parse_can_be_chunked_and_searched_after_the_upgrade(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m10"))
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        old = _write_old_data(conn)
    migrations.apply_pending(empty_database_url)

    database = Database(empty_database_url)
    database.open()
    try:
        started = chunk_service.start_chunk(
            database, old["condition"].document, old["condition"].version
        )
        assert started.run.status == "queued"
        assert worker_service.run_next(database, {"chunk": chunk_service.stage_handler()})
        results = search_service.search_subject(
            database, old["condition"].subject, "diabetes", filters=SearchFilters(), limit=20
        )
        assert results.passages.total == 1
        assert results.passages.items[0].text == old["condition"].text
    finally:
        database.close()


def test_the_new_rules_hold_beside_the_old_rows(empty_database_url: str, tmp_path: Path) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m10"))
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        old = _write_old_data(conn)
    migrations.apply_pending(empty_database_url)

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        scene = old["condition"]
        run = new_chunk_run(conn, scene.version, scene.parse_run, status="succeeded")
        chunk = new_chunk(conn, run, scene.version, scene.parse_run, scene.segment, text=scene.text)
        assert chunk

        # a chunk names the parse its run read, and a segment of it
        other = make_scene(conn, text=TEXT, label="SYN-0009")
        with pytest.raises(errors.ForeignKeyViolation):
            new_chunk(conn, run, scene.version, scene.parse_run, other.segment, text=other.text)
        # a chunk is never changed
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute("UPDATE text_chunk SET text = 'changed'")
        # a chunk run needs a parent, and a parse still has none
        with pytest.raises(errors.CheckViolation):
            conn.execute(
                "INSERT INTO processing_run (stage, document_version_id, status, attempt, "
                "component_name, component_version, queued_at) "
                "VALUES ('chunk', %s, 'queued', 1, 'chunk_text', '2', now())",
                (scene.version,),
            )


def test_the_upgrade_applies_cleanly_a_second_time_as_a_no_op(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m10"))
    migrations.apply_pending(empty_database_url)
    assert migrations.apply_pending(empty_database_url) == []
