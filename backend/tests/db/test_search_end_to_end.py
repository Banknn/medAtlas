"""Search over generated documents that went through every real stage (M10 data, M11 search).

Documents are generated for evaluation subjects, parsed, extracted by a perfect reader of the
generator's key (so the facts are what the key lists), and chunked. Then every statement the key
lists is searched for by its own words, inside its own subject: the passage that states it, and the
fact that records it, must both come back. It shows that the stages, the index, and the mapping to
a place in a document agree. It does not show how a model reads these documents, or how search
performs on real notes.
"""

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service
from medatlas.extraction.service import extract_stage, extraction_service, golden_eval
from medatlas.extraction.service.oracle_model import ORACLE_MODEL, KeyOracle
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.processing.service import worker_service
from medatlas.search.service import chunk_service, search_service
from medatlas.search.type.search import SearchFilters
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GenerationParameters
from tests.db.processing_helpers import queue_parse
from tests.db.search_helpers import run_worker

FIELD_OF = {
    "conditions": "condition_text",
    "observations": "name",
    "medications": "substance",
    "procedures": "procedure_text",
    "events": "event_text",
}


def _prepare(db: Database, store: BlobStore, noise: int):  # type: ignore[no-untyped-def]
    parameters = GenerationParameters(4, 3, 4, noise, "evaluation")
    generated = generate(parameters)
    batch_service.generate_batch(db, store, get_actor(), parameters, max_bytes=1024 * 1024)
    documents = document_service.list_documents(
        db, limit=50, cursor=None, subject_id=None, subject_state=None, purpose="evaluation"
    ).items
    stage = extract_stage.make_stage(KeyOracle(generated.dataset), model=ORACLE_MODEL)
    for document in documents:
        queue_parse(db, document)
        run_worker(db, store)
        extraction_service.start_extract(
            db, document.id, document.latest_version.id, provider="oracle", model=ORACLE_MODEL
        )
        assert worker_service.run_next(db, {"extract": stage}) is True
        chunk_service.start_chunk(db, document.id, document.latest_version.id)
        run_worker(db, store)
    return generated, documents


@pytest.mark.parametrize("noise", [0, 3])
def test_every_statement_the_key_lists_is_found_by_its_own_words(
    db: Database, store: BlobStore, noise: int
) -> None:
    generated, documents = _prepare(db, store, noise)
    by_file = {g.file_name: g for g in generated.documents}
    checked = 0
    for document in documents:
        name = document.latest_version.original_filename
        assert name is not None
        assert document.subject_id is not None
        for item in golden_eval.keyed_items(by_file[name].golden):
            where = f"{name}: {item.words!r}"
            found = search_service.search_subject(
                db,
                document.subject_id,
                f'"{item.words}"',
                filters=SearchFilters(),
                limit=100,
            )
            # the passage that states it: this document, this segment, the words marked in it
            passages = [
                p
                for p in found.passages.items
                if p.document.document_id == document.id and p.segment_path == item.segment_path
            ]
            assert passages, where
            passage = passages[0]
            assert passage.highlights, where
            assert passage.end_offset > item.start, where
            assert passage.start_offset < item.end, where
            # the fact that records it: this document, the words in the field of its kind
            field = FIELD_OF[item.kind]
            facts = [
                h
                for h in found.facts.items
                if h.document.document_id == document.id
                and any(m.field == field for m in h.matched_fields)
            ]
            assert facts, where
            assert all(h.entry.fact.subject_id == document.subject_id for h in found.facts.items)
            checked += 1
    assert checked > 40  # the batch is not trivially small


def test_what_is_found_in_one_generated_subject_is_not_found_in_another(
    db: Database, store: BlobStore
) -> None:
    _, documents = _prepare(db, store, 0)
    subjects = sorted({d.subject_id for d in documents if d.subject_id is not None})
    assert len(subjects) == 3
    own = {s: {d.id for d in documents if d.subject_id == s} for s in subjects}
    for subject in subjects:
        found = search_service.search_subject(
            db, subject, "patient or note or results", filters=SearchFilters(), limit=100
        )
        assert found.passages.total > 0
        assert {p.document.document_id for p in found.passages.items} <= own[subject]
        assert {h.document.document_id for h in found.facts.items} <= own[subject]
