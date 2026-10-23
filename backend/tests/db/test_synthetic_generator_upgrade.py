"""Migrating a database that holds M9's batches, subjects, and documents must not change any (0018).

Migrations 0001 to 0017 are applied to an empty database; a hand-authored batch, a research subject
that belongs to it, a research subject with no batch, and a document of the batch are written; then
migration 0018 is applied. Every row must be identical afterwards, the batch and the subjects must
be for research, and the new rules must then hold beside them (ADR-0023).
"""

import shutil
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.rows import dict_row

from medatlas.platform import migrations
from tests.db.helpers import new_document, new_subject

LAST_M9_MIGRATION = "0017_procedure_event"

SNAPSHOT = {
    "synthetic_batch": "id, label, source, created_at",
    "subject": "id, display_label, is_synthetic, purpose, recorded_sex, birth_date, "
    "birth_date_precision, synthetic_batch_id, created_at",
    "document": "id, subject_id, subject_state, document_type, source_description, is_synthetic, "
    "synthetic_batch_id, created_at",
}


def _snapshot(conn: psycopg.Connection[Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        table: conn.execute(
            f"SELECT {columns} FROM {table} ORDER BY 1"  # noqa: S608  (constant names)
        ).fetchall()
        for table, columns in SNAPSHOT.items()
    }


def _older_migrations(target: Path) -> Path:
    older = [m for m in migrations.available_ids() if m <= LAST_M9_MIGRATION]
    target.mkdir()
    for migration_id in older:
        shutil.copy(migrations.MIGRATIONS_DIR / f"{migration_id}.sql", target)
    return target


def test_migrating_a_database_with_batches_subjects_and_documents_changes_none_of_them(
    empty_database_url: str, tmp_path: Path
) -> None:
    older = migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m9"))
    assert older[-1] == LAST_M9_MIGRATION
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        batch = conn.execute(
            "INSERT INTO synthetic_batch (label, source) VALUES ('fixtures', 'hand_authored') "
            "RETURNING id"
        ).fetchone()
        assert batch is not None
        in_batch = new_subject(conn, "SYN-0001", synthetic_batch_id=batch["id"])
        loose = new_subject(conn, "SYN-0002")
        new_document(conn, in_batch, synthetic_batch_id=batch["id"])
        new_document(conn, loose)
        new_document(conn)
        before = _snapshot(conn)
    assert [len(before[t]) for t in ("synthetic_batch", "subject", "document")] == [1, 2, 3]

    applied = migrations.apply_pending(empty_database_url)
    assert applied == [m for m in migrations.available_ids() if m > LAST_M9_MIGRATION]
    assert applied[0] == "0018_synthetic_generator"

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert _snapshot(conn) == before  # not one row of the old columns changed
        row = conn.execute("SELECT * FROM synthetic_batch").fetchone()
        assert row is not None
        assert row["purpose"] == "research"
        assert row["generator"] is None
        assert {r["purpose"] for r in conn.execute("SELECT purpose FROM subject")} == {"research"}

        # the new rules hold beside the old rows
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute("UPDATE synthetic_batch SET label = 'renamed'")
        with pytest.raises(errors.CheckViolation):
            new_subject(conn, "GEN-1", purpose="evaluation")
        with pytest.raises(errors.ForeignKeyViolation):
            new_subject(conn, "GEN-2", purpose="evaluation", synthetic_batch_id=batch["id"])
        generated = conn.execute(
            """
            INSERT INTO synthetic_batch
                (label, source, purpose, generator, generator_version, seed, subject_count,
                 documents_per_subject, noise_level, dataset_hash)
            VALUES ('gen', 'generated', 'evaluation', 'template', 1, 1, 1, 1, 0, %s)
            RETURNING id
            """,
            ("a" * 64,),
        ).fetchone()
        assert generated is not None
        assert new_subject(conn, "GEN-3", purpose="evaluation", synthetic_batch_id=generated["id"])
