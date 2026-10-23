"""Evaluation subjects are kept out of the lists a person works from, and nothing else (ADR-0023).

The purpose only decides what a list contains. Asking for one subject, one document, one fact, or
one batch by its id is never filtered, and the integrity checks read everything.
"""

import ast
import hashlib
import re
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service, document_service, ingestion_service
from medatlas.document.type.document import UploadedFile
from medatlas.extraction.service import extract_stage, extraction_service
from medatlas.extraction.service.oracle_model import ORACLE_MODEL, KeyOracle
from medatlas.fact.service import fact_service
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import worker_service
from medatlas.subject.service import subject_service
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GeneratedSet, GenerationParameters
from medatlas.terminology.service import mapping_service
from tests.db.normalize_helpers import (
    answering,
    load_terminology,
    queue_normalization,
    run_normalize,
)
from tests.db.processing_helpers import parse_handlers, queue_parse, upload

MAX_BYTES = 1024 * 1024
PACKAGE = Path(__file__).resolve().parents[2] / "src" / "medatlas"


def _make_batch(db: Database, store: BlobStore, purpose: str) -> GeneratedSet:
    parameters = GenerationParameters(11, 2, 3, 0, purpose)  # type: ignore[arg-type]
    batch_service.generate_batch(db, store, get_actor(), parameters, max_bytes=MAX_BYTES)
    return generate(parameters)


def _extract_everything(db: Database, store: BlobStore, generated: GeneratedSet) -> None:
    """Parse and extract every document of the batch the set was made for (by its purpose)."""
    purpose = generated.parameters.purpose
    for document in document_service.list_documents(
        db, limit=50, cursor=None, subject_id=None, subject_state=None, purpose=purpose
    ).items:
        queue_parse(db, document)
        assert worker_service.run_next(db, parse_handlers(store)) is True
        extraction_service.start_extract(
            db, document.id, document.latest_version.id, provider="oracle", model=ORACLE_MODEL
        )
        stage = extract_stage.make_stage(KeyOracle(generated.dataset), model=ORACLE_MODEL)
        assert worker_service.run_next(db, {"extract": stage}) is True


def _review(db: Database, purpose: str) -> int:
    return len(
        fact_service.list_for_review(
            db, state="unverified", fact_type=None, purpose=purpose, limit=200, cursor=None
        ).items
    )


def _documents(db: Database, purpose: str, **filters: object) -> list[str]:
    page = document_service.list_documents(
        db,
        limit=100,
        cursor=None,
        subject_id=filters.get("subject_id"),  # type: ignore[arg-type]
        subject_state=None,
        purpose=purpose,
    )
    return [d.latest_version.original_filename or "" for d in page.items]


# --- the four lists ---------------------------------------------------------------------------


def test_subjects_of_an_evaluation_batch_are_kept_out_of_the_default_list(
    db: Database, store: BlobStore
) -> None:
    subject_service.create_subject(db, display_label="SYN-RESEARCH")
    _make_batch(db, store, "evaluation")

    default = subject_service.list_subjects(db, 50, None).items
    assert [s.display_label for s in default] == ["SYN-RESEARCH"]
    evaluation = subject_service.list_subjects(db, 50, None, purpose="evaluation").items
    assert len(evaluation) == 2
    assert all(s.purpose == "evaluation" for s in evaluation)
    assert len(subject_service.list_subjects(db, 50, None, purpose="all").items) == 3


def test_a_batch_lists_its_own_subjects_whatever_their_purpose(
    db: Database, store: BlobStore
) -> None:
    _make_batch(db, store, "evaluation")
    batch_id = subject_service.list_subjects(db, 1, None, purpose="all").items[0].synthetic_batch_id
    assert batch_id is not None
    assert len(subject_service.list_subjects(db, 50, None, synthetic_batch_id=batch_id).items) == 2


def test_one_subject_is_always_readable_by_its_id(db: Database, store: BlobStore) -> None:
    _make_batch(db, store, "evaluation")
    one = subject_service.list_subjects(db, 1, None, purpose="evaluation").items[0]
    assert subject_service.get_subject(db, one.id).purpose == "evaluation"


def test_documents_of_evaluation_subjects_are_kept_out_of_the_default_list(
    db: Database, store: BlobStore
) -> None:
    subject = subject_service.create_subject(db, display_label="SYN-RESEARCH")
    upload(
        db, store, b"SYNTHETIC. A research note.", filename="research.txt", subject_id=subject.id
    )
    upload(db, store, b"SYNTHETIC. An unassigned note.", filename="unassigned.txt")
    generated = _make_batch(db, store, "evaluation")

    assert sorted(_documents(db, "research")) == ["research.txt", "unassigned.txt"]
    assert sorted(_documents(db, "evaluation")) == sorted(d.file_name for d in generated.documents)
    assert len(_documents(db, "all")) == 2 + len(generated.documents)


def test_naming_a_subject_lists_its_documents_whatever_its_purpose(
    db: Database, store: BlobStore
) -> None:
    generated = _make_batch(db, store, "evaluation")
    one = subject_service.list_subjects(db, 1, None, purpose="evaluation").items[0]
    names = _documents(db, "research", subject_id=one.id)
    assert names
    assert set(names) <= {d.file_name for d in generated.documents}


def test_facts_and_mappings_of_evaluation_subjects_are_kept_out_of_the_review_queues(
    db: Database, store: BlobStore
) -> None:
    generated = _make_batch(db, store, "evaluation")
    _extract_everything(db, store, generated)
    expected = sum(
        len(group)
        for d in generated.documents
        for group in (
            d.golden.expected,
            d.golden.expected_observations,
            d.golden.expected_medications,
            d.golden.expected_procedures,
            d.golden.expected_events,
        )
    )
    assert expected > 0

    assert _review(db, "research") == 0
    assert _review(db, "evaluation") == expected
    assert _review(db, "all") == expected

    # one fact is still readable by its id, with the document it is from
    first = fact_service.list_for_review(
        db, state="unverified", fact_type=None, purpose="evaluation", limit=1, cursor=None
    ).items[0]
    assert fact_service.get_for_review(db, first.fact.id).fact.id == first.fact.id

    load_terminology(db)
    for document in document_service.list_documents(
        db, limit=50, cursor=None, subject_id=None, subject_state=None, purpose="evaluation"
    ).items:
        queue_normalization(db, document, model=ORACLE_MODEL)
        run_normalize(db, answering({}), model=ORACLE_MODEL)
    mappings_default = mapping_service.list_for_review(
        db, state="unverified", field=None, purpose="research", limit=200, cursor=None
    ).items
    mappings_evaluation = mapping_service.list_for_review(
        db, state="unverified", field=None, purpose="evaluation", limit=200, cursor=None
    ).items
    assert mappings_default == []
    assert mappings_evaluation


def test_research_facts_stay_in_the_default_queue_beside_an_evaluation_batch(
    db: Database, store: BlobStore
) -> None:
    generated = _make_batch(db, store, "evaluation")
    _extract_everything(db, store, generated)
    research = _make_batch(db, store, "research")  # same seed and shape, the other purpose
    _extract_everything(db, store, research)
    assert _review(db, "research") > 0
    assert _review(db, "research") == _review(db, "evaluation")
    assert _review(db, "all") == _review(db, "research") + _review(db, "evaluation")


# --- documents stay with the subject their batch made --------------------------------------------


def test_a_document_cannot_be_uploaded_to_an_evaluation_subject(
    db: Database, store: BlobStore
) -> None:
    _make_batch(db, store, "evaluation")
    one = subject_service.list_subjects(db, 1, None, purpose="evaluation").items[0]
    with pytest.raises(AppError) as raised:
        ingestion_service.ingest_new_document(
            db,
            store,
            get_actor(),
            upload=UploadedFile(filename="x.txt", content_type=None, data=b"SYNTHETIC. Text."),
            max_bytes=MAX_BYTES,
            document_type="note",
            subject_id=one.id,
        )
    assert (raised.value.code, raised.value.status_code) == ("evaluation_subject", 409)


def test_an_unassigned_document_cannot_be_given_to_an_evaluation_subject(
    db: Database, store: BlobStore
) -> None:
    _make_batch(db, store, "evaluation")
    one = subject_service.list_subjects(db, 1, None, purpose="evaluation").items[0]
    loose = upload(db, store, b"SYNTHETIC. An unassigned note.", filename="loose.txt")
    with pytest.raises(AppError) as raised:
        assignment_service.create_assignment(
            db, get_actor(), loose.id, action="assign", subject_id=one.id, reason=None
        )
    assert raised.value.code == "evaluation_subject"


def test_a_document_of_an_evaluation_subject_cannot_be_moved_away(
    db: Database, store: BlobStore
) -> None:
    _make_batch(db, store, "evaluation")
    other = subject_service.create_subject(db, display_label="SYN-OTHER")
    generated_document = document_service.list_documents(
        db, limit=1, cursor=None, subject_id=None, subject_state=None, purpose="evaluation"
    ).items[0]
    with pytest.raises(AppError) as raised:
        assignment_service.create_assignment(
            db,
            get_actor(),
            generated_document.id,
            action="reassign",
            subject_id=other.id,
            reason="a reason",
        )
    assert raised.value.code == "evaluation_subject"


# --- a document of an evaluation subject never gets another version -------------------------


def _add_version(db: Database, store: BlobStore, document_id: UUID, data: bytes) -> Any:
    return ingestion_service.add_version(
        db,
        store,
        get_actor(),
        document_id,
        upload=UploadedFile(filename="newer.txt", content_type=None, data=data),
        max_bytes=MAX_BYTES,
    )


def test_a_document_of_an_evaluation_subject_never_gets_another_version(
    db: Database, store: BlobStore
) -> None:
    generated = _make_batch(db, store, "evaluation")
    document = document_service.list_documents(
        db, limit=1, cursor=None, subject_id=None, subject_state=None, purpose="evaluation"
    ).items[0]
    first = document.latest_version
    original = next(d for d in generated.documents if d.file_name == first.original_filename).data

    # new bytes, and bytes the document already has: both are refused, with nothing written
    for data in (b"SYNTHETIC. A later text.", original):
        with pytest.raises(AppError) as raised:
            _add_version(db, store, document.id, data)
        assert (raised.value.code, raised.value.status_code) == (
            "evaluation_document_immutable",
            409,
        )

    after = document_service.get_document(db, document.id)
    assert after.version_count == 1
    assert after.latest_version.id == first.id
    assert after.latest_version.content_hash == hashlib.sha256(original).hexdigest()
    assert store.read(first.storage_ref, first.content_hash) == original


def test_a_document_of_a_research_subject_still_gets_new_versions(
    db: Database, store: BlobStore
) -> None:
    """The rule is for evaluation subjects only; every other document behaves as it did."""
    subject = subject_service.create_subject(db, display_label="SYN-RESEARCH")
    document = upload(db, store, b"SYNTHETIC. First.", filename="a.txt", subject_id=subject.id)
    created = _add_version(db, store, document.id, b"SYNTHETIC. Second.")
    assert created.created is True
    assert created.version.version_number == 2
    again = _add_version(db, store, document.id, b"SYNTHETIC. Second.")  # same bytes: idempotent
    assert again.created is False
    loose = upload(db, store, b"SYNTHETIC. Unassigned.", filename="loose.txt")
    assert _add_version(db, store, loose.id, b"SYNTHETIC. More.").created is True
    assert document_service.get_document(db, document.id).version_count == 2


def test_a_batch_of_the_research_purpose_makes_documents_that_can_get_versions(
    db: Database, store: BlobStore
) -> None:
    _make_batch(db, store, "research")
    document = document_service.list_documents(
        db, limit=1, cursor=None, subject_id=None, subject_state=None, purpose="research"
    ).items[0]
    assert _add_version(db, store, document.id, b"SYNTHETIC. A later text.").created is True


def test_the_refusal_holds_while_the_generator_is_still_loading_its_first_versions(
    db: Database, store: BlobStore
) -> None:
    """Making a batch writes the first version of every document (the guard does not stand in its
    way), and the same documents are refused a second one as soon as they exist."""
    generated = _make_batch(db, store, "evaluation")
    documents = document_service.list_documents(
        db, limit=100, cursor=None, subject_id=None, subject_state=None, purpose="evaluation"
    ).items
    assert len(documents) == len(generated.documents)
    assert all(d.version_count == 1 for d in documents)
    for document in documents:
        with pytest.raises(AppError):
            _add_version(db, store, document.id, b"SYNTHETIC. Another.")
    assert all(document_service.get_document(db, d.id).version_count == 1 for d in documents)


# --- no ground truth where a pipeline can reach it ------------------------------------------


def test_no_table_or_column_holds_an_answer_key(db: Database) -> None:
    """The key is a file (ADR-0023, D1): no table stores expected output, and none of the tables a
    pipeline reads has a column that could point to one."""
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT table_name, column_name FROM information_schema.columns
            WHERE table_schema = 'public'
              AND (column_name ~* '(expected|golden|answer|ground_truth)'
                   OR table_name ~* '(expected|golden|answer|ground_truth)')
            """
        ).fetchall()
    assert rows == []


def test_the_synthetic_batch_is_not_referenced_by_any_table_a_pipeline_writes(
    db: Database,
) -> None:
    """Only subjects and documents point at a batch; facts, spans, runs, and calls do not."""
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT tc.table_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.constraint_column_usage ccu USING (constraint_name)
            WHERE tc.constraint_type = 'FOREIGN KEY' AND ccu.table_name = 'synthetic_batch'
            """
        ).fetchall()
    assert {row["table_name"] for row in rows} == {"subject", "document"}


_KEY_READERS = {
    "extraction/service/golden_eval.py",
    "extraction/service/oracle_model.py",
    "extraction/service/mapping_eval.py",
    "extraction/type/golden.py",
    "extraction/type/mapping_golden.py",
}


def test_nothing_a_pipeline_runs_reads_a_golden_file_or_the_oracle() -> None:
    """The key is read by the evaluation (and the command that calls it) and by nothing else: no
    module of the pipeline imports the readers, and none names an evaluation fixtures file."""
    readers = {"golden_eval", "oracle_model", "mapping_eval", "golden", "mapping_golden"}
    violations = []
    for path in sorted(PACKAGE.rglob("*.py")):
        relative = str(path.relative_to(PACKAGE))
        if (
            relative in _KEY_READERS
            or relative in {"__main__.py"}
            or relative.startswith(("synthetic/", "evaluation/"))
        ):
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
                if any(name.rsplit(".", 1)[-1] in readers for name in names) and (
                    "extraction.service" in node.module or "extraction.type" in node.module
                ):
                    violations.append(f"{relative} imports {node.module}")
        if re.search(
            r'/ "evaluation"|evaluation/[\w-]+\.json|golden-v|synthetic-seed', path.read_text()
        ):
            violations.append(f"{relative} names an evaluation fixtures file")
    assert not violations, violations
