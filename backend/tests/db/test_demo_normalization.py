"""The recordings that let the replay provider normalize the seeded documents (a demonstration).

A developer who seeds the fixtures, extracts a document, loads the terminology, and asks for its
terms to be matched with the default settings should get mappings, not `no_recorded_response`.
These tests do exactly that for each of the six documents with the default recordings, so a change
to the prompt, the sample terminology, or an extraction recording that stales a reply is caught here
and not by a confused person.
"""

import json
from pathlib import Path

from medatlas.__main__ import _build_provider
from medatlas.ai.client.replay_provider import ReplayProvider
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service, document_service
from medatlas.extraction.service import (
    extract_stage,
    extraction_service,
    normalization_service,
    normalize_stage,
)
from medatlas.platform.actor import get_actor
from medatlas.platform.config import (
    DEFAULT_NORMALIZATION_RECORDINGS_FILE,
    DEFAULT_RECORDINGS_FILE,
    Settings,
)
from medatlas.platform.db import Database
from medatlas.processing.service import run_service, worker_service
from medatlas.subject.service import subject_service
from medatlas.synthetic.service.fixture_service import load_fixture_set
from medatlas.terminology.service import mapping_service
from tests.db.normalize_helpers import load_terminology
from tests.db.processing_helpers import parse_handlers, queue_parse

MODEL = "recorded-model-1"


def test_every_seeded_document_can_be_normalized_with_the_default_recordings(
    db: Database, tmp_path: Path
) -> None:
    store = BlobStore(tmp_path / "storage")
    load_fixture_set(db, store, get_actor(), max_bytes=1024 * 1024)
    load_terminology(db)
    documents = document_service.list_documents(
        db, limit=100, cursor=None, subject_id=None, subject_state=None
    ).items
    assert len(documents) == 6

    extraction = extract_stage.make_stage(
        ReplayProvider.from_file(DEFAULT_RECORDINGS_FILE), model=MODEL
    )
    provider = ReplayProvider.from_file(DEFAULT_NORMALIZATION_RECORDINGS_FILE)
    normalization = normalize_stage.make_stage(provider, model=MODEL)
    stranger = subject_service.create_subject(db, display_label="SYN-0099")

    suggested = 0
    for document in documents:
        if document.subject_id is None:  # the unattributed note: a person assigns it first
            assignment_service.create_assignment(
                db, get_actor(), document.id, action="assign", subject_id=stranger.id, reason=None
            )
        queue_parse(db, document)
        assert worker_service.run_next(db, parse_handlers(store)) is True
        extraction_service.start_extract(
            db, document.id, document.latest_version.id, provider="replay", model=MODEL
        )
        assert worker_service.run_next(db, {"extract": extraction}) is True

        run = normalization_service.start_normalize(
            db, document.id, document.latest_version.id, provider="replay", model=MODEL
        ).run
        assert worker_service.run_next(db, {"normalize": normalization}) is True

        done = run_service.get_run(db, run.id)
        assert (done.status, done.error_code) == ("succeeded", None), document.id
        assert done.proposals_rejected == 0, "a demonstration recording must be clean"
        assert (done.proposals_accepted or 0) > 0, (
            "every seeded document has wordings the rules know"
        )
        page = mapping_service.list_version_mappings(
            db, document.id, document.latest_version.id, limit=500, cursor=None
        )
        assert len(page.items) == done.proposals_accepted
        assert {m.verification_state for m in page.items} == {"unverified"}
        suggested += sum(1 for m in page.items if m.method == "ai_suggested")

    assert suggested == 3, "the demonstration shows a few suggestions for a reviewer to check"
    assert provider.unused_recordings == 0, "a recording nobody asked for is stale"


def _recorded(path: Path) -> int:
    return len(json.loads(path.read_text(encoding="utf-8"))["interactions"])


def test_the_default_provider_serves_the_extraction_and_the_normalization_recordings() -> None:
    settings = Settings(database_url="postgresql://unused", environment="test")
    provider, model = _build_provider(settings)
    assert isinstance(provider, ReplayProvider)
    assert model == MODEL
    assert provider.unused_recordings == _recorded(DEFAULT_RECORDINGS_FILE) + _recorded(
        DEFAULT_NORMALIZATION_RECORDINGS_FILE
    )


def test_a_configured_recordings_file_replaces_the_defaults(tmp_path: Path) -> None:
    own = tmp_path / "own.json"
    own.write_text(
        json.dumps(
            {"synthetic": True, "description": "An empty file for a test.", "interactions": []}
        )
    )
    settings = Settings(
        database_url="postgresql://unused", environment="test", ai_recordings_file=own
    )
    provider, _ = _build_provider(settings)
    assert isinstance(provider, ReplayProvider)
    assert provider.unused_recordings == 0


def test_the_normalization_recordings_are_synthetic_and_hold_no_document_text() -> None:
    text = DEFAULT_NORMALIZATION_RECORDINGS_FILE.read_text(encoding="utf-8")
    assert '"synthetic": true' in text
    assert "SYNTHETIC DOCUMENT" not in text  # only wordings of facts are ever put to a model here
    ReplayProvider.from_file(DEFAULT_NORMALIZATION_RECORDINGS_FILE)  # refuses an unmarked file
