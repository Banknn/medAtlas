"""SQL helpers for the terminology tables. They write valid rows for a test to break.

They do what the loader and the stage do, in the same order: the system, its concepts and their
terms; a `normalize` run; the mapping; and, for a decision, the decision and the move of the
mapping onto it in one transaction.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.db import Connection
from medatlas.terminology.service.terms import normalize_term
from medatlas.terminology.type.terminology import ConceptDomain
from tests.db.ai_helpers import HASH_A, new_prompt
from tests.db.helpers import new_run

STATE_AFTER = {"verify": "verified", "reject": "rejected", "reopen": "unverified"}


def _insert(conn: Connection, table: str, values: dict[str, Any]) -> Any:
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks}) RETURNING *",  # noqa: S608  (constant names)
        list(values.values()),
    ).fetchone()
    assert row is not None
    return row


def new_system(
    conn: Connection, code: str = "test-system", version: str = "1", **columns: Any
) -> UUID:
    values: dict[str, Any] = {
        "code": code,
        "version": version,
        "name": "A test system",
        "kind": "local_sample",
        "license_note": "Invented for a test.",
        "content_hash": HASH_A,
        **columns,
    }
    system_id: UUID = _insert(conn, "terminology_system", values)["id"]
    return system_id


def new_concept(
    conn: Connection,
    system_id: UUID,
    code: str,
    display: str,
    domain: ConceptDomain = "condition",
    *,
    synonyms: Sequence[str] = (),
) -> UUID:
    """A concept with its display term and synonyms, as the loader writes them."""
    concept_id: UUID = _insert(
        conn,
        "concept",
        {"system_id": system_id, "code": code, "display": display, "domain": domain},
    )["id"]
    for kind, term in [("display", display), *(("synonym", s) for s in synonyms)]:
        _insert(
            conn,
            "concept_term",
            {
                "system_id": system_id,
                "domain": domain,
                "normalized_term": normalize_term(term, domain),
                "concept_id": concept_id,
                "kind": kind,
                "term": term,
            },
        )
    return concept_id


def new_normalize_run(
    conn: Connection, version_id: UUID, *, status: str = "running", **columns: Any
) -> UUID:
    """A `normalize` run of a version: it names the prompt, provider, and model it used."""
    prompt = new_prompt(conn, name=f"suggest_{uuid4().hex[:12]}")
    values: dict[str, Any] = {
        "stage": "normalize",
        "component_name": "normalize_terms",
        "component_version": "1",
        "prompt_version_id": prompt,
        "provider": "replay",
        "model": "recorded-model-1",
        **columns,
    }
    return new_run(conn, version_id, status=status, **values)


def new_mapping(
    conn: Connection,
    fact_id: UUID,
    concept_id: UUID,
    run_id: UUID,
    *,
    field: str = "condition_text",
    revision: int = 1,
    method: str = "exact",
    **columns: Any,
) -> UUID:
    values: dict[str, Any] = {
        "fact_id": fact_id,
        "revision_number": revision,
        "field": field,
        "concept_id": concept_id,
        "method": method,
        "processing_run_id": run_id,
        **columns,
    }
    mapping_id: UUID = _insert(conn, "concept_mapping", values)["id"]
    return mapping_id


def insert_mapping_decision(
    conn: Connection,
    mapping_id: UUID,
    *,
    decision: str,
    number: int,
    from_state: str,
    reviewer: UUID = LOCAL_USER_ID,
    reason: str | None = "because",
    to_state: str | None = None,
    **columns: Any,
) -> UUID:
    values: dict[str, Any] = {
        "concept_mapping_id": mapping_id,
        "decision_number": number,
        "decision": decision,
        "from_state": from_state,
        "to_state": to_state or STATE_AFTER[decision],
        "reviewer_id": reviewer,
        "reason": reason,
        **columns,
    }
    decision_id: UUID = _insert(conn, "verification_decision", values)["id"]
    return decision_id


def move_mapping(conn: Connection, mapping_id: UUID, *, state: str, number: int) -> None:
    conn.execute(
        "UPDATE concept_mapping SET verification_state = %s, last_decision_number = %s "
        "WHERE id = %s",
        (state, number, mapping_id),
    )


def decide_mapping(
    conn: Connection,
    mapping_id: UUID,
    decision: str,
    *,
    number: int = 1,
    from_state: str = "unverified",
    reviewer: UUID = LOCAL_USER_ID,
    reason: str | None = "because",
    move: bool = True,
) -> UUID:
    """One decision about a mapping and the move of the mapping onto it, in one transaction."""
    with conn.transaction():
        decision_id = insert_mapping_decision(
            conn,
            mapping_id,
            decision=decision,
            number=number,
            from_state=from_state,
            reviewer=reviewer,
            reason=reason,
        )
        if move:
            move_mapping(conn, mapping_id, state=STATE_AFTER[decision], number=number)
    return decision_id


def mapping_state(conn: Connection, mapping_id: UUID) -> tuple[str, int | None]:
    row = conn.execute(
        "SELECT verification_state, last_decision_number FROM concept_mapping WHERE id = %s",
        (mapping_id,),
    ).fetchone()
    assert row is not None
    return row["verification_state"], row["last_decision_number"]
