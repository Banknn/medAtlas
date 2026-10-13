"""The recordings that let the replay provider extract from the seeded documents (a demonstration).

A developer who seeds the fixtures and asks for an extraction with the default settings should get
facts, not `no_recorded_response`. These tests load the real fixtures, parse them with the real
worker, and extract each with the default recordings file, so a change to the prompt, the parser, or
a fixture document that stales a recording is caught here and not by a confused person.
"""

from pathlib import Path

import pytest

from medatlas.ai.client.replay_provider import ReplayProvider
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service, document_service
from medatlas.document.type.document import Document
from medatlas.extraction.service import extract_stage, extraction_service
from medatlas.fact.service import fact_service
from medatlas.platform.actor import get_actor
from medatlas.platform.config import DEFAULT_RECORDINGS_FILE
from medatlas.platform.db import Database
from medatlas.processing.service import run_service, worker_service
from medatlas.subject.service import subject_service
from medatlas.synthetic.service.fixture_service import load_fixture_set
from tests.db.processing_helpers import parse_handlers, queue_parse

MODEL = "recorded-model-1"


def _documents(db: Database) -> list[Document]:
    return document_service.list_documents(
        db, limit=100, cursor=None, subject_id=None, subject_state=None
    ).items


def test_every_seeded_document_can_be_extracted_with_the_default_recordings(
    db: Database, tmp_path: Path
) -> None:
    store = BlobStore(tmp_path / "storage")
    load_fixture_set(db, store, get_actor(), max_bytes=1024 * 1024)
    documents = _documents(db)
    assert len(documents) == 6

    provider = ReplayProvider.from_file(DEFAULT_RECORDINGS_FILE)
    stage = extract_stage.make_stage(provider, model=MODEL)
    stranger = subject_service.create_subject(db, display_label="SYN-0099")

    for document in documents:
        if document.subject_id is None:  # the unattributed note: a person assigns it first
            assignment_service.create_assignment(
                db, get_actor(), document.id, action="assign", subject_id=stranger.id, reason=None
            )
        queue_parse(db, document)
        assert worker_service.run_next(db, parse_handlers(store)) is True
        run = extraction_service.start_extract(
            db, document.id, document.latest_version.id, provider="replay", model=MODEL
        ).run
        assert worker_service.run_next(db, {"extract": stage}) is True

        done = run_service.get_run(db, run.id)
        assert (done.status, done.error_code) == ("succeeded", None), document.id
        assert done.proposals_rejected == 0, "a demonstration recording must be clean"
        assert (done.proposals_accepted or 0) > 0
        facts = fact_service.list_facts_for_version(
            db, document.id, document.latest_version.id, limit=200, cursor=None
        )
        assert len(facts.items) == done.proposals_accepted

    assert provider.unused_recordings == 0, "a recording nobody asked for is stale"


def test_the_recordings_say_they_are_synthetic_and_hold_no_real_data() -> None:
    text = DEFAULT_RECORDINGS_FILE.read_text(encoding="utf-8")
    assert '"synthetic": true' in text
    assert "SYNTHETIC DOCUMENT" in text  # every recorded input is one of the invented documents


@pytest.mark.parametrize(
    "name", ["extraction-recordings.json", "extraction-golden-recordings.json"]
)
def test_each_recordings_file_declares_itself_synthetic(name: str) -> None:
    path = DEFAULT_RECORDINGS_FILE.parent / name
    ReplayProvider.from_file(path)  # refuses a file that is not marked synthetic
