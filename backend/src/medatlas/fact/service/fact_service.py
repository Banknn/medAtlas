"""Recording extracted facts, and reading them back.

`record_extracted_conditions` is called by the extraction stage inside the transaction in which its
run becomes `succeeded`, so a run's facts, their spans, their evidence, and the run's success are
written together or not at all (ADR-0013, ADR-0015).

Re-extraction is idempotent (DATA-MODEL 3.6). A proposal equivalent to a fact that already exists,
in any state, creates no fact: the new run is recorded as another piece of evidence for the
existing one (corroboration). Nothing about an existing fact changes, so a human decision cannot be
undone by extracting again.
"""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.fact.repo import fact_repo
from medatlas.fact.service.proposal_key import proposal_key
from medatlas.fact.type.fact import (
    ConditionToRecord,
    Fact,
    FactEvidence,
    FactPage,
    RecordResult,
)
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError


def record_extracted_conditions(
    conn: Connection,
    *,
    subject_id: UUID,
    document_version_id: UUID,
    run_id: UUID,
    conditions: Sequence[ConditionToRecord],
) -> RecordResult:
    """Store each validated condition as a new unverified fact, or corroborate the fact it matches.

    The same wording at a second place in the version is the same fact: its place is added as
    evidence, and it is neither a new fact nor "already known" (it was found by this run).
    Must run inside the caller's transaction. The database checks that every new fact is whole,
    that its evidence is in the parse the run read and about the fact's own subject, and that it
    is not a duplicate.
    """
    created = 0
    corroborated = 0
    created_here: set[UUID] = set()
    for condition in conditions:
        span = condition.span
        span_id = fact_repo.get_or_create_span(
            conn,
            segment_id=span.segment_id,
            start_offset=span.start_offset,
            end_offset=span.end_offset,
            quote=span.quote,
        )
        key = proposal_key(subject_id, document_version_id, condition)
        fact_id = fact_repo.find_by_key(conn, subject_id, key)
        is_new = fact_id is None
        if fact_id is None:
            fact_id = fact_repo.insert_fact(
                conn, subject_id=subject_id, run_id=run_id, proposal_key=key
            )
            # None means another run stored the same proposal between the lookup and the insert.
            is_new = fact_id is not None
            if fact_id is None:
                fact_id = fact_repo.find_by_key(conn, subject_id, key)
            elif is_new:
                fact_repo.insert_condition_revision(
                    conn,
                    fact_id=fact_id,
                    run_id=run_id,
                    polarity=condition.polarity,
                    experiencer=condition.experiencer,
                    modality=condition.modality,
                    certainty=condition.certainty,
                    condition_text=condition.condition_text,
                )
        assert fact_id is not None  # noqa: S101  (it exists: found, created, or stored by a racer)
        fact_repo.insert_evidence(conn, fact_id=fact_id, span_id=span_id, run_id=run_id)
        if is_new:
            created += 1
            created_here.add(fact_id)
        elif fact_id not in created_here:
            corroborated += 1
    return RecordResult(created=created, corroborated=corroborated)


def document_has_facts(conn: Connection, document_id: UUID) -> bool:
    """Whether any fact comes from or cites this document (so it can no longer be reassigned)."""
    return fact_repo.has_facts_for_document(conn, document_id)


def _decode_cursor(cursor: str | None) -> int:
    """The cursor is the number of facts already seen. Facts are only ever added at the end."""
    if cursor is None:
        return 0
    if not cursor.isascii() or not cursor.isdigit():
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422)
    return int(cursor)


def _assemble(
    rows: Sequence[dict[str, Any]], evidence_by_fact: dict[UUID, list[FactEvidence]]
) -> list[Fact]:
    return [fact_repo.to_fact(row, evidence_by_fact.get(row["id"], [])) for row in rows]


def list_facts_for_version(
    db: Database, document_id: UUID, version_id: UUID, *, limit: int, cursor: str | None
) -> FactPage:
    """One page of the facts evidenced in a version, in extraction order, with its evidence."""
    offset = _decode_cursor(cursor)
    with db.transaction() as conn:
        if not fact_repo.version_exists(conn, document_id, version_id):
            raise AppError(
                "document_version_not_found", "Document version not found", status_code=404
            )
        rows = fact_repo.list_for_version(conn, version_id, limit=limit + 1, offset=offset)
        page_rows = rows[:limit]
        evidence_by_fact: dict[UUID, list[FactEvidence]] = defaultdict(list)
        for evidence in fact_repo.evidence_rows(
            conn, [row["id"] for row in page_rows], version_id=version_id
        ):
            evidence_by_fact[evidence["fact_id"]].append(fact_repo.to_evidence(evidence))
    next_cursor = str(offset + limit) if len(rows) > limit else None
    return FactPage(items=_assemble(page_rows, evidence_by_fact), next_cursor=next_cursor)


def get_fact(db: Database, fact_id: UUID) -> Fact:
    """One fact with all its evidence, wherever that evidence lies."""
    with db.transaction() as conn:
        row = fact_repo.get_row(conn, fact_id)
        if row is None:
            raise AppError("fact_not_found", "Fact not found", status_code=404)
        evidence = [
            fact_repo.to_evidence(e)
            for e in fact_repo.evidence_rows(conn, [fact_id], version_id=None)
        ]
    return fact_repo.to_fact(row, evidence)
