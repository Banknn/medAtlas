"""Concurrent requests on one document must not corrupt version numbering or ownership."""

import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service, document_service, ingestion_service
from medatlas.document.type.document import Document, UploadedFile
from medatlas.platform.actor import Actor, get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.subject.service import subject_service

THREADS = 4
LIMIT = 10_000


@pytest.fixture
def db(writable_database_url: str) -> Iterator[Database]:
    database = Database(writable_database_url, max_size=THREADS + 2)
    database.open()
    yield database
    database.close()


@pytest.fixture
def store(tmp_path: Path) -> BlobStore:
    return BlobStore(tmp_path / "storage")


def _upload(content: bytes) -> UploadedFile:
    return UploadedFile(filename="note.txt", content_type="text/plain", data=content)


def _new_document(db: Database, store: BlobStore, actor: Actor) -> Document:
    return ingestion_service.ingest_new_document(
        db, store, actor, upload=_upload(b"first"), max_bytes=LIMIT, document_type="note"
    )


def _run_together[T](work: Callable[[int], T]) -> list[T]:
    """Run `work` on several threads released at the same moment, to provoke a race."""
    barrier = threading.Barrier(THREADS)

    def start(index: int) -> T:
        barrier.wait()
        return work(index)

    with ThreadPoolExecutor(THREADS) as pool:
        return list(pool.map(start, range(THREADS)))


def test_the_same_bytes_uploaded_at_once_become_exactly_one_version(
    db: Database, store: BlobStore
) -> None:
    actor = get_actor()
    document = _new_document(db, store, actor)

    results = _run_together(
        lambda _: ingestion_service.add_version(
            db, store, actor, document.id, upload=_upload(b"second"), max_bytes=LIMIT
        )
    )

    assert sum(result.created for result in results) == 1
    assert len({result.version.id for result in results}) == 1
    versions = document_service.list_versions(db, document.id)
    assert [v.version_number for v in versions] == [1, 2]


def test_different_bytes_uploaded_at_once_get_distinct_consecutive_numbers(
    db: Database, store: BlobStore
) -> None:
    actor = get_actor()
    document = _new_document(db, store, actor)

    per_thread = 8  # many uploads per thread, so the threads keep colliding

    def upload_many(index: int) -> list[bool]:
        return [
            ingestion_service.add_version(
                db,
                store,
                actor,
                document.id,
                upload=_upload(f"bytes {index}-{n}".encode()),
                max_bytes=LIMIT,
            ).created
            for n in range(per_thread)
        ]

    created = [flag for flags in _run_together(upload_many) for flag in flags]

    assert all(created)
    versions = document_service.list_versions(db, document.id)
    assert [v.version_number for v in versions] == list(range(1, THREADS * per_thread + 2))


def test_two_people_assigning_one_document_at_once_cannot_both_succeed(
    db: Database, store: BlobStore
) -> None:
    actor = get_actor()
    document = _new_document(db, store, actor)
    subjects = [
        subject_service.create_subject(db, display_label=f"SYN-{i}") for i in range(THREADS)
    ]

    def attempt(index: int) -> str | AppError:
        try:
            assignment_service.create_assignment(
                db, actor, document.id, action="assign", subject_id=subjects[index].id, reason=None
            )
        except AppError as error:
            return error
        return "assigned"

    outcomes: list[Any] = _run_together(attempt)

    assert outcomes.count("assigned") == 1
    refusals = [o for o in outcomes if isinstance(o, AppError)]
    assert len(refusals) == THREADS - 1
    assert {r.code for r in refusals} == {"document_already_assigned"}
    assert len(document_service.list_assignments(db, document.id)) == 1
