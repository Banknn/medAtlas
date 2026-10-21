"""Migrating a database that already holds M5b facts must not change or lose any of them (ADR-0018).

Migrations 0001 to 0014 are applied to an empty database, one fact of each kind is written with its
time and its evidence, and then migration 0015 is applied. Every row a fact was made of must be
identical afterwards, the facts must read back through the current code as unverified with no
decision, and a person must then be able to decide them.
"""

import shutil
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from medatlas.fact.service import fact_service
from medatlas.platform import migrations
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests.db.fact_helpers import (
    MED_TEXT,
    OBS_TEXT,
    TEXT,
    make_scene,
    write_fact,
    write_medication,
    write_observation,
)

LAST_M5B_MIGRATION = "0014_fact_observation_medication_temporal"

# Every column an M5b row had, per table. A column added later is deliberately not listed.
SNAPSHOT = {
    "fact": "id, subject_id, fact_type, origin, verification_state, processing_run_id, "
    "proposal_key, created_at",
    "fact_revision": "fact_id, revision_number, fact_type, polarity, experiencer, modality, "
    "certainty, created_by_run_id, created_at",
    "fact_condition": "fact_id, revision_number, fact_type, condition_text",
    "fact_observation": "fact_id, revision_number, fact_type, name, value_text, value_numeric, "
    "unit, reference_range, flag",
    "fact_medication_statement": "fact_id, revision_number, fact_type, substance, dose, route, "
    "frequency, status, status_text",
    "fact_temporal": "fact_id, revision_number, fact_type, basis, phrase, phrase_evidence_id, "
    "temporal_certainty, start_date, end_date, precision, anchor_date, anchor_precision, "
    "resolver_version",
    "source_span": "id, segment_id, start_offset, end_offset, quote",
    "evidence_link": "id, fact_id, source_span_id, role, processing_run_id, created_at",
}


def _snapshot(conn: psycopg.Connection[Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        table: conn.execute(
            f"SELECT {columns} FROM {table} ORDER BY 1, 2"  # noqa: S608  (constant names)
        ).fetchall()
        for table, columns in SNAPSHOT.items()
    }


def _older_migrations(target: Path) -> Path:
    older = [m for m in migrations.available_ids() if m <= LAST_M5B_MIGRATION]
    target.mkdir()
    for migration_id in older:
        shutil.copy(migrations.MIGRATIONS_DIR / f"{migration_id}.sql", target)
    return target


def test_migrating_a_database_with_m5b_facts_changes_none_of_them(
    empty_database_url: str, tmp_path: Path
) -> None:
    older = migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m5b"))
    assert older[-1] == LAST_M5B_MIGRATION
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        write_fact(make_scene(conn, text=TEXT, label="SYN-0001"))
        write_observation(make_scene(conn, text=OBS_TEXT, label="SYN-0002"))
        write_medication(make_scene(conn, text=MED_TEXT, label="SYN-0003"))
        before = _snapshot(conn)
    assert [len(before[t]) for t in ("fact", "fact_temporal")] == [3, 2]

    applied = migrations.apply_pending(empty_database_url)
    assert applied == [m for m in migrations.available_ids() if m > LAST_M5B_MIGRATION]
    assert applied[0] == "0015_verification"

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert _snapshot(conn) == before  # not one row of the old tables changed
        assert conn.execute("SELECT count(*) AS n FROM verification_decision").fetchone() == {
            "n": 0
        }
        assert conn.execute(
            "SELECT count(*) AS n FROM fact WHERE last_decision_number IS NOT NULL"
        ).fetchone() == {"n": 0}

    database = Database(empty_database_url)
    database.open()
    try:
        with database.transaction() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM fact ORDER BY fact_type")]
        facts = [fact_service.get_fact(database, fact_id) for fact_id in ids]
        assert sorted(f.fact_type for f in facts) == [
            "condition",
            "medication_statement",
            "observation",
        ]
        assert {(f.verification_state, f.decision_number, f.revision_number) for f in facts} == {
            ("unverified", None, 1)
        }
        assert all(f.temporal is not None for f in facts if f.fact_type != "condition")

        # And they can be decided: the migration left them whole.
        for fact in facts:
            outcome = verification_service.decide(
                database, get_actor(), fact.id, DecisionRequest(decision="verify")
            )
            assert outcome.fact.verification_state == "verified"
            assert outcome.fact.content == fact.content
            assert outcome.fact.temporal == fact.temporal
    finally:
        database.close()


def test_the_upgrade_applies_cleanly_a_second_time_as_a_no_op(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m5b"))
    migrations.apply_pending(empty_database_url)
    assert migrations.apply_pending(empty_database_url) == []
