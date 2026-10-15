"""Migrating a database that already holds M5a facts must not change or lose any of them (ADR-0017).

The older migrations (0001 to 0012) are applied to an empty database, M5a-shaped condition facts are
written, and then the rest are applied. Every row an M5a fact was made of must be identical
afterwards, and the facts must read back through the current code with their keys intact.
"""

import shutil
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import ConditionContent
from medatlas.platform import migrations
from medatlas.platform.db import Database
from tests.db.fact_helpers import Scene, condition_text, make_scene, span_of, write_fact

LAST_M5A_MIGRATION = "0012_fact"

# Every column an M5a row had, per table. A column added later is deliberately not listed.
SNAPSHOT = {
    "fact": "id, subject_id, fact_type, origin, verification_state, processing_run_id, "
    "proposal_key, created_at",
    "fact_revision": "fact_id, revision_number, fact_type, polarity, experiencer, modality, "
    "certainty, created_by_run_id, created_at",
    "fact_condition": "fact_id, revision_number, fact_type, condition_text",
    "source_span": "id, segment_id, start_offset, end_offset, quote",
    "evidence_link": "id, fact_id, source_span_id, role, processing_run_id, created_at",
    "document_version": "id, document_id, version_number, content_hash, storage_ref, media_type, "
    "size_bytes, original_filename, ingested_at, ingested_by",
}


def _snapshot(conn: psycopg.Connection[Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        table: conn.execute(
            f"SELECT {columns} FROM {table} ORDER BY 1, 2"  # noqa: S608  (constant names)
        ).fetchall()
        for table, columns in SNAPSHOT.items()
    }


def _older_migrations(target: Path) -> Path:
    older = [m for m in migrations.available_ids() if m <= LAST_M5A_MIGRATION]
    target.mkdir()
    for migration_id in older:
        shutil.copy(migrations.MIGRATIONS_DIR / f"{migration_id}.sql", target)
    return target


def test_migrating_a_database_with_m5a_facts_changes_none_of_them(
    empty_database_url: str, tmp_path: Path
) -> None:
    assert migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m5a")) == [
        m for m in migrations.available_ids() if m <= LAST_M5A_MIGRATION
    ]
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        scene: Scene = make_scene(conn)
        first = write_fact(scene, proposal="diabetes")
        second = write_fact(
            scene,
            proposal="chest pain",
            condition={"condition_text": "chest pain"},
            span=span_of(scene, "no chest pain"),
            revision={"polarity": "negated", "certainty": "stated"},
        )
        before = _snapshot(conn)
    assert len(before["fact"]) == 2

    applied = migrations.apply_pending(empty_database_url)
    assert applied == [m for m in migrations.available_ids() if m > LAST_M5A_MIGRATION]
    assert "0013_document_date" in applied
    assert any(m.startswith("0014_") for m in applied)

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert _snapshot(conn) == before
        # No existing fact gained a time, and no version gained a document date.
        assert conn.execute("SELECT count(*) AS n FROM fact_temporal").fetchone() == {"n": 0}
        assert conn.execute(
            "SELECT count(*) AS n FROM document_version WHERE document_date IS NOT NULL"
        ).fetchone() == {"n": 0}

    database = Database(empty_database_url)
    database.open()
    try:
        page = fact_service.list_facts_for_version(
            database, scene.document, scene.version, limit=10, cursor=None
        )
        assert {f.id for f in page.items} == {first, second}
        assert all(f.fact_type == "condition" and f.temporal is None for f in page.items)
        assert all(isinstance(f.content, ConditionContent) for f in page.items)
        assert sorted(condition_text(f) for f in page.items) == [
            "chest pain",
            "type 2 diabetes mellitus",
        ]
    finally:
        database.close()


def test_the_upgrade_applies_cleanly_a_second_time_as_a_no_op(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m5a"))
    migrations.apply_pending(empty_database_url)
    assert migrations.apply_pending(empty_database_url) == []
