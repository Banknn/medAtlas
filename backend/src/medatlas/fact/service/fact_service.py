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

import base64
import binascii
import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from medatlas.fact.repo import fact_repo
from medatlas.fact.service.proposal_key import fact_key
from medatlas.fact.type.fact import (
    ChronologicalPage,
    ConditionRevisionContent,
    ConditionToRecord,
    DecisionContext,
    EventRevisionContent,
    EventToRecord,
    Fact,
    FactEvidence,
    FactPage,
    FactToRecord,
    FactType,
    MappableText,
    MedicationRevisionContent,
    MedicationToRecord,
    ObservationRevisionContent,
    ObservationToRecord,
    ProcedureRevisionContent,
    ProcedureToRecord,
    RecordResult,
    ReviewContext,
    ReviewEntry,
    ReviewPage,
    ReviewReason,
    RevisionContent,
    RevisionView,
    VerificationState,
)
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError


def _fact_type(fact: FactToRecord) -> FactType:
    if isinstance(fact, ConditionToRecord):
        return "condition"
    if isinstance(fact, ObservationToRecord):
        return "observation"
    if isinstance(fact, ProcedureToRecord):
        return "procedure"
    if isinstance(fact, EventToRecord):
        return "event"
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
    elif isinstance(fact, ProcedureToRecord):
        fact_repo.insert_procedure_content(
            conn, fact_id=fact_id, procedure_text=fact.procedure_text
        )
    elif isinstance(fact, EventToRecord):
        fact_repo.insert_event_content(conn, fact_id=fact_id, event_text=fact.event_text)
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
    conn: Connection,
    fact_id: UUID,
    run_id: UUID,
    fact: ObservationToRecord | MedicationToRecord | ProcedureToRecord | EventToRecord,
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

    The same wording (and, for every kind but a condition, the same time) at a second place in the
    version is the same fact: its place is added as evidence, and it is neither a new fact nor
    "already known" (it was found by this run). Must run inside the caller's transaction. The
    database checks that every new fact is whole (typed content, and a time for the four kinds that
    have one), that its evidence is in the parse the run read and about the fact's own subject,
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
    include_rejected: bool = False,
) -> FactPage:
    """One page of the facts evidenced in a version, in extraction order, with its evidence.

    `fact_type` limits the page to one type; the cursor then counts only facts of that type. A
    rejected fact is left out unless `include_rejected` (the default view hides what a reviewer
    threw away); reading one fact by id always shows it.
    """
    offset = _decode_cursor(cursor)
    with db.transaction() as conn:
        if not fact_repo.version_exists(conn, document_id, version_id):
            raise AppError(
                "document_version_not_found", "Document version not found", status_code=404
            )
        rows = fact_repo.list_for_version(
            conn,
            version_id,
            limit=limit + 1,
            offset=offset,
            fact_type=fact_type,
            include_rejected=include_rejected,
        )
        page_rows = rows[:limit]
        evidence_by_fact: dict[UUID, list[FactEvidence]] = defaultdict(list)
        for evidence in fact_repo.evidence_rows(
            conn, [row["id"] for row in page_rows], version_id=version_id
        ):
            evidence_by_fact[evidence["fact_id"]].append(fact_repo.to_evidence(evidence))
    next_cursor = str(offset + limit) if len(rows) > limit else None
    return FactPage(items=_assemble(page_rows, evidence_by_fact), next_cursor=next_cursor)


def version_has_facts(conn: Connection, version_id: UUID) -> bool:
    """Whether a version has a fact that is not rejected (inside a transaction already open)."""
    return fact_repo.version_has_facts(conn, version_id)


def list_mappable_texts(db: Database, version_id: UUID) -> list[MappableText]:
    """The wordings of a version's facts a normalization may match to concepts.

    Each is the wording of the fact's current (latest) revision, so a corrected fact offers the
    reviewer's words, not the model's. Rejected facts offer nothing. Nothing here is a fact's
    meaning: it is the text exactly as stored.
    """
    with db.transaction() as conn:
        rows = fact_repo.list_mappable_texts(conn, version_id)
    return [
        MappableText(
            fact_id=row["fact_id"],
            revision_number=row["revision_number"],
            field=row["field"],
            text=row["text"],
        )
        for row in rows
    ]


def mappable_fingerprint(db: Database, version_id: UUID) -> str:
    """A digest of exactly which wordings a normalization of this version would read now.

    It is built from which facts (not rejected) are at which revision, not from their words, and it
    changes when a fact is corrected, rejected, or reopened, and not otherwise. A normalization
    queued for one set of wordings is therefore not mistaken for one of another.
    """
    wordings = list_mappable_texts(db, version_id)
    keys = sorted(f"{w.fact_id}\t{w.revision_number}\t{w.field}" for w in wordings)
    return hashlib.sha256("\n".join(keys).encode("utf-8")).hexdigest()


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


# --- deciding (M6, ADR-0018) ---------------------------------------------------------------------
# The `verification` service decides what may happen and records the decision; these are the steps
# it asks of this module, all inside the one transaction it opened. Nothing else changes a fact's
# state.

# A plain decimal is the only value text that has a numeric (the same rule as extraction's, and the
# database holds the numeric to exactly this parse).
_PLAIN_DECIMAL = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?", re.ASCII)


def lock_for_decision(conn: Connection, fact_id: UUID) -> DecisionContext:
    """Lock the fact and say where it stands (404 if there is no such fact)."""
    context = fact_repo.lock_for_decision(conn, fact_id)
    if context is None:
        raise AppError("fact_not_found", "Fact not found", status_code=404)
    return context


def current_content(conn: Connection, fact_id: UUID) -> RevisionContent:
    """The content of the fact's current revision."""
    return fact_repo.list_revisions(conn, fact_id)[-1].content


def write_correction(
    conn: Connection, context: DecisionContext, user_id: UUID, correction: RevisionContent
) -> int:
    """Write a reviewer's revision of the fact and return its number.

    What may change is the assertion attributes and the typed content of the fact's own kind. The
    evidence, the time, the kind, and the revisions before it stay as they are. The corrected words
    are the reviewer's own (they need not appear in the quote); they are checked only for being
    whole texts. A correction that says what the current revision already says is refused, so a
    revision always means something changed.
    """
    if correction.fact_type != context.fact_type:
        raise AppError(
            "correction_type_mismatch",
            "The correction is for another kind of fact",
            status_code=422,
        )
    if correction == current_content(conn, context.fact_id):
        raise AppError("correction_unchanged", "The correction changes nothing", status_code=422)
    number = context.revision_number + 1
    fact_repo.insert_reviewed_revision(
        conn,
        fact_id=context.fact_id,
        fact_type=context.fact_type,
        revision_number=number,
        user_id=user_id,
        polarity=correction.polarity,
        experiencer=correction.experiencer,
        modality=correction.modality,
        certainty=correction.certainty,
    )
    if isinstance(correction, ConditionRevisionContent):
        fact_repo.insert_condition_content(
            conn,
            fact_id=context.fact_id,
            revision_number=number,
            condition_text=correction.condition_text,
        )
    elif isinstance(correction, ObservationRevisionContent):
        numeric = (
            Decimal(correction.value_text)
            if _PLAIN_DECIMAL.fullmatch(correction.value_text)
            else None
        )
        fact_repo.insert_observation_content(
            conn,
            fact_id=context.fact_id,
            revision_number=number,
            name=correction.name,
            value_text=correction.value_text,
            value_numeric=numeric,
            unit=correction.unit,
            reference_range=correction.reference_range,
            flag=correction.flag,
        )
    elif isinstance(correction, ProcedureRevisionContent):
        fact_repo.insert_procedure_content(
            conn,
            fact_id=context.fact_id,
            revision_number=number,
            procedure_text=correction.procedure_text,
        )
    elif isinstance(correction, EventRevisionContent):
        fact_repo.insert_event_content(
            conn,
            fact_id=context.fact_id,
            revision_number=number,
            event_text=correction.event_text,
        )
    else:
        assert isinstance(correction, MedicationRevisionContent)  # noqa: S101  (the union has no other)
        fact_repo.insert_medication_content(
            conn,
            fact_id=context.fact_id,
            revision_number=number,
            substance=correction.substance,
            dose=correction.dose,
            route=correction.route,
            frequency=correction.frequency,
            status=correction.status,
            status_text=correction.status_text,
        )
    return number


def apply_decision(
    conn: Connection, fact_id: UUID, *, state: VerificationState, decision_number: int
) -> None:
    """Move the fact onto the decision just recorded (the database refuses any other move)."""
    fact_repo.move_to_decision(conn, fact_id, state=state, decision_number=decision_number)


def load_fact(conn: Connection, fact_id: UUID) -> Fact:
    """The fact as it stands in this transaction, with all its evidence."""
    row = fact_repo.get_row(conn, fact_id)
    if row is None:
        raise AppError("fact_not_found", "Fact not found", status_code=404)
    evidence = [
        fact_repo.to_evidence(e) for e in fact_repo.evidence_rows(conn, [fact_id], version_id=None)
    ]
    return fact_repo.to_fact(row, evidence)


def list_revisions(db: Database, fact_id: UUID) -> list[RevisionView]:
    """Every revision of a fact, oldest first: the extraction's and each reviewer's correction."""
    with db.transaction() as conn:
        if fact_repo.get_row(conn, fact_id) is None:
            raise AppError("fact_not_found", "Fact not found", status_code=404)
        return fact_repo.list_revisions(conn, fact_id)


# --- the review queue ----------------------------------------------------------------------------


def _encode_review_cursor(priority: int, created_at: datetime, fact_id: UUID) -> str:
    raw = json.dumps({"p": priority, "t": created_at.isoformat(), "i": str(fact_id)})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_review_cursor(token: str) -> tuple[int, datetime, UUID]:
    try:
        padded = token + "=" * (-len(token) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        created_at = datetime.fromisoformat(data["t"])
        if created_at.tzinfo is None or data["p"] not in (0, 1):
            raise ValueError("not a cursor this service wrote")
        return int(data["p"]), created_at, UUID(data["i"])
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422) from error


def _reasons(row: dict[str, Any]) -> tuple[ReviewReason, ...]:
    reasons: list[ReviewReason] = []
    if row["reason_hedged"]:
        reasons.append("certainty_hedged")
    if row["reason_unknown"]:
        reasons.append("certainty_unknown")
    if row["reason_time_unresolved"]:
        reasons.append("time_unresolved")
    if row["reason_time_uncertain"]:
        reasons.append("time_uncertain")
    return tuple(reasons)


def _entry(row: dict[str, Any], evidence: list[FactEvidence]) -> ReviewEntry:
    return ReviewEntry(
        fact=fact_repo.to_fact(row, evidence),
        context=ReviewContext(
            document_id=row["document_id"],
            version_id=row["version_id"],
            file_name=row["file_name"],
            document_type=row["document_type"],
            subject_label=row["subject_label"],
            prompt_name=row["prompt_name"],
            prompt_version=row["prompt_version"],
        ),
        reasons=_reasons(row),
    )


def entries_for_ids(conn: Connection, fact_ids: Sequence[UUID]) -> list[ReviewEntry]:
    """These facts, in the order given, each exactly as the review and the timeline read it.

    Another module that finds facts by its own means (search) asks here for them, so that a fact
    it shows is assembled by this module and carries its state, certainty, assertion attributes,
    producer, and evidence. An id with no fact is left out; the caller got its ids from facts.
    """
    if not fact_ids:
        return []
    rows = {row["id"]: row for row in fact_repo.list_by_ids(conn, fact_ids)}
    evidence_by_fact: dict[UUID, list[FactEvidence]] = defaultdict(list)
    for evidence in fact_repo.evidence_rows(conn, list(rows), version_id=None):
        evidence_by_fact[evidence["fact_id"]].append(fact_repo.to_evidence(evidence))
    return [_entry(rows[i], evidence_by_fact.get(i, [])) for i in fact_ids if i in rows]


def get_for_review(db: Database, fact_id: UUID) -> ReviewEntry:
    """One fact in any state, with the document it is from and why it may need a closer look."""
    with db.transaction() as conn:
        row = fact_repo.get_for_review(conn, fact_id)
        if row is None:
            raise AppError("fact_not_found", "Fact not found", status_code=404)
        evidence = [
            fact_repo.to_evidence(e)
            for e in fact_repo.evidence_rows(conn, [fact_id], version_id=None)
        ]
    return _entry(row, evidence)


def list_for_review(
    db: Database,
    *,
    state: VerificationState,
    fact_type: FactType | None,
    purpose: str = "research",
    limit: int,
    cursor: str | None,
) -> ReviewPage:
    """One page of the facts in a state, with the document each is from and why it may need a look.

    For `unverified` this is the review queue: facts with a reason to look closer come first,
    then the rest, each group in the order the facts were extracted. The reasons are shown with
    each fact, so the order can always be explained.
    """
    after = _decode_review_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        rows = fact_repo.list_for_review(
            conn, state=state, fact_type=fact_type, purpose=purpose, limit=limit + 1, after=after
        )
        page_rows = rows[:limit]
        evidence_by_fact: dict[UUID, list[FactEvidence]] = defaultdict(list)
        for evidence in fact_repo.evidence_rows(
            conn, [row["id"] for row in page_rows], version_id=None
        ):
            evidence_by_fact[evidence["fact_id"]].append(fact_repo.to_evidence(evidence))
    items = [_entry(row, evidence_by_fact.get(row["id"], [])) for row in page_rows]
    next_cursor = (
        _encode_review_cursor(
            page_rows[-1]["priority"], page_rows[-1]["created_at"], page_rows[-1]["id"]
        )
        if len(rows) > limit and page_rows
        else None
    )
    return ReviewPage(items=items, next_cursor=next_cursor)


# --- a subject's facts in time order (M8) --------------------------------------------------------


def list_chronologically(
    db: Database,
    subject_id: UUID,
    *,
    states: Sequence[VerificationState],
    fact_types: Sequence[FactType] | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> ChronologicalPage:
    """A subject's facts in the order of the time each says it happened, at most `limit` of them.

    Dated facts first, in time order; then the undated ones, in extraction order (see
    `fact_repo.list_chronologically` for the exact ordering and for what a date range does to
    each). Only facts in one of `states` are read, so a caller that does not ask for `rejected`
    never sees a fact a reviewer threw away. The subject is not checked here: the caller knows
    whether it exists.
    """
    with db.transaction() as conn:
        rows = fact_repo.list_chronologically(
            conn,
            subject_id=subject_id,
            states=states,
            fact_types=fact_types,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
        )
        evidence_by_fact: dict[UUID, list[FactEvidence]] = defaultdict(list)
        for evidence in fact_repo.evidence_rows(conn, [row["id"] for row in rows], version_id=None):
            evidence_by_fact[evidence["fact_id"]].append(fact_repo.to_evidence(evidence))
    items = [_entry(row, evidence_by_fact.get(row["id"], [])) for row in rows]
    return ChronologicalPage(items=items, total=rows[0]["total_count"] if rows else 0)
