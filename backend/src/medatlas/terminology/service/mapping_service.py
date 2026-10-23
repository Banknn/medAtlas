"""Storing mappings, reading them, and the steps a decision about one asks of this module.

A mapping puts a meaning beside a fact's wording (ADR-0020). Storing is called by the normalize
stage inside the transaction in which its run becomes `succeeded`; reading never changes anything.
The state of a mapping is moved only by `apply_decision`, which the `verification` service calls in
the transaction in which it records a decision. Nothing in this module decides for a reviewer.
"""

import base64
import binascii
import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.terminology.repo import terminology_repo
from medatlas.terminology.service import unit_conversion
from medatlas.terminology.service.terminology_service import concept_view
from medatlas.terminology.type.terminology import (
    Mapping,
    MappingDecisionContext,
    MappingPage,
    MappingReviewContext,
    MappingReviewEntry,
    MappingReviewPage,
    MappingRun,
    MappingState,
    MappingToRecord,
    NormalizedQuantity,
    RecordedMappings,
)

MappedKey = tuple[UUID, int, str]  # (fact, revision, field)


def mapped_keys(db: Database, fact_ids: Sequence[UUID]) -> set[MappedKey]:
    """Which wordings of these facts already have a mapping (in any state)."""
    if not fact_ids:
        return set()
    with db.transaction() as conn:
        rows = terminology_repo.mapped_keys(conn, fact_ids)
    return {(row["fact_id"], row["revision_number"], row["field"]) for row in rows}


def record_mappings(
    conn: Connection, *, run_id: UUID, mappings: Sequence[MappingToRecord]
) -> RecordedMappings:
    """Store a run's validated candidates as `unverified` mappings, once each.

    Called inside the transaction in which the run becomes `succeeded`. A wording that has a
    mapping by now (another run got there first) keeps it: nothing is overwritten, and the
    candidate is counted as already mapped.
    """
    created = 0
    for mapping in mappings:
        inserted = terminology_repo.insert_mapping(
            conn,
            fact_id=mapping.fact_id,
            revision_number=mapping.revision_number,
            field=mapping.field,
            concept_id=mapping.concept_id,
            method=mapping.method,
            run_id=run_id,
        )
        if inserted is not None:
            created += 1
    return RecordedMappings(created=created, already_mapped=len(mappings) - created)


# --- reading ------------------------------------------------------------------------------------


def _quantity(row: dict[str, Any]) -> NormalizedQuantity | None:
    """A stated number in the canonical unit, for a unit mapping onto a UCUM unit that converts.

    Never for a mapping a reviewer rejected: they said the unit does not fit the wording, so the
    number is left as stated. For one that is unverified or verified it is computed, and the
    mapping's own state is shown beside it.
    """
    if (
        row["field"] != "observation_unit"
        or row["verification_state"] == "rejected"
        or row["system_code"] != unit_conversion.UCUM_SYSTEM_CODE
        or row["value_numeric"] is None
    ):
        return None
    return unit_conversion.to_canonical(row["concept_code"], row["value_numeric"])


def to_mapping(row: dict[str, Any]) -> Mapping:
    return Mapping(
        id=row["id"],
        fact_id=row["fact_id"],
        fact_type=row["fact_type"],
        revision_number=row["revision_number"],
        field=row["field"],
        source_text=row["source_text"],
        concept=concept_view(
            {
                "id": row["concept_id"],
                "code": row["concept_code"],
                "display": row["concept_display"],
                "domain": row["concept_domain"],
                "system_code": row["system_code"],
                "system_version": row["system_version"],
                "system_name": row["system_name"],
                "system_kind": row["system_kind"],
            }
        ),
        method=row["method"],
        verification_state=row["verification_state"],
        decision_number=row["last_decision_number"],
        created_at=row["created_at"],
        run=MappingRun(
            run_id=row["run_id"],
            component_name=row["component_name"],
            component_version=row["component_version"],
            provider=row["provider"],
            model=row["model"],
            finished_at=row["finished_at"],
        ),
        quantity=_quantity(row),
        current_revision_number=row["current_revision_number"],
    )


def _encode_version_cursor(row: dict[str, Any]) -> str:
    raw = json.dumps(
        {
            "t": row["fact_created_at"].isoformat(),
            "f": str(row["fact_id"]),
            "n": row["revision_number"],
            "k": row["field"],
        }
    )
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_version_cursor(token: str) -> tuple[datetime, UUID, int, str]:
    try:
        padded = token + "=" * (-len(token) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        created = datetime.fromisoformat(data["t"])
        if (
            created.tzinfo is None
            or not isinstance(data["n"], int)
            or not isinstance(data["k"], str)
        ):
            raise ValueError("not a cursor this service wrote")
        return created, UUID(data["f"]), data["n"], data["k"]
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422) from error


def list_version_mappings(
    db: Database,
    document_id: UUID,
    version_id: UUID,
    *,
    limit: int,
    cursor: str | None,
    include_rejected: bool = False,
) -> MappingPage:
    """One page of the mappings of a version's facts, in the order the facts were extracted.

    A rejected mapping, and the mappings of a rejected fact, are left out unless
    `include_rejected` (the default view hides what a reviewer threw away).
    """
    after = _decode_version_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        if not terminology_repo.version_exists(conn, document_id, version_id):
            raise AppError(
                "document_version_not_found", "Document version not found", status_code=404
            )
        rows = terminology_repo.list_for_version(
            conn,
            version_id,
            include_rejected=include_rejected,
            limit=limit + 1,
            after=after,
        )
    page_rows = rows[:limit]
    next_cursor = _encode_version_cursor(page_rows[-1]) if len(rows) > limit else None
    return MappingPage(items=[to_mapping(row) for row in page_rows], next_cursor=next_cursor)


def list_fact_mappings(db: Database, fact_id: UUID) -> list[Mapping]:
    """Every mapping of a fact, of every revision, latest revision first (404 if no such fact)."""
    with db.transaction() as conn:
        if not terminology_repo.fact_exists(conn, fact_id):
            raise AppError("fact_not_found", "Fact not found", status_code=404)
        rows = terminology_repo.list_for_fact(conn, fact_id)
    return [to_mapping(row) for row in rows]


def get_mapping(db: Database, mapping_id: UUID) -> Mapping:
    with db.transaction() as conn:
        row = terminology_repo.get_mapping(conn, mapping_id)
    if row is None:
        raise AppError("mapping_not_found", "Mapping not found", status_code=404)
    return to_mapping(row)


def load_mapping(conn: Connection, mapping_id: UUID) -> Mapping:
    """The mapping as it is, inside a transaction that already holds it (after a decision)."""
    row = terminology_repo.get_mapping(conn, mapping_id)
    assert row is not None  # noqa: S101  (the caller has just decided it)
    return to_mapping(row)


# --- the review queue ---------------------------------------------------------------------------


def _review_entry(row: dict[str, Any]) -> MappingReviewEntry:
    return MappingReviewEntry(
        mapping=to_mapping(row),
        context=MappingReviewContext(
            document_id=row["document_id"],
            version_id=row["version_id"],
            file_name=row["file_name"],
            document_type=row["document_type"],
            subject_label=row["subject_label"],
            prompt_name=row["prompt_name"],
            prompt_version=row["prompt_version"],
        ),
    )


def _encode_review_cursor(row: dict[str, Any]) -> str:
    raw = json.dumps(
        {"p": row["priority"], "t": row["created_at"].isoformat(), "i": str(row["id"])}
    )
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_review_cursor(token: str) -> tuple[int, datetime, UUID]:
    try:
        padded = token + "=" * (-len(token) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        created_at = datetime.fromisoformat(data["t"])
        if created_at.tzinfo is None or data["p"] not in (0, 1, 2):
            raise ValueError("not a cursor this service wrote")
        return int(data["p"]), created_at, UUID(data["i"])
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422) from error


def get_for_review(db: Database, mapping_id: UUID) -> MappingReviewEntry:
    """One mapping in any state, with the document its fact is from."""
    with db.transaction() as conn:
        row = terminology_repo.get_for_review(conn, mapping_id)
    if row is None:
        raise AppError("mapping_not_found", "Mapping not found", status_code=404)
    return _review_entry(row)


def list_for_review(
    db: Database,
    *,
    state: MappingState,
    field: str | None,
    purpose: str = "research",
    limit: int,
    cursor: str | None,
) -> MappingReviewPage:
    """One page of the mappings in a state. For `unverified` this is the mapping review queue:
    what a model suggested first, then what a synonym matched, then what matched exactly; the
    method is shown with each item, so the order can always be explained."""
    after = _decode_review_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        rows = terminology_repo.list_for_review(
            conn, state=state, field=field, purpose=purpose, limit=limit + 1, after=after
        )
    page_rows = rows[:limit]
    next_cursor = _encode_review_cursor(page_rows[-1]) if len(rows) > limit and page_rows else None
    return MappingReviewPage(
        items=[_review_entry(row) for row in page_rows], next_cursor=next_cursor
    )


# --- deciding (ADR-0020) ------------------------------------------------------------------------
# The `verification` service decides what may happen and records the decision; these are the steps
# it asks of this module, inside the one transaction it opened. Nothing else changes a mapping's
# state.


def lock_for_decision(conn: Connection, mapping_id: UUID) -> MappingDecisionContext:
    """Lock the mapping and say where it stands (404 if there is no such mapping)."""
    row = terminology_repo.lock_for_decision(conn, mapping_id)
    if row is None:
        raise AppError("mapping_not_found", "Mapping not found", status_code=404)
    return MappingDecisionContext(
        mapping_id=row["id"],
        state=row["verification_state"],
        last_decision_number=row["last_decision_number"],
    )


def apply_decision(
    conn: Connection, mapping_id: UUID, *, state: MappingState, decision_number: int
) -> None:
    """Move the mapping onto the decision just recorded. Called only by the verification service."""
    terminology_repo.move_to_decision(
        conn, mapping_id, state=state, decision_number=decision_number
    )
