"""Recording extracted facts, and reading them back.

`record_extracted_facts` is called by the extraction stage inside the transaction in which its run
becomes `succeeded`, so a run's facts, their spans, their evidence, their times, and the run's
success are written together or not at all (ADR-0013, ADR-0015, ADR-0017).

Re-extraction is idempotent (DATA-MODEL 3.6). A proposal equivalent to a fact that already exists,
in any state, creates no fact: the new run is recorded as another piece of evidence for the
existing one (corroboration). Nothing about an existing fact changes, so a human decision cannot be
undone by extracting again, and a corroborating run stores no time of its own (revision 1 is
immutable, and a time's evidence belongs to the run that created the revision).
"""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.fact.repo import fact_repo
from medatlas.fact.service.proposal_key import fact_key
from medatlas.fact.type.fact import (
    ConditionToRecord,
    Fact,
    FactEvidence,
    FactPage,
    FactToRecord,
    FactType,
    MedicationToRecord,
    ObservationToRecord,
    RecordResult,
)
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError


def _fact_type(fact: FactToRecord) -> FactType:
    if isinstance(fact, ConditionToRecord):
        return "condition"
    if isinstance(fact, ObservationToRecord):
        return "observation"
    return "medication_statement"


def _store_revision(conn: Connection, fact_id: UUID, run_id: UUID, fact: FactToRecord) -> None:
    """Revision 1 of a new fact: its assertion attributes and the typed content of its type."""
    fact_repo.insert_revision(
        conn,
        fact_id=fact_id,
        fact_type=_fact_type(fact),
        run_id=run_id,
        polarity=fact.polarity,
        experiencer=fact.experiencer,
        modality=fact.modality,
        certainty=fact.certainty,
    )
    if isinstance(fact, ConditionToRecord):
        fact_repo.insert_condition_content(
            conn, fact_id=fact_id, condition_text=fact.condition_text
        )
    elif isinstance(fact, ObservationToRecord):
        fact_repo.insert_observation_content(
            conn,
            fact_id=fact_id,
            name=fact.name,
            value_text=fact.value_text,
            value_numeric=fact.value_numeric,
            unit=fact.unit,
            reference_range=fact.reference_range,
            flag=fact.flag,
        )
    else:
        fact_repo.insert_medication_content(
            conn,
            fact_id=fact_id,
            substance=fact.substance,
            dose=fact.dose,
            route=fact.route,
            frequency=fact.frequency,
            status=fact.status,
            status_text=fact.status_text,
        )


def _store_temporal(
    conn: Connection, fact_id: UUID, run_id: UUID, fact: ObservationToRecord | MedicationToRecord
) -> None:
    """The time of revision 1, with its own evidence: the phrase's span and a `context` link."""
    temporal = fact.temporal
    evidence_id: UUID | None = None
    if temporal.phrase_span is not None:
        phrase_span_id = fact_repo.get_or_create_span(
            conn,
            segment_id=temporal.phrase_span.segment_id,
            start_offset=temporal.phrase_span.start_offset,
            end_offset=temporal.phrase_span.end_offset,
            quote=temporal.phrase_span.quote,
        )
        evidence_id = fact_repo.insert_evidence(
            conn, fact_id=fact_id, span_id=phrase_span_id, run_id=run_id, role="context"
        )
    fact_repo.insert_temporal(
        conn,
        fact_id=fact_id,
        fact_type=_fact_type(fact),
        temporal=temporal,
        phrase_evidence_id=evidence_id,
    )


def record_extracted_facts(
    conn: Connection,
    *,
    subject_id: UUID,
    document_version_id: UUID,
    run_id: UUID,
    facts: Sequence[FactToRecord],
) -> RecordResult:
    """Store each validated proposal as a new unverified fact, or corroborate the fact it matches.

    The same wording (and, for an observation or a medication statement, the same time) at a second
    place in the version is the same fact: its place is added as evidence, and it is neither a new
    fact nor "already known" (it was found by this run). Must run inside the caller's transaction.
    The database checks that every new fact is whole (typed content, and a time for the two types
    that have one), that its evidence is in the parse the run read and about the fact's own subject,
    and that it is not a duplicate.
    """
    created = 0
    corroborated = 0
    created_here: set[UUID] = set()
    for fact in facts:
        span = fact.span
        span_id = fact_repo.get_or_create_span(
            conn,
            segment_id=span.segment_id,
            start_offset=span.start_offset,
            end_offset=span.end_offset,
            quote=span.quote,
        )
        key = fact_key(subject_id, document_version_id, fact)
        fact_id = fact_repo.find_by_key(conn, subject_id, key)
        is_new = fact_id is None
        if fact_id is None:
            fact_id = fact_repo.insert_fact(
                conn,
                subject_id=subject_id,
                run_id=run_id,
                proposal_key=key,
                fact_type=_fact_type(fact),
            )
            # None means another run stored the same proposal between the lookup and the insert.
            is_new = fact_id is not None
            if fact_id is None:
                fact_id = fact_repo.find_by_key(conn, subject_id, key)
            else:
                _store_revision(conn, fact_id, run_id, fact)
        assert fact_id is not None  # noqa: S101  (it exists: found, created, or stored by a racer)
        fact_repo.insert_evidence(conn, fact_id=fact_id, span_id=span_id, run_id=run_id)
        if is_new:
            if not isinstance(fact, ConditionToRecord):
                _store_temporal(conn, fact_id, run_id, fact)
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
    db: Database,
    document_id: UUID,
    version_id: UUID,
    *,
    limit: int,
    cursor: str | None,
    fact_type: FactType | None = None,
) -> FactPage:
    """One page of the facts evidenced in a version, in extraction order, with its evidence.

    `fact_type` limits the page to one type; the cursor then counts only facts of that type.
    """
    offset = _decode_cursor(cursor)
    with db.transaction() as conn:
        if not fact_repo.version_exists(conn, document_id, version_id):
            raise AppError(
                "document_version_not_found", "Document version not found", status_code=404
            )
        rows = fact_repo.list_for_version(
            conn, version_id, limit=limit + 1, offset=offset, fact_type=fact_type
        )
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
