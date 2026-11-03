"""Assigning and reassigning a document's subject (ADR-0005, docs/DATA-MODEL.md section 3.2a).

Assignment is always an explicit user action recorded in an append-only history. Nothing here (or
anywhere) infers, suggests, or silently changes a document's subject.
"""

from uuid import UUID

from medatlas.document.repo import assignment_repo, document_repo, document_version_repo
from medatlas.document.service import document_service
from medatlas.document.type.document import DocumentAssignment
from medatlas.fact.service import fact_service
from medatlas.platform.actor import Actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.subject.service import subject_service


def create_assignment(
    db: Database,
    actor: Actor,
    document_id: UUID,
    *,
    action: str,
    subject_id: UUID,
    reason: str | None,
) -> DocumentAssignment:
    """Record an `assign` (document has no subject) or a `reassign` (it has one, reason required).

    The document row is locked first, so two people cannot both assign the same document, and the
    history row and the document's new subject are written in one transaction.
    """
    cleaned_reason = (reason or "").strip() or None
    with db.transaction() as conn:
        state = document_repo.lock(conn, document_id)
        if state is None:
            raise AppError("document_not_found", "Document not found", status_code=404)

        previous_subject_id: UUID | None = None
        if action == "assign":
            if state.subject_state != "unassigned":
                raise AppError(
                    "document_already_assigned",
                    "The document already has a subject; use reassign",
                    status_code=409,
                )
        else:
            if state.subject_state != "assigned":
                raise AppError(
                    "document_not_assigned",
                    "The document has no subject; use assign",
                    status_code=409,
                )
            if cleaned_reason is None:
                raise AppError(
                    "reason_required", "A reason is required to reassign", status_code=422
                )
            if state.subject_id == subject_id:
                raise AppError(
                    "subject_unchanged", "The document already has this subject", status_code=409
                )
            previous_subject_id = state.subject_id
            # A document of a generated evaluation batch stays with the subject that batch made.
            if previous_subject_id is not None:
                previous = subject_service.ensure_exists(conn, previous_subject_id)
                if previous.purpose == "evaluation":
                    raise AppError(
                        "evaluation_subject",
                        "A document of an evaluation subject cannot be moved to another subject",
                        status_code=409,
                    )
            # Reassignment is allowed only while no subject-attributed derived data exists for the
            # document (no facts, chunks, embeddings, interpretations, or evidence links; DATA-MODEL
            # 3.2a). Facts exist since M5a; every later milestone that introduces another kind of
            # derived data must add its check here, with a test, before it ships. The document row
            # is locked, and extraction takes the same lock before it stores facts, so a fact
            # cannot appear between this check and the change.
            if fact_service.document_has_facts(conn, document_id):
                raise AppError(
                    "document_has_derived_data",
                    "The document already has extracted facts, so its subject can no longer change",
                    status_code=409,
                )
            # Chunks (M11) are derived from a version's segments and enter subject-scoped search.
            # `document` cannot ask `search` (search reads documents), so it asks `processing`
            # whether a `chunk` run has succeeded for any version: a run's chunks are written in the
            # transaction that marks it succeeded, and the chunk stage takes this same row lock.
            # A run over a parse with no text made no chunks, and still blocks: it was made for
            # this subject.
            versions = document_version_repo.list_for_document(conn, document_id)
            # Embeddings (M12) are derived from chunks, so an embed run is asked about first: the
            # more specific reason is given. A run with no rows still blocks.
            if run_service.any_succeeded(
                conn, stage="embed", document_version_ids=[v.id for v in versions]
            ):
                raise AppError(
                    "document_has_embeddings",
                    "The document has been embedded for search, so its subject cannot change",
                    status_code=409,
                )
            if run_service.any_succeeded(
                conn, stage="chunk", document_version_ids=[v.id for v in versions]
            ):
                raise AppError(
                    "document_has_chunks",
                    "The document has been chunked for search, so its subject can no longer change",
                    status_code=409,
                )

        subject_service.ensure_assignable(
            conn, subject_id, synthetic_batch_id=document_repo.batch_of(conn, document_id)
        )
        assignment = assignment_repo.insert(
            conn,
            document_id=document_id,
            action=action,
            previous_subject_id=previous_subject_id,
            subject_id=subject_id,
            assigned_by=actor.user_id,
            reason=cleaned_reason,
        )
        document_repo.set_subject(conn, document_id, subject_id)
        return document_service.with_assignment_labels(conn, [assignment])[0]
