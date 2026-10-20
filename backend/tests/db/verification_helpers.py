"""SQL helpers for decisions and corrected revisions. They write valid rows for a test to break.

They do what the service does, in the same order: the revision a correction creates, then the
decision, then the move of the fact onto that decision, all in one transaction.
"""

from typing import Any
from uuid import UUID

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.db import Connection

STATE_AFTER = {
    "verify": "verified",
    "correct": "corrected",
    "reject": "rejected",
    "reopen": "unverified",
}


def new_reviewer(conn: Connection, name: str = "Second reviewer") -> UUID:
    row = conn.execute(
        "INSERT INTO app_user (display_name) VALUES (%s) RETURNING id", (name,)
    ).fetchone()
    assert row is not None
    reviewer: UUID = row["id"]
    return reviewer


def write_correction_revision(
    conn: Connection,
    fact_id: UUID,
    *,
    number: int = 2,
    user: UUID = LOCAL_USER_ID,
    revision: dict[str, Any] | None = None,
    content_table: str | None = "fact_condition",
    content: dict[str, Any] | None = None,
) -> None:
    """A reviewer's revision of a condition (or another type, with its table and content)."""
    row = conn.execute("SELECT fact_type FROM fact WHERE id = %s", (fact_id,)).fetchone()
    assert row is not None
    fact_type = row["fact_type"]
    values: dict[str, Any] = {
        "fact_id": fact_id,
        "revision_number": number,
        "fact_type": fact_type,
        "polarity": "negated",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
        "created_by_run_id": None,
        "created_by_user_id": user,
        **(revision or {}),
    }
    conn.execute(
        f"INSERT INTO fact_revision ({', '.join(values)}) "  # noqa: S608  (constant names)
        f"VALUES ({', '.join(['%s'] * len(values))})",
        list(values.values()),
    )
    if content_table is not None:
        typed = {"fact_id": fact_id, "revision_number": number, **(content or {})}
        if content_table == "fact_condition" and "condition_text" not in typed:
            typed["condition_text"] = "type 2 diabetes mellitus, as the reviewer reads it"
        conn.execute(
            f"INSERT INTO {content_table} ({', '.join(typed)}) "  # noqa: S608  (constant names)
            f"VALUES ({', '.join(['%s'] * len(typed))})",
            list(typed.values()),
        )


def insert_decision(
    conn: Connection,
    fact_id: UUID,
    *,
    decision: str,
    number: int,
    from_state: str,
    revision: int = 1,
    reviewer: UUID = LOCAL_USER_ID,
    reason: str | None = "because",
    to_state: str | None = None,
) -> UUID:
    row = conn.execute(
        """
        INSERT INTO verification_decision
            (fact_id, decision_number, decision, from_state, to_state, revision_number,
             reviewer_id, reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (
            fact_id,
            number,
            decision,
            from_state,
            to_state or STATE_AFTER[decision],
            revision,
            reviewer,
            reason,
        ),
    ).fetchone()
    assert row is not None
    decision_id: UUID = row["id"]
    return decision_id


def move_fact(conn: Connection, fact_id: UUID, *, state: str, number: int) -> None:
    conn.execute(
        "UPDATE fact SET verification_state = %s, last_decision_number = %s WHERE id = %s",
        (state, number, fact_id),
    )


def decide(
    conn: Connection,
    fact_id: UUID,
    decision: str,
    *,
    number: int = 1,
    from_state: str = "unverified",
    revision: int = 1,
    reviewer: UUID = LOCAL_USER_ID,
    reason: str | None = "because",
    move: bool = True,
) -> UUID:
    """One decision and the move of the fact onto it, in one transaction (checked at commit)."""
    with conn.transaction():
        decision_id = insert_decision(
            conn,
            fact_id,
            decision=decision,
            number=number,
            from_state=from_state,
            revision=revision,
            reviewer=reviewer,
            reason=reason,
        )
        if move:
            move_fact(conn, fact_id, state=STATE_AFTER[decision], number=number)
    return decision_id


def correct(
    conn: Connection,
    fact_id: UUID,
    *,
    number: int = 1,
    revision: int = 2,
    reviewer: UUID = LOCAL_USER_ID,
    from_state: str = "unverified",
) -> UUID:
    """A reviewer's correction: the new revision, the decision, and the fact moved onto it."""
    with conn.transaction():
        write_correction_revision(conn, fact_id, number=revision, user=reviewer)
        decision_id = insert_decision(
            conn,
            fact_id,
            decision="correct",
            number=number,
            from_state=from_state,
            revision=revision,
            reviewer=reviewer,
        )
        move_fact(conn, fact_id, state="corrected", number=number)
    return decision_id


def state_of(conn: Connection, fact_id: UUID) -> tuple[str, int | None]:
    row = conn.execute(
        "SELECT verification_state, last_decision_number FROM fact WHERE id = %s", (fact_id,)
    ).fetchone()
    assert row is not None
    return row["verification_state"], row["last_decision_number"]
