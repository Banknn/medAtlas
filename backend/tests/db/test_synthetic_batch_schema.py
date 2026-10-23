"""The database refuses a synthetic batch or a subject that breaks the rules of migration 0018.

Each test inserts valid rows and then breaks exactly one rule (ADR-0023).
"""

from typing import Any
from uuid import UUID

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.helpers import new_subject

HASH = "a" * 64


def new_generated_batch(conn: Connection, label: str = "gen-1", **columns: Any) -> UUID:
    values: dict[str, Any] = {
        "label": label,
        "source": "generated",
        "purpose": "evaluation",
        "generator": "template",
        "generator_version": 1,
        "seed": 42,
        "subject_count": 3,
        "documents_per_subject": 4,
        "noise_level": 2,
        "dataset_hash": HASH,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO synthetic_batch ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    batch_id: UUID = row["id"]
    return batch_id


def test_a_generated_batch_records_what_made_it(conn: Connection) -> None:
    batch_id = new_generated_batch(conn)
    row = conn.execute("SELECT * FROM synthetic_batch WHERE id = %s", (batch_id,)).fetchone()
    assert row is not None
    assert (row["generator"], row["generator_version"], row["seed"]) == ("template", 1, 42)
    assert (row["subject_count"], row["documents_per_subject"], row["noise_level"]) == (3, 4, 2)
    assert row["dataset_hash"] == HASH


def test_a_hand_authored_batch_is_for_research_and_has_none_of_the_generators_columns(
    conn: Connection,
) -> None:
    conn.execute("INSERT INTO synthetic_batch (label, source) VALUES ('fixtures', 'hand_authored')")
    row = conn.execute("SELECT * FROM synthetic_batch").fetchone()
    assert row is not None
    assert row["purpose"] == "research"
    assert row["generator"] is None
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "INSERT INTO synthetic_batch (label, source, purpose) "
            "VALUES ('x', 'hand_authored', 'evaluation')"
        )
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "INSERT INTO synthetic_batch (label, source, seed) VALUES ('y', 'hand_authored', 1)"
        )


@pytest.mark.parametrize(
    "missing",
    [
        "generator",
        "generator_version",
        "seed",
        "subject_count",
        "documents_per_subject",
        "noise_level",
        "dataset_hash",
    ],
)
def test_a_generated_batch_needs_every_one_of_them(conn: Connection, missing: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_generated_batch(conn, "gen-1", **{missing: None})


@pytest.mark.parametrize(
    "bad",
    [
        {"seed": -1},
        {"generator_version": 0},
        {"subject_count": 0},
        {"subject_count": 10001},
        {"documents_per_subject": 0},
        {"documents_per_subject": 51},
        {"noise_level": 4},
        {"noise_level": -1},
        {"dataset_hash": "abc"},
        {"dataset_hash": "A" * 64},
        {"generator": "Template"},
        {"purpose": "production"},
    ],
)
def test_a_generated_batch_outside_the_allowed_ranges_is_refused(
    conn: Connection, bad: dict[str, Any]
) -> None:
    with pytest.raises(errors.CheckViolation):
        new_generated_batch(conn, **bad)


def test_the_same_generator_version_seed_and_parameters_never_make_two_batches(
    conn: Connection,
) -> None:
    new_generated_batch(conn, "gen-1")
    with pytest.raises(errors.UniqueViolation):
        new_generated_batch(conn, "gen-2")
    assert new_generated_batch(
        conn, "gen-3", purpose="research"
    )  # another purpose is another batch
    assert new_generated_batch(conn, "gen-4", seed=43)


def test_a_batch_is_never_updated_or_deleted(conn: Connection) -> None:
    batch_id = new_generated_batch(conn)
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(
            "UPDATE synthetic_batch SET dataset_hash = %s WHERE id = %s", ("b" * 64, batch_id)
        )
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM synthetic_batch WHERE id = %s", (batch_id,))


# --- subject ------------------------------------------------------------------------------------


def test_an_evaluation_subject_belongs_to_an_evaluation_batch(conn: Connection) -> None:
    batch_id = new_generated_batch(conn, purpose="evaluation")
    assert new_subject(conn, "GEN-1", purpose="evaluation", synthetic_batch_id=batch_id)


def test_a_subject_has_its_batchs_purpose(conn: Connection) -> None:
    evaluation = new_generated_batch(conn, "gen-eval", purpose="evaluation")
    research = new_generated_batch(conn, "gen-res", purpose="research", seed=43)
    with pytest.raises(errors.ForeignKeyViolation):
        new_subject(conn, "GEN-1", purpose="research", synthetic_batch_id=evaluation)
    with pytest.raises(errors.ForeignKeyViolation):
        new_subject(conn, "GEN-2", purpose="evaluation", synthetic_batch_id=research)
    assert new_subject(conn, "GEN-3", purpose="research", synthetic_batch_id=research)


def test_an_evaluation_subject_with_no_batch_is_refused(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, "GEN-1", purpose="evaluation")


def test_a_research_subject_needs_no_batch(conn: Connection) -> None:
    assert new_subject(conn, "SYN-1")


def test_a_subjects_purpose_cannot_be_changed_under_its_batch(conn: Connection) -> None:
    batch_id = new_generated_batch(conn, purpose="evaluation")
    subject_id = new_subject(conn, "GEN-1", purpose="evaluation", synthetic_batch_id=batch_id)
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute("UPDATE subject SET purpose = 'research' WHERE id = %s", (subject_id,))
