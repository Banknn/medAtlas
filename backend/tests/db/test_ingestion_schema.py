"""The database itself must refuse data that breaks the ingestion rules (ADR-0005, DATA-MODEL).

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.db import Connection
from tests.db.helpers import new_assignment, new_document, new_subject, new_version


def test_the_seeded_local_user_matches_the_id_the_code_uses(conn: Connection) -> None:
    rows = conn.execute("SELECT id, display_name FROM app_user").fetchall()
    assert [(row["id"], row["display_name"]) for row in rows] == [(LOCAL_USER_ID, "Local user")]


# --- subject ------------------------------------------------------------------------------------


def test_a_subject_that_is_not_synthetic_is_refused(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, is_synthetic=False)


@pytest.mark.parametrize("label", ["", "   ", "x" * 121])
def test_a_subject_needs_a_label_of_reasonable_length(conn: Connection, label: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, label)


def test_a_subject_has_a_known_purpose(conn: Connection) -> None:
    """`evaluation` arrived with M10 (migration 0018); its rules: test_synthetic_batch_schema."""
    assert new_subject(conn, purpose="research")
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, purpose="production")
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, purpose="evaluation")  # an evaluation subject belongs to a batch


def test_recorded_sex_is_limited_to_the_known_values(conn: Connection) -> None:
    for sex in ("female", "male", "other", "unknown"):
        new_subject(conn, recorded_sex=sex)
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, recorded_sex="invented")


def test_a_birth_date_and_its_precision_come_together(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, birth_date="1984-03-15")
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, birth_date_precision="year")


@pytest.mark.parametrize(
    ("birth_date", "precision"),
    [("1984-01-01", "year"), ("1984-03-01", "month"), ("1984-03-15", "day"), ("1984-01-01", "day")],
)
def test_a_birth_date_is_the_start_of_the_period_its_precision_names(
    conn: Connection, birth_date: str, precision: str
) -> None:
    assert new_subject(conn, birth_date=birth_date, birth_date_precision=precision)


@pytest.mark.parametrize(
    ("birth_date", "precision"),
    [("1984-03-01", "year"), ("1984-01-15", "year"), ("1984-03-15", "month")],
)
def test_a_birth_date_cannot_pretend_to_more_precision_than_it_has(
    conn: Connection, birth_date: str, precision: str
) -> None:
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, birth_date=birth_date, birth_date_precision=precision)


def test_a_birth_date_precision_must_be_a_known_one(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_subject(conn, birth_date="1984-01-01", birth_date_precision="decade")


def test_a_subject_can_only_refer_to_a_batch_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_subject(conn, synthetic_batch_id=uuid4())


# --- synthetic batch ----------------------------------------------------------------------------


def test_a_synthetic_batch_has_a_unique_label_and_a_known_source(conn: Connection) -> None:
    conn.execute("INSERT INTO synthetic_batch (label, source) VALUES ('set-1', 'hand_authored')")
    with pytest.raises(errors.UniqueViolation):
        conn.execute(
            "INSERT INTO synthetic_batch (label, source) VALUES ('set-1', 'hand_authored')"
        )
    with pytest.raises(errors.CheckViolation):
        conn.execute("INSERT INTO synthetic_batch (label, source) VALUES ('set-2', 'imported')")


# --- document -----------------------------------------------------------------------------------


def test_a_document_that_is_not_synthetic_is_refused(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_document(conn, is_synthetic=False)


def test_a_document_is_assigned_exactly_when_it_has_a_subject(conn: Connection) -> None:
    subject_id = new_subject(conn)
    assert new_document(conn)  # unassigned, no subject
    assert new_document(conn, subject_id)  # assigned, with a subject
    with pytest.raises(errors.CheckViolation):  # assigned without a subject
        new_document(conn, subject_state="assigned", subject_id=None)
    with pytest.raises(errors.CheckViolation):  # unassigned but with a subject
        new_document(conn, subject_state="unassigned", subject_id=subject_id)


def test_there_is_no_proposed_state(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_document(conn, subject_state="proposed")


def test_a_document_can_only_belong_to_a_subject_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_document(conn, uuid4())


def test_document_types_are_limited_to_the_known_ones(conn: Connection) -> None:
    for kind in ("discharge_summary", "lab_report", "note", "letter", "other"):
        new_document(conn, document_type=kind)
    with pytest.raises(errors.CheckViolation):
        new_document(conn, document_type="prescription")


@pytest.mark.parametrize("description", ["", "   ", "x" * 501])
def test_a_source_description_is_optional_but_never_blank_or_huge(
    conn: Connection, description: str
) -> None:
    assert new_document(conn, source_description=None)
    with pytest.raises(errors.CheckViolation):
        new_document(conn, source_description=description)


# --- document version ---------------------------------------------------------------------------


def test_the_same_bytes_cannot_be_a_second_version_of_one_document(conn: Connection) -> None:
    document_id = new_document(conn)
    new_version(conn, document_id, number=1, content=b"same bytes")
    with pytest.raises(errors.UniqueViolation):
        new_version(conn, document_id, number=2, content=b"same bytes")


def test_the_same_bytes_may_belong_to_different_documents(conn: Connection) -> None:
    first, second = new_document(conn), new_document(conn)
    new_version(conn, first, content=b"same bytes")
    assert new_version(conn, second, content=b"same bytes")  # re-ingesting is allowed (ADR-0005)


def test_a_version_number_is_unique_within_a_document(conn: Connection) -> None:
    document_id = new_document(conn)
    new_version(conn, document_id, number=1, content=b"one")
    with pytest.raises(errors.UniqueViolation):
        new_version(conn, document_id, number=1, content=b"two")


@pytest.mark.parametrize(
    "column",
    [
        {"version_number": 0},
        {"content_hash": "A" * 64},
        {"content_hash": "a" * 63},
        {"storage_ref": ""},
        {"media_type": "application/pdf"},
        {"size_bytes": 0},
        {"original_filename": ""},
        {"original_filename": "x" * 256},
    ],
)
def test_a_version_must_have_valid_metadata(conn: Connection, column: dict[str, Any]) -> None:
    document_id = new_document(conn)
    with pytest.raises(errors.CheckViolation):
        new_version(conn, document_id, **column)


def test_a_version_must_name_an_ingesting_user_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_version(conn, new_document(conn), ingested_by=uuid4())


def test_a_version_can_never_be_changed_or_deleted(conn: Connection) -> None:
    document_id = new_document(conn)
    version_id = new_version(conn, document_id)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute(
            "UPDATE document_version SET original_filename = 'x' WHERE id = %s", (version_id,)
        )
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute("DELETE FROM document_version WHERE id = %s", (version_id,))
    row = conn.execute("SELECT original_filename FROM document_version").fetchone()
    assert row == {"original_filename": "note.txt"}


def test_a_document_with_versions_cannot_be_deleted(conn: Connection) -> None:
    document_id = new_document(conn)
    new_version(conn, document_id)
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute("DELETE FROM document WHERE id = %s", (document_id,))


# --- subject assignment history -----------------------------------------------------------------


def _two_subjects_and_a_document(conn: Connection) -> tuple[Any, Any, Any]:
    first, second = new_subject(conn, "SYN-A"), new_subject(conn, "SYN-B")
    return first, second, new_document(conn, first)


def test_a_first_assignment_has_no_previous_subject_and_needs_no_reason(conn: Connection) -> None:
    first, _, document_id = _two_subjects_and_a_document(conn)
    assert new_assignment(conn, document_id, first)


def test_a_first_assignment_cannot_claim_a_previous_subject(conn: Connection) -> None:
    first, second, document_id = _two_subjects_and_a_document(conn)
    with pytest.raises(errors.CheckViolation):
        new_assignment(conn, document_id, second, previous_subject_id=first)


def test_a_reassignment_needs_a_previous_subject_that_differs_and_a_reason(
    conn: Connection,
) -> None:
    first, second, document_id = _two_subjects_and_a_document(conn)
    reassign: dict[str, Any] = {
        "action": "reassign",
        "previous_subject_id": first,
        "reason": "Wrongly assigned at upload",
    }
    assert new_assignment(conn, document_id, second, **reassign)

    with pytest.raises(errors.CheckViolation):  # no previous subject
        new_assignment(conn, document_id, second, **{**reassign, "previous_subject_id": None})
    with pytest.raises(errors.CheckViolation):  # same subject
        new_assignment(conn, document_id, first, **reassign)
    with pytest.raises(errors.CheckViolation):  # no reason
        new_assignment(conn, document_id, second, **{**reassign, "reason": None})
    with pytest.raises(errors.CheckViolation):  # blank reason
        new_assignment(conn, document_id, second, **{**reassign, "reason": "   "})


def test_assignment_actions_are_limited_to_the_known_ones(conn: Connection) -> None:
    first, _, document_id = _two_subjects_and_a_document(conn)
    with pytest.raises(errors.CheckViolation):
        new_assignment(conn, document_id, first, action="suggest")


def test_assignment_history_can_never_be_changed_or_deleted(conn: Connection) -> None:
    first, _, document_id = _two_subjects_and_a_document(conn)
    assignment_id = new_assignment(conn, document_id, first)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute(
            "UPDATE document_subject_assignment SET reason = 'edited' WHERE id = %s",
            (assignment_id,),
        )
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute("DELETE FROM document_subject_assignment WHERE id = %s", (assignment_id,))


def test_an_assignment_must_refer_to_a_real_document_subject_and_user(conn: Connection) -> None:
    first, _, document_id = _two_subjects_and_a_document(conn)
    with pytest.raises(errors.ForeignKeyViolation):
        new_assignment(conn, uuid4(), first)
    with pytest.raises(errors.ForeignKeyViolation):
        new_assignment(conn, document_id, uuid4())
    with pytest.raises(errors.ForeignKeyViolation):
        new_assignment(conn, document_id, first, assigned_by=uuid4())


def test_psycopg_reports_these_as_constraint_errors_not_generic_failures() -> None:
    # The services rely on specific exception classes; keep this guard if psycopg is ever swapped.
    assert issubclass(errors.CheckViolation, psycopg.errors.IntegrityError)
