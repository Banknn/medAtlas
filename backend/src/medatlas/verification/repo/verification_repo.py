"""SQL for `verification_decision`. Persistence only: the rules are in the service and the database.

A decision is appended and never changed (migration 0015). Moving the fact onto it is the `fact`
module's step, done by its service in the same transaction.
"""

from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.verification.type.verification import Decision

_SELECT = """
    SELECT d.id, d.fact_id, d.decision_number, d.decision, d.from_state, d.to_state,
           d.revision_number, d.reviewer_id, u.display_name AS reviewer_label, d.reason,
           d.decided_at
    FROM verification_decision AS d
    JOIN app_user AS u ON u.id = d.reviewer_id
"""


def _to_decision(row: dict[str, Any]) -> Decision:
    return Decision(
        id=row["id"],
        fact_id=row["fact_id"],
        decision_number=row["decision_number"],
        decision=row["decision"],
        from_state=row["from_state"],
        to_state=row["to_state"],
        revision_number=row["revision_number"],
        reviewer_id=row["reviewer_id"],
        reviewer_label=row["reviewer_label"],
        reason=row["reason"],
        decided_at=row["decided_at"],
    )


def insert(
    conn: Connection,
    *,
    fact_id: UUID,
    decision_number: int,
    decision: str,
    from_state: str,
    to_state: str,
    revision_number: int,
    reviewer_id: UUID,
    reason: str | None,
) -> Decision:
    row = conn.execute(
        """
        INSERT INTO verification_decision
            (fact_id, decision_number, decision, from_state, to_state, revision_number,
             reviewer_id, reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (
            fact_id,
            decision_number,
            decision,
            from_state,
            to_state,
            revision_number,
            reviewer_id,
            reason,
        ),
    ).fetchone()
    assert row is not None  # noqa: S101  (an INSERT ... RETURNING yields its row)
    found = conn.execute(f"{_SELECT} WHERE d.id = %s", (row["id"],)).fetchone()
    assert found is not None  # noqa: S101  (it was just inserted)
    return _to_decision(found)


def latest(conn: Connection, fact_id: UUID) -> Decision | None:
    row = conn.execute(
        f"{_SELECT} WHERE d.fact_id = %s ORDER BY d.decision_number DESC LIMIT 1",
        (fact_id,),
    ).fetchone()
    return _to_decision(row) if row else None


def list_for_fact(conn: Connection, fact_id: UUID) -> list[Decision]:
    """Every decision about a fact, oldest first."""
    rows = conn.execute(
        f"{_SELECT} WHERE d.fact_id = %s ORDER BY d.decision_number",
        (fact_id,),
    ).fetchall()
    return [_to_decision(row) for row in rows]
