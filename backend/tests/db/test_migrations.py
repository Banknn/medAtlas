import re
from pathlib import Path

import psycopg

from medatlas.platform import migrations


def test_migrations_apply_from_an_empty_database(empty_database_url: str) -> None:
    applied = migrations.apply_pending(empty_database_url)
    assert applied == migrations.available_ids()
    assert applied[0] == "0001_baseline"


def test_running_migrations_again_applies_nothing(empty_database_url: str) -> None:
    migrations.apply_pending(empty_database_url)
    assert migrations.apply_pending(empty_database_url) == []


def test_applied_migrations_are_recorded(empty_database_url: str) -> None:
    migrations.apply_pending(empty_database_url)
    with psycopg.connect(empty_database_url) as conn:
        rows = conn.execute("SELECT migration_id FROM _yoyo_migration ORDER BY 1").fetchall()
    assert [row[0] for row in rows] == migrations.available_ids()


def test_migrations_create_only_the_tables_the_milestones_so_far_need(
    migrated_database_url: str,
) -> None:
    """A scope guard: a table that belongs to a later milestone must not appear early."""
    with psycopg.connect(migrated_database_url) as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    tables = {row[0] for row in rows}
    ledger = {name for name in tables if name.startswith(("_yoyo", "yoyo"))}
    assert tables - ledger == {
        "app_user",  # M2
        "synthetic_batch",  # M2
        "subject",  # M2
        "document",  # M2
        "document_version",  # M2
        "document_subject_assignment",  # M2
        "processing_run",  # M3
        "segment",  # M3
        "prompt_version",  # M4
        "ai_invocation",  # M4
        "ai_invocation_payload",  # M4
        "eval_dataset",  # M4
        "eval_case",  # M4
        "eval_run",  # M4
        "eval_result",  # M4
        "ai_invocation_rejection",  # M5a
        "fact",  # M5a
        "fact_revision",  # M5a
        "fact_condition",  # M5a
        "source_span",  # M5a
        "evidence_link",  # M5a
        "fact_observation",  # M5b
        "fact_medication_statement",  # M5b
        "fact_temporal",  # M5b
        "verification_decision",  # M6
        "terminology_system",  # M7
        "concept",  # M7
        "concept_term",  # M7
        "concept_mapping",  # M7
        "fact_procedure",  # M8
        "fact_event",  # M8
        "text_chunk",  # M11
        "embedding",  # M12
    }
    assert ledger == {"_yoyo_migration", "_yoyo_log", "_yoyo_version", "yoyo_lock"}


def test_migration_files_follow_the_naming_and_forward_only_conventions() -> None:
    files = sorted(Path(migrations.MIGRATIONS_DIR).iterdir())
    names = [f.name for f in files]
    assert names, "expected at least the baseline migration"
    assert all(re.fullmatch(r"\d{4}_[a-z0-9_]+\.sql", name) for name in names), names
    numbers = [int(name[:4]) for name in names]
    assert numbers == list(range(1, len(numbers) + 1)), "numbers must be contiguous from 0001"
    assert not [n for n in names if "rollback" in n], "migrations are forward-only"
