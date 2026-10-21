"""SQL for `verification_decision` rows whose target is a mapping (migration 0016).

A decision is appended and never changed. Moving the mapping onto it is the `terminology` module's
step, done by its service in the same transaction.
"""

from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.verification.type.mapping_decision import MappingDecision

_SELECT = """
    SELECT d.id, d.concept_mapping_id, d.decision_number, d.decision, d.from_state, d.to_state,
           d.reviewer_id, u.display_name AS reviewer_label, d.reason, d.decided_at
    FROM verification_decision AS d
    JOIN app_user AS u ON u.id = d.reviewer_id
"""


def _to_decision(row: dict[str, Any]) -> MappingDecision:
    return MappingDecision(
        id=row["id"],
        mapping_id=row["concept_mapping_id"],
        decision_number=row["decision_number"],
        decision=row["decision"],
        from_state=row["from_state"],
        to_state=row["to_state"],
        reviewer_id=row["reviewer_id"],
        reviewer_label=row["reviewer_label"],
        reason=row["reason"],
        decided_at=row["decided_at"],
    )


def insert(
    conn: Connection,
    *,
    mapping_id: UUID,
    decision_number: int,
    decision: str,
    from_state: str,
    to_state: str,
    reviewer_id: UUID,
    reason: str | None,
) -> MappingDecision:
    row = conn.execute(
        """
        INSERT INTO verification_decision
            (concept_mapping_id, decision_number, decision, from_state, to_state, reviewer_id,
             reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (mapping_id, decision_number, decision, from_state, to_state, reviewer_id, reason),
    ).fetchone()
    assert row is not None  # noqa: S101  (an INSERT ... RETURNING yields its row)
    found = conn.execute(f"{_SELECT} WHERE d.id = %s", (row["id"],)).fetchone()
    assert found is not None  # noqa: S101  (it was just inserted)
    return _to_decision(found)


def latest(conn: Connection, mapping_id: UUID) -> MappingDecision | None:
    row = conn.execute(
        f"{_SELECT} WHERE d.concept_mapping_id = %s ORDER BY d.decision_number DESC LIMIT 1",
        (mapping_id,),
    ).fetchone()
    return _to_decision(row) if row else None


def list_for_mapping(conn: Connection, mapping_id: UUID) -> list[MappingDecision]:
    """Every decision about a mapping, oldest first."""
    rows = conn.execute(
        f"{_SELECT} WHERE d.concept_mapping_id = %s ORDER BY d.decision_number",
        (mapping_id,),
    ).fetchall()
    return [_to_decision(row) for row in rows]
