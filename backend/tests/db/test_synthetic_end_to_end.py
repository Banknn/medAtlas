"""Generated documents flow through the real stages: stored, parsed (M3), extracted (M5), checked.

The "model" is the key oracle, a perfect reader of the generator's own answer key. So what this
shows is that the generator, the parser, the validation and resolution layers, the fact storage,
and the scoring agree with one another, document by document, at every level of noise. It says
nothing about how well any model reads these documents (docs/EVALUATION.md).
"""

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service
from medatlas.document.type.document import Document
from medatlas.extraction.service import extract_stage, extraction_service, golden_eval
from medatlas.extraction.service.oracle_model import ORACLE_MODEL, KeyOracle
from medatlas.extraction.type.golden import GoldenFile
from medatlas.fact.service import fact_service
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.processing.service import worker_service
from medatlas.provenance.service import integrity_service
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GeneratedSet, GenerationParameters
from tests.db.processing_helpers import parse_handlers, queue_parse

MAX_BYTES = 1024 * 1024


def _load(db: Database, store: BlobStore, noise: int) -> tuple[GeneratedSet, list[Document]]:
    parameters = GenerationParameters(4, 3, 4, noise, "evaluation")
    generated = generate(parameters)
    batch_service.generate_batch(db, store, get_actor(), parameters, max_bytes=MAX_BYTES)
    documents = document_service.list_documents(
        db, limit=50, cursor=None, subject_id=None, subject_state=None, purpose="evaluation"
    ).items
    assert len(documents) == len(generated.documents)
    return generated, sorted(documents, key=lambda d: d.latest_version.original_filename or "")


def _run_the_stages(db: Database, store: BlobStore, golden: GoldenFile) -> None:
    for document in sorted(
        document_service.list_documents(
            db, limit=50, cursor=None, subject_id=None, subject_state=None, purpose="all"
        ).items,
        key=lambda d: d.created_at,
    ):
        queue_parse(db, document)
        assert worker_service.run_next(db, parse_handlers(store)) is True
        extraction_service.start_extract(
            db, document.id, document.latest_version.id, provider="oracle", model=ORACLE_MODEL
        )
        stage = extract_stage.make_stage(KeyOracle(golden), model=ORACLE_MODEL)
        assert worker_service.run_next(db, {"extract": stage}) is True


@pytest.mark.parametrize("noise", [0, 3])
def test_generated_documents_become_the_facts_their_key_lists(
    db: Database, store: BlobStore, noise: int
) -> None:
    generated, documents = _load(db, store, noise)
    _run_the_stages(db, store, generated.dataset)

    expected = {
        d.file_name: sum(
            len(group)
            for group in (
                d.golden.expected,
                d.golden.expected_observations,
                d.golden.expected_medications,
                d.golden.expected_procedures,
                d.golden.expected_events,
            )
        )
        for d in generated.documents
    }
    for document in documents:
        page = fact_service.list_facts_for_version(
            db, document.id, document.latest_version.id, limit=200, cursor=None
        )
        name = document.latest_version.original_filename
        assert name is not None
        assert len(page.items) == expected[name], name
        for fact in page.items:
            assert fact.origin == "ai_extracted"
            assert fact.verification_state == "unverified"


@pytest.mark.parametrize("noise", [0, 1, 2, 3])
def test_a_perfect_reader_of_the_key_scores_perfectly_through_the_pipeline(
    db: Database, noise: int
) -> None:
    """The score is `golden_eval.evaluate`, the function `make eval-extraction` runs."""
    generated = generate(GenerationParameters(9, 4, 5, noise, "evaluation"))
    report = golden_eval.evaluate(db, KeyOracle(generated.dataset), generated.dataset)

    assert report.unusable == 0
    assert report.retried == 0
    assert report.rejection_totals == {}
    assert report.quote_found_rate == 1.0
    assert report.fabricated_citation_rate == 0.0
    for kind in ("conditions", "observations", "medications", "procedures", "events"):
        totals = report.totals(kind)
        assert totals.expected > 0, kind
        assert totals.accepted == totals.expected == totals.matched, kind
        assert totals.precision == totals.recall == 1.0, kind
        assert totals.assertion_accuracy == 1.0, kind
        assert totals.content_accuracy == 1.0, kind
        if kind != "conditions":
            assert totals.time_accuracy == 1.0, kind
        assert totals.forbidden_accepted == 0, kind


def test_the_records_the_stages_wrote_for_generated_documents_pass_every_integrity_check(
    db: Database, store: BlobStore
) -> None:
    generated, _ = _load(db, store, 3)
    _run_the_stages(db, store, generated.dataset)
    report = integrity_service.run_checks(db)
    assert report.status == "passed", [c.code for c in report.checks if c.status != "passed"]
    examined = {c.code: c.examined for c in report.checks}
    assert examined["quote.span_text"] > 0
    assert examined["completeness.fact_producer"] > 0
