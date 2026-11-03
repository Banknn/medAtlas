"""Loading a generated batch: through the ordinary services, whole subjects, repeatable."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service
from medatlas.document.service import ingestion_service as ingestion
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.subject.service import subject_service
from medatlas.synthetic.repo import synthetic_batch_repo
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GenerationParameters

MAX_BYTES = 1024 * 1024


def parameters(
    seed: int = 5,
    subjects: int = 3,
    documents: int = 4,
    noise: int = 2,
    purpose: str = "evaluation",
) -> GenerationParameters:
    return GenerationParameters(seed, subjects, documents, noise, purpose)  # type: ignore[arg-type]


def load(db: Database, store: BlobStore, p: GenerationParameters) -> Any:
    return batch_service.generate_batch(db, store, get_actor(), p, max_bytes=MAX_BYTES)


def test_a_batch_makes_its_subjects_and_documents_through_the_ordinary_services(
    db: Database, store: BlobStore
) -> None:
    p = parameters()
    generated = generate(p)
    result = load(db, store, p)

    assert result.loaded is True
    assert (result.subjects, result.documents) == (3, 12)
    summary = batch_service.get_batch(db, result.batch.id)
    assert (summary.subjects, summary.documents, summary.complete) == (3, 12, True)

    batch = summary.batch
    assert batch.source == "generated"
    assert batch.label == p.label
    assert (batch.generator, batch.generator_version, batch.seed) == ("template", 1, 5)
    assert (batch.subject_count, batch.documents_per_subject, batch.noise_level) == (3, 4, 2)
    assert batch.dataset_hash == generated.dataset_hash

    subjects = subject_service.list_subjects(db, 50, None, purpose="all").items
    assert {s.display_label for s in subjects} == {s.display_label for s in generated.subjects}
    assert all(s.is_synthetic and s.purpose == "evaluation" for s in subjects)
    assert all(s.synthetic_batch_id == batch.id for s in subjects)


def test_every_document_is_stored_exactly_as_generated_with_the_date_a_person_would_record(
    db: Database, store: BlobStore
) -> None:
    p = parameters(noise=3)
    generated = generate(p)
    load(db, store, p)
    documents = document_service.list_documents(
        db, limit=50, cursor=None, subject_id=None, subject_state=None, purpose="all"
    ).items
    by_name = {d.latest_version.original_filename: d for d in documents}
    assert len(by_name) == len(generated.documents) == 12
    for expected in generated.documents:
        stored = by_name[expected.file_name]
        version = stored.latest_version
        assert version.content_hash == hashlib.sha256(expected.data).hexdigest()
        assert stored.subject_state == "assigned"
        assert stored.synthetic_batch_id is not None
        assert stored.document_type == expected.document_type
        recorded = expected.golden.document_date
        if recorded is None:
            assert version.document_date is None
        else:
            assert version.document_date is not None
            assert version.document_date.to_text() == recorded.value
            assert version.document_date.precision == recorded.precision
        assert store.read(version.storage_ref, version.content_hash) == expected.data


def test_asking_for_a_complete_batch_again_changes_nothing(db: Database, store: BlobStore) -> None:
    p = parameters()
    first = load(db, store, p)
    again = load(db, store, p)
    assert again.loaded is False
    assert (again.subjects, again.documents) == (0, 0)
    assert again.batch.id == first.batch.id
    summary = batch_service.get_batch(db, first.batch.id)
    assert (summary.subjects, summary.documents) == (3, 12)


def test_a_load_that_stops_leaves_whole_subjects_and_asking_again_finishes_it(
    db: Database, store: BlobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = parameters()
    real = ingestion.ingest_new_document_in
    calls = {"count": 0}

    def fail_in_the_third_subject(*args: Any, **kwargs: Any) -> Any:
        calls["count"] += 1
        if calls["count"] == 10:  # the 2nd document of the third subject
            raise RuntimeError("the process stopped here")
        return real(*args, **kwargs)

    monkeypatch.setattr(ingestion, "ingest_new_document_in", fail_in_the_third_subject)
    with pytest.raises(RuntimeError):
        load(db, store, p)

    with db.transaction() as conn:
        found = synthetic_batch_repo.get_by_label(conn, p.label)
    assert found is not None
    assert (found.subjects, found.documents, found.complete) == (2, 8, False)  # no half subject

    monkeypatch.setattr(ingestion, "ingest_new_document_in", real)
    finished = load(db, store, p)
    assert finished.loaded is True
    assert (finished.subjects, finished.documents) == (1, 4)
    summary = batch_service.get_batch(db, finished.batch.id)
    assert (summary.subjects, summary.documents, summary.complete) == (3, 12, True)
    labels = [
        s.display_label for s in subject_service.list_subjects(db, 50, None, purpose="all").items
    ]
    assert len(labels) == len(set(labels)) == 3


def test_two_requests_for_one_batch_at_once_make_it_once(db: Database, store: BlobStore) -> None:
    p = parameters(subjects=4, documents=2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: load(db, store, p), range(2)))
    assert results[0].batch.id == results[1].batch.id
    summary = batch_service.get_batch(db, results[0].batch.id)
    assert (summary.subjects, summary.documents, summary.complete) == (4, 8, True)
    assert sum(r.subjects for r in results) == 4


def test_a_batch_with_the_same_parameters_under_another_label_is_a_conflict_not_an_error(
    db: Database,
) -> None:
    """The race of the test above, made certain: when two requests insert at once, PostgreSQL can
    meet the uniqueness of the parameters before that of the label. Either way the insert must
    answer `None` ("it exists") and not raise, so that the loser reads the batch the winner made."""
    p = parameters()
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO synthetic_batch
                (label, source, purpose, generator, generator_version, seed, subject_count,
                 documents_per_subject, noise_level, dataset_hash)
            VALUES ('another-label', 'generated', %s, 'template', 1, %s, %s, %s, %s, %s)
            """,
            (p.purpose, p.seed, p.subjects, p.documents_per_subject, p.noise_level, "a" * 64),
        )
        again = synthetic_batch_repo.insert_generated(
            conn, p, generator="template", generator_version=1, dataset_hash="a" * 64
        )
    assert again is None


def test_a_research_batch_makes_research_subjects(db: Database, store: BlobStore) -> None:
    load(db, store, parameters(purpose="research"))
    page = subject_service.list_subjects(db, 50, None)  # the default: research subjects
    assert len(page.items) == 3
    assert all(s.purpose == "research" for s in page.items)


def test_a_batch_whose_set_no_longer_matches_is_not_extended(
    db: Database, store: BlobStore
) -> None:
    """The generator changed under the same label: adding subjects would mix two sets."""
    p = parameters()
    with db.transaction() as conn:
        synthetic_batch_repo.insert_generated(
            conn, p, generator="template", generator_version=1, dataset_hash="f" * 64
        )
    with pytest.raises(AppError) as raised:
        load(db, store, p)
    assert raised.value.code == "dataset_changed"
    assert raised.value.status_code == 409


def test_parameters_out_of_range_are_a_422_before_anything_is_written(
    db: Database, store: BlobStore
) -> None:
    with pytest.raises(AppError) as raised:
        load(db, store, parameters(subjects=0))
    assert (raised.value.code, raised.value.status_code) == ("generation_failed", 422)
    with pytest.raises(AppError):
        batch_service.generate_batch(
            db, store, get_actor(), parameters(subjects=26), max_bytes=MAX_BYTES, max_subjects=25
        )
    with db.transaction() as conn:
        assert synthetic_batch_repo.list_page(conn, 10, None) == []


def test_a_file_too_large_to_upload_stops_the_load_before_it_starts(
    db: Database, store: BlobStore
) -> None:
    with pytest.raises(AppError) as raised:
        batch_service.generate_batch(db, store, get_actor(), parameters(), max_bytes=100)
    assert raised.value.status_code == 413
    with db.transaction() as conn:
        assert synthetic_batch_repo.list_page(conn, 10, None) == []


def test_batches_are_listed_newest_first_with_how_much_of_each_exists(
    db: Database, store: BlobStore
) -> None:
    first = load(db, store, parameters(seed=1, subjects=1, documents=1))
    second = load(db, store, parameters(seed=2, subjects=2, documents=1))
    page = batch_service.list_batches(db, 10, None)
    assert [item.batch.id for item in page.items] == [second.batch.id, first.batch.id]
    assert [(item.subjects, item.documents) for item in page.items] == [(2, 2), (1, 1)]


def test_a_subject_with_the_most_documents_loads_because_no_date_is_in_the_future(
    db: Database, store: BlobStore
) -> None:
    """Dates are drawn back from a fixed day, so the same set loads whatever today's date is."""
    result = load(db, store, parameters(seed=3, subjects=1, documents=50, noise=3))
    assert (result.subjects, result.documents) == (1, 50)
    assert batch_service.get_batch(db, result.batch.id).complete is True
