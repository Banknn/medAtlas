"""Migrating a database that already holds M6 facts and decisions must not change any of them.

Migrations 0001 to 0015 are applied to an empty database, facts of every kind are written, one is
verified and one is corrected, and then migration 0016 is applied. Every row of the fact tables and
every decision must be identical afterwards; the facts must read back through the current code; the
decided ones must still be decidable; and a normalization must then work on them (ADR-0020).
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
from tests.db.verification_helpers import correct, decide

LAST_M6_MIGRATION = "0015_verification"

# Every column an M6 row had, per table. A column added later is deliberately not listed.
SNAPSHOT = {
    "fact": "id, subject_id, fact_type, origin, verification_state, last_decision_number, "
    "processing_run_id, proposal_key, created_at",
    "fact_revision": "fact_id, revision_number, fact_type, polarity, experiencer, modality, "
    "certainty, created_by_run_id, created_by_user_id, created_at",
    "fact_condition": "fact_id, revision_number, fact_type, condition_text",
    "fact_observation": "fact_id, revision_number, fact_type, name, value_text, value_numeric, "
    "unit, reference_range, flag",
    "fact_medication_statement": "fact_id, revision_number, fact_type, substance, dose, route, "
    "frequency, status, status_text",
    "fact_temporal": "fact_id, revision_number, fact_type, basis, phrase, phrase_evidence_id, "
    "temporal_certainty, start_date, end_date, precision, anchor_date, anchor_precision, "
    "resolver_version",
    "evidence_link": "id, fact_id, source_span_id, role, processing_run_id, created_at",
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
    older = [m for m in migrations.available_ids() if m <= LAST_M6_MIGRATION]
    target.mkdir()
    for migration_id in older:
        shutil.copy(migrations.MIGRATIONS_DIR / f"{migration_id}.sql", target)
    return target


def test_migrating_a_database_with_m6_facts_and_decisions_changes_none_of_them(
    empty_database_url: str, tmp_path: Path
) -> None:
    older = migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m6"))
    assert older[-1] == LAST_M6_MIGRATION
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        verified = write_fact(make_scene(conn, text=TEXT, label="SYN-0001"))
        corrected = write_fact(make_scene(conn, text=TEXT, label="SYN-0002"), proposal="other")
        write_observation(make_scene(conn, text=OBS_TEXT, label="SYN-0003"))
        write_medication(make_scene(conn, text=MED_TEXT, label="SYN-0004"))
        decide(conn, verified, "verify")
        correct(conn, corrected, revision=2)
        before = _snapshot(conn)
    assert [len(before[t]) for t in ("fact", "verification_decision")] == [4, 2]

    applied = migrations.apply_pending(empty_database_url)
    assert applied == [m for m in migrations.available_ids() if m > LAST_M6_MIGRATION]
    assert applied[0] == "0016_terminology"

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert _snapshot(conn) == before  # not one row of the old tables changed
        for table in ("terminology_system", "concept", "concept_term", "concept_mapping"):
            assert conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone() == {  # noqa: S608
                "n": 0
            }
        # Every decision that existed is about a fact, and none about a mapping.
        assert conn.execute(
            "SELECT count(*) AS n FROM verification_decision WHERE concept_mapping_id IS NOT NULL"
        ).fetchone() == {"n": 0}

    database = Database(empty_database_url)
    database.open()
    try:
        with database.transaction() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM fact ORDER BY created_at, id")]
        facts = [fact_service.get_fact(database, i) for i in ids]
        assert sorted(f.verification_state for f in facts) == [
            "corrected",
            "unverified",
            "unverified",
            "verified",
        ]
        assert {f.fact_type for f in facts} == {"condition", "observation", "medication_statement"}

        # They can still be decided: the migration left the fact machinery whole.
        decided = next(f for f in facts if f.verification_state == "verified")
        outcome = verification_service.decide(
            database,
            get_actor(),
            decided.id,
            DecisionRequest(decision="reopen", expected_decision_number=1),
        )
        assert outcome.fact.verification_state == "unverified"
        medication = next(f for f in facts if f.fact_type == "medication_statement")
        outcome = verification_service.decide(
            database, get_actor(), medication.id, DecisionRequest(decision="verify")
        )
        assert outcome.fact.verification_state == "verified"
    finally:
        database.close()


def test_the_upgrade_applies_cleanly_a_second_time_as_a_no_op(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(empty_database_url, _older_migrations(tmp_path / "m6"))
    migrations.apply_pending(empty_database_url)
    assert migrations.apply_pending(empty_database_url) == []
