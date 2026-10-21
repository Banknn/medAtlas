"""Helpers for tests that run a normalization end to end through the real worker.

A note is uploaded to a new subject, parsed, and extracted with a scripted model standing in for the
provider (the same path as `extraction_helpers`); terminology is loaded; then a `normalize` run is
queued and executed with another scripted model. Everything is synthetic.
"""

import json
import re

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.extraction.service import normalization_service, normalize_stage
from medatlas.platform.db import Database
from medatlas.processing.service import run_service, worker_service
from medatlas.processing.type.run import ProcessingRun
from medatlas.terminology.service import loader, mapping_service
from medatlas.terminology.type.terminology import Mapping
from tests.db.extraction_helpers import parsed_document, queue_extraction, run_extract
from tests.extraction_support import (
    MODEL,
    ScriptedModel,
    always,
    medication_proposal,
    observation_proposal,
    proposal,
    reply,
)

NOTE = (
    "The patient reports high blood pressure and SOB.\n\n"
    "Haemoglobin 118 g/L was measured.\n\n"
    "She takes metformin 500 mg daily."
)

HIGH_BP = proposal("p1", "high blood pressure")
SOB = proposal("p1", "SOB")
HAEMOGLOBIN = observation_proposal("p2", "Haemoglobin 118 g/L", "Haemoglobin", "118", unit="g/L")
METFORMIN = medication_proposal(
    "p3", "metformin 500 mg daily", "metformin", dose="500 mg", frequency="daily"
)
EXTRACTION = reply(HIGH_BP, SOB, observations=(HAEMOGLOBIN,), medications=(METFORMIN,))

SAMPLE = "medatlas-sample"


def load_terminology(db: Database) -> None:
    """The sample concepts and the unit subset the project ships (loaded again, they are no-ops)."""
    for path in loader.DEFAULT_FILES:
        loader.load_system(db, loader.read_terminology_file(path))


def document_with_facts(
    db: Database, store: BlobStore, note: str = NOTE, extraction: str = EXTRACTION
) -> Document:
    """An assigned, parsed document whose facts were extracted (all unverified)."""
    document = parsed_document(db, store, note)
    queue_extraction(db, document)
    run_extract(db, always(extraction))
    return document


def wordings_in(request_prompt: str) -> list[tuple[str, str]]:
    """The (label, wording) lines a normalization prompt shows the model, in order."""
    block = request_prompt.split("<wordings>\n", 1)[1].split("\n</wordings>", 1)[0]
    return [
        (found.group(1), found.group(2))
        for line in block.split("\n")
        if (found := re.match(r"^\[(w[0-9]+)\] (.*)$", line))
    ]


def answering(replies: dict[str, tuple[str | None, str | None] | None]) -> ScriptedModel:
    """A model that answers each wording as `replies` says (by the wording, case aside).

    A wording not listed is answered "no concept". The model records the requests it was sent.
    """
    lowered = {wording.lower(): answer for wording, answer in replies.items()}

    def respond(request: object) -> str:
        prompt = getattr(request, "prompt")  # noqa: B009  (a GenerationRequest)
        matches = []
        for label, wording in wordings_in(prompt):
            system, code = lowered.get(wording.lower()) or (None, None)
            matches.append({"item": label, "system": system, "code": code})
        return json.dumps({"matches": matches})

    return ScriptedModel(respond)


def queue_normalization(db: Database, document: Document, *, model: str = MODEL) -> ProcessingRun:
    return normalization_service.start_normalize(
        db, document.id, document.latest_version.id, provider="fake", model=model
    ).run


def run_normalize(
    db: Database, provider: ScriptedModel, *, model: str = MODEL, max_attempts: int = 3
) -> None:
    """Let the worker take the oldest queued run, which must be a normalization."""
    stage = normalize_stage.make_stage(provider, model=model)
    assert worker_service.run_next(db, {"normalize": stage}, max_attempts=max_attempts) is True


def normalize_runs(db: Database, document: Document) -> list[ProcessingRun]:
    """Every normalize run of the document's latest version, oldest first."""
    page = run_service.list_runs(
        db,
        limit=100,
        cursor=None,
        document_version_id=document.latest_version.id,
        stage="normalize",
    )
    return list(reversed(page.items))


def mappings_of(
    db: Database, document: Document, *, include_rejected: bool = False
) -> list[Mapping]:
    page = mapping_service.list_version_mappings(
        db,
        document.id,
        document.latest_version.id,
        limit=200,
        cursor=None,
        include_rejected=include_rejected,
    )
    return page.items


def by_text(mappings: list[Mapping]) -> dict[str, Mapping]:
    """The mappings keyed by the fact's own wording."""
    return {m.source_text: m for m in mappings}
