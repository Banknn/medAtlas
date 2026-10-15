"""Helpers for tests that run an extraction end to end through the real worker.

A note is uploaded to a new subject, parsed with the real parser by the real worker, and an
`extract` run is queued and executed with a scripted model standing in for the provider.
"""

from uuid import UUID

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.extraction.service import extract_stage, extraction_service
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import Fact
from medatlas.platform.db import Database
from medatlas.processing.service import run_service, worker_service
from medatlas.processing.type.run import ProcessingRun
from medatlas.subject.service import subject_service
from medatlas.subject.type.partial_date import Precision
from tests.db.processing_helpers import parse_handlers, queue_parse, upload
from tests.extraction_support import MODEL, ScriptedModel


def parsed_document(
    db: Database,
    store: BlobStore,
    text: str,
    *,
    assigned: bool = True,
    label: str = "SYN-0001",
    document_date: tuple[str, Precision] | None = None,
) -> Document:
    """Upload a note (to a new subject unless told otherwise, with the date a person recorded, if
    any) and parse it."""
    subject = subject_service.create_subject(db, display_label=label) if assigned else None
    document = upload(
        db,
        store,
        text.encode(),
        subject_id=subject.id if subject else None,
        document_date=document_date,
    )
    queue_parse(db, document)
    assert worker_service.run_next(db, parse_handlers(store)) is True
    return document


def queue_extraction(db: Database, document: Document, *, model: str = MODEL) -> ProcessingRun:
    return extraction_service.start_extract(
        db, document.id, document.latest_version.id, provider="fake", model=model
    ).run


def run_extract(
    db: Database, provider: ScriptedModel, *, model: str = MODEL, max_attempts: int = 3
) -> None:
    """Let the worker take the oldest queued run, which must be an extraction."""
    stage = extract_stage.make_stage(provider, model=model)
    assert worker_service.run_next(db, {"extract": stage}, max_attempts=max_attempts) is True


def facts_of(db: Database, document: Document) -> list[Fact]:
    page = fact_service.list_facts_for_version(
        db, document.id, document.latest_version.id, limit=100, cursor=None
    )
    return page.items


def extract_runs_of_version(db: Database, version_id: UUID) -> list[ProcessingRun]:
    """Every extract run of a version, oldest first."""
    page = run_service.list_runs(
        db, limit=100, cursor=None, document_version_id=version_id, stage="extract"
    )
    return list(reversed(page.items))


def extract_runs(db: Database, document: Document) -> list[ProcessingRun]:
    """Every extract run of the document's latest version, oldest first."""
    return extract_runs_of_version(db, document.latest_version.id)
