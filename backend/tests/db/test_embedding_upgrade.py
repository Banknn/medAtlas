"""Migrating a database that holds M11's runs, chunks, and facts must not change any (0020).

Migrations 0001 to 0019 are applied to an empty database; documents with their parses, a chunk
run with a chunk, extract runs in several states, and a fact are written; then 0020 is applied.
Every row of the runs, the segments, the chunks, and the facts must be identical afterwards, in
every column, `parent_stage` and `heartbeat_at` among them (the migration drops and re-creates the
first). The catalog must differ in exactly the objects the migration names, and the new rules must
hold beside the old rows (ADR-0025 D3). A migration that fails half way must leave the database at
0019, because it runs as one transaction.
"""

import shutil
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.rows import dict_row

from medatlas.platform import migrations
from tests.db.fact_helpers import make_scene, write_fact
from tests.db.helpers import new_chunk, new_chunk_run, new_embed_run, new_embedding, new_run

LAST_M11_MIGRATION = "0019_text_chunk"
THIS_MIGRATION = "0020_embedding"

# Every column these tables had before 0020, in the order of the table as it was.
SNAPSHOT = {
    "processing_run": "id, stage, document_version_id, status, attempt, retry_of_run_id, "
    "component_name, component_version, queued_at, started_at, finished_at, error_code, "
    "parent_run_id, parent_stage, prompt_version_id, provider, model, heartbeat_at, "
    "proposals_accepted, proposals_corroborated, proposals_rejected",
    "segment": "id, document_version_id, parse_run_id, kind, ordinal, path, parent_id, text",
    "text_chunk": "id, processing_run_id, run_stage, document_version_id, parse_run_id, "
    "segment_id, start_offset, end_offset, text, tsv::text AS tsv, created_at",
    "fact": "id, subject_id, fact_type, origin, verification_state, last_decision_number, "
    "processing_run_id, proposal_key, created_at",
    "fact_revision": "fact_id, revision_number, fact_type, polarity, experiencer, modality, "
    "certainty, created_by_run_id, created_by_user_id, created_at",
    "fact_condition": "fact_id, revision_number, fact_type, condition_text",
}
CATALOG_TABLES = ("processing_run", "text_chunk")


def _migrations_up_to(target: Path, last: str) -> Path:
    """A directory holding the migration files up to and including `last`."""
    target.mkdir()
    for migration_id in [m for m in migrations.available_ids() if m <= last]:
        shutil.copy(migrations.MIGRATIONS_DIR / f"{migration_id}.sql", target)
    return target


def _snapshot(conn: psycopg.Connection[Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        table: conn.execute(
            f"SELECT {columns} FROM {table} ORDER BY 1, 2"  # noqa: S608  (constant names)
        ).fetchall()
        for table, columns in SNAPSHOT.items()
    }


def _columns(conn: psycopg.Connection[Any], table: str) -> set[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = %s",
        (table,),
    ).fetchall()
    return {row["column_name"] for row in rows}


def _constraints(conn: psycopg.Connection[Any]) -> dict[str, str]:
    """The definition of every constraint of the tables that 0020 changes, by name."""
    rows = conn.execute(
        "SELECT conrelid::regclass::text || '.' || conname AS name,"
        " pg_get_constraintdef(oid) AS definition FROM pg_constraint"
        " WHERE conrelid::regclass::text = ANY (%s)",
        (list(CATALOG_TABLES),),
    ).fetchall()
    return {row["name"]: row["definition"] for row in rows}


def _write_old_data(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Three documents with parses. The first has a chunk run with a chunk, and an extract run that
    succeeded with a validation summary; the second has an extract run that is running and has
    sent a heartbeat; the third has a fact. A parse of the second document failed once."""
    chunked = make_scene(conn, label="SYN-0001")
    chunk_run = new_chunk_run(conn, chunked.version, chunked.parse_run, status="succeeded")
    chunk = new_chunk(
        conn, chunk_run, chunked.version, chunked.parse_run, chunked.segment, text=chunked.text
    )
    conn.execute(
        "UPDATE processing_run SET status = 'succeeded',"
        " finished_at = started_at + interval '1 minute', proposals_accepted = 2,"
        " proposals_corroborated = 1, proposals_rejected = 1 WHERE id = %s",
        (chunked.run,),
    )
    beating = make_scene(conn, label="SYN-0002")
    conn.execute(
        "UPDATE processing_run SET heartbeat_at = started_at + interval '30 seconds' WHERE id = %s",
        (beating.run,),
    )
    new_run(conn, beating.version, status="failed", component_version="2")
    with_fact = make_scene(conn, label="SYN-0003")
    write_fact(with_fact)
    return {"chunked": chunked, "chunk_run": chunk_run, "chunk": chunk}


def _old_database(
    url: str, tmp_path: Path
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    older = migrations.apply_pending(url, _migrations_up_to(tmp_path / "m11", LAST_M11_MIGRATION))
    assert older[-1] == LAST_M11_MIGRATION
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        old = _write_old_data(conn)
        # the snapshot lists every column of the table 0020 rebuilds, so none can change unseen
        assert _columns(conn, "processing_run") == set(SNAPSHOT["processing_run"].split(", "))
        return old, _snapshot(conn)


def test_migrating_a_database_with_runs_chunks_and_facts_changes_none_of_them(
    empty_database_url: str, tmp_path: Path
) -> None:
    _, before = _old_database(empty_database_url, tmp_path)
    assert len(before["processing_run"]) == 8  # 3 parses, 3 extracts, 1 chunk run, 1 failed parse
    assert len(before["text_chunk"]) == 1
    assert len(before["fact"]) == 1
    assert [r["parent_stage"] for r in before["processing_run"] if r["stage"] != "parse"] == [
        "parse"
    ] * 4

    applied = migrations.apply_pending(
        empty_database_url, _migrations_up_to(tmp_path / "m12", THIS_MIGRATION)
    )
    assert applied == [THIS_MIGRATION]

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert _snapshot(conn) == before  # not one row of the old tables changed, in any column
        assert _columns(conn, "processing_run") == set(SNAPSHOT["processing_run"].split(", "))
        assert conn.execute("SELECT count(*) AS n FROM embedding").fetchone() == {"n": 0}


def test_the_catalog_differs_in_exactly_the_objects_the_migration_names(
    empty_database_url: str, tmp_path: Path
) -> None:
    _old_database(empty_database_url, tmp_path)
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        before = _constraints(conn)
    migrations.apply_pending(
        empty_database_url, _migrations_up_to(tmp_path / "m12", THIS_MIGRATION)
    )
    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        after = _constraints(conn)

    assert set(before) - set(after) == {"processing_run.processing_run_parent_is_a_parse_fk"}
    assert set(after) - set(before) == {
        "processing_run.processing_run_parent_stage_fk",
        "processing_run.processing_run_id_model_unique",
        "text_chunk.text_chunk_id_run_unique",
    }
    assert {name for name in set(before) & set(after) if before[name] != after[name]} == {
        "processing_run.processing_run_stage_check",
        "processing_run.processing_run_parent_matches_stage",
        "processing_run.processing_run_model_identity_matches_stage",
    }
    assert "'embed'" in after["processing_run.processing_run_stage_check"]


def test_an_old_chunk_run_can_be_embedded_and_the_new_rules_hold_beside_the_old_rows(
    empty_database_url: str, tmp_path: Path
) -> None:
    old, _ = _old_database(empty_database_url, tmp_path)
    migrations.apply_pending(
        empty_database_url, _migrations_up_to(tmp_path / "m12", THIS_MIGRATION)
    )

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        scene = old["chunked"]
        run = new_embed_run(conn, scene.version, old["chunk_run"], status="succeeded")
        embedding = new_embedding(conn, run, old["chunk"], old["chunk_run"])
        assert embedding
        stage = conn.execute("SELECT parent_stage FROM processing_run WHERE id = %s", (run,))
        assert stage.fetchone() == {"parent_stage": "chunk"}

        # the old chunk is still never changed, and an embedding names the run it was made by
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute("UPDATE text_chunk SET text = 'changed'")
        with pytest.raises(errors.ForeignKeyViolation):
            new_embedding(conn, old["chunk_run"], old["chunk"], old["chunk_run"], model="m-2")
        # a parse still has no parent, and an embed run still needs one
        with pytest.raises(errors.CheckViolation):
            new_embed_run(conn, scene.version, None, component_version="2")  # type: ignore[arg-type]


def test_a_migration_that_fails_half_way_leaves_the_database_at_0019(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(
        empty_database_url, _migrations_up_to(tmp_path / "m11", LAST_M11_MIGRATION)
    )
    broken = _migrations_up_to(tmp_path / "broken", THIS_MIGRATION)
    with (broken / f"{THIS_MIGRATION}.sql").open("a", encoding="utf-8") as file:
        file.write("\nSELECT 1 / 0;\n")  # fails after every change above it has been made

    with pytest.raises(psycopg.Error):
        migrations.apply_pending(empty_database_url, broken)

    with psycopg.connect(empty_database_url, autocommit=True, row_factory=dict_row) as conn:
        assert conn.execute("SELECT to_regclass('embedding') AS t").fetchone() == {"t": None}
        names = set(_constraints(conn))
        assert "processing_run.processing_run_parent_is_a_parse_fk" in names
        assert "processing_run.processing_run_parent_stage_fk" not in names
        assert "'embed'" not in _constraints(conn)["processing_run.processing_run_stage_check"]
        history = conn.execute("SELECT migration_id FROM _yoyo_migration ORDER BY 1").fetchall()
        assert history[-1] == {"migration_id": LAST_M11_MIGRATION}

    # and the real migration then applies
    assert migrations.apply_pending(empty_database_url) == [
        m for m in migrations.available_ids() if m >= THIS_MIGRATION
    ]


def test_the_upgrade_applies_cleanly_a_second_time_as_a_no_op(
    empty_database_url: str, tmp_path: Path
) -> None:
    migrations.apply_pending(
        empty_database_url, _migrations_up_to(tmp_path / "m11", LAST_M11_MIGRATION)
    )
    migrations.apply_pending(empty_database_url)
    assert migrations.apply_pending(empty_database_url) == []
