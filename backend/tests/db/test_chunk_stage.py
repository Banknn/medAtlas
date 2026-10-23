"""Chunking a version through the real services: queue it, run the worker, read the chunks."""

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.search.service import chunk_service
from medatlas.search.type.chunking import CHUNK_COMPONENT, CHUNK_VERSION, MAX_CHUNK_CHARS
from tests.db.processing_helpers import queue_parse, runs_of, upload
from tests.db.search_helpers import chunk_texts, chunked_document, make_subject, run_worker

NOTE = b"# Visit\n\nChest pain on exertion.\n\nNo fever. Blood pressure 148/92 mmHg."


# --- asking for chunks --------------------------------------------------------------------------


def test_a_chunk_run_is_queued_for_the_latest_parse(db: Database, store: BlobStore) -> None:
    document = upload(db, store, NOTE, subject_id=make_subject(db))
    parse = queue_parse(db, document)
    run_worker(db, store)
    started = chunk_service.start_chunk(db, document.id, document.latest_version.id)
    assert started.created is True
    run = started.run
    assert (run.stage, run.status, run.attempt) == ("chunk", "queued", 1)
    assert (run.component_name, run.component_version) == (CHUNK_COMPONENT, CHUNK_VERSION)
    assert run.parent_run_id == parse.id
    assert (run.provider, run.model, run.prompt_version_id) == (None, None, None)


def test_a_version_with_no_subject_is_not_chunked(db: Database, store: BlobStore) -> None:
    document = upload(db, store, NOTE)  # no subject
    queue_parse(db, document)
    run_worker(db, store)
    with pytest.raises(AppError) as error:
        chunk_service.start_chunk(db, document.id, document.latest_version.id)
    assert (error.value.code, error.value.status_code) == ("subject_required", 409)
    assert [r.stage for r in runs_of(db, document.latest_version.id)] == ["parse"]


def test_a_version_that_is_not_parsed_is_not_chunked(db: Database, store: BlobStore) -> None:
    document = upload(db, store, NOTE, subject_id=make_subject(db))
    with pytest.raises(AppError) as error:
        chunk_service.start_chunk(db, document.id, document.latest_version.id)
    assert (error.value.code, error.value.status_code) == ("parse_required", 409)
    assert runs_of(db, document.latest_version.id) == []


def test_an_unknown_document_or_version_is_not_found(db: Database, store: BlobStore) -> None:
    from uuid import uuid4

    document = upload(db, store, NOTE, subject_id=make_subject(db))
    with pytest.raises(AppError) as error:
        chunk_service.start_chunk(db, uuid4(), document.latest_version.id)
    assert error.value.code == "document_not_found"
    with pytest.raises(AppError) as error:
        chunk_service.start_chunk(db, document.id, uuid4())
    assert error.value.code == "document_version_not_found"


def test_asking_again_gives_the_same_run_and_queues_nothing(db: Database, store: BlobStore) -> None:
    document = upload(db, store, NOTE, subject_id=make_subject(db))
    queue_parse(db, document)
    run_worker(db, store)
    first = chunk_service.start_chunk(db, document.id, document.latest_version.id)
    again = chunk_service.start_chunk(db, document.id, document.latest_version.id)
    assert (again.created, again.run.id) == (False, first.run.id)
    run_worker(db, store)
    done = chunk_service.start_chunk(db, document.id, document.latest_version.id)
    assert (done.created, done.run.id, done.run.status) == (False, first.run.id, "succeeded")
    assert len([r for r in runs_of(db, document.latest_version.id) if r.stage == "chunk"]) == 1


# --- the chunks ---------------------------------------------------------------------------------


def test_the_worker_makes_one_chunk_for_each_short_segment(db: Database, store: BlobStore) -> None:
    document, run = chunked_document(db, store, make_subject(db), NOTE)
    assert run_service.get_run(db, run.id).status == "succeeded"
    assert chunk_texts(db, document.latest_version.id) == [
        "# Visit",  # a .txt file has paragraphs only, so the heading is text like any other
        "Chest pain on exertion.",
        "No fever. Blood pressure 148/92 mmHg.",
    ]


def test_every_chunk_is_its_segments_text_at_its_offsets(db: Database, store: BlobStore) -> None:
    document, _ = chunked_document(db, store, make_subject(db), NOTE)
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT c.text, c.start_offset, c.end_offset, s.text AS segment_text, s.path,
                   c.parse_run_id, s.parse_run_id AS segment_parse
            FROM text_chunk AS c JOIN segment AS s ON s.id = c.segment_id
            WHERE c.document_version_id = %s
            """,
            (document.latest_version.id,),
        ).fetchall()
    assert len(rows) == 3
    for row in rows:
        assert row["segment_text"][row["start_offset"] : row["end_offset"]] == row["text"]
        assert row["parse_run_id"] == row["segment_parse"]


def test_a_long_paragraph_is_split_and_nothing_is_lost(db: Database, store: BlobStore) -> None:
    sentence = "The note records chest pain on exertion. "
    paragraph = (sentence * 120).strip()  # about 4,900 characters, one paragraph
    document, _ = chunked_document(db, store, make_subject(db), paragraph.encode())
    pieces = chunk_texts(db, document.latest_version.id)
    assert len(pieces) == 3
    assert all(0 < len(piece) <= MAX_CHUNK_CHARS for piece in pieces)
    assert "".join(pieces).split() == paragraph.split()  # every word, in order, exactly once


def test_chunks_are_made_from_the_parse_the_run_read(db: Database, store: BlobStore) -> None:
    document, run = chunked_document(db, store, make_subject(db), NOTE)
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT DISTINCT processing_run_id, parse_run_id FROM text_chunk"
            " WHERE document_version_id = %s",
            (document.latest_version.id,),
        ).fetchall()
    assert rows == [{"processing_run_id": run.id, "parse_run_id": run.parent_run_id}]


def test_a_document_with_only_blank_lines_makes_no_chunks_and_still_succeeds(
    db: Database, store: BlobStore
) -> None:
    document, run = chunked_document(db, store, make_subject(db), b"\n\n   \n")
    assert run_service.get_run(db, run.id).status == "succeeded"
    assert chunk_texts(db, document.latest_version.id) == []


# --- what makes a run fail ----------------------------------------------------------------------


def _queue_chunk_directly(db: Database, document, parse_id, **columns) -> None:  # type: ignore[no-untyped-def]
    values = {"component_name": CHUNK_COMPONENT, "component_version": CHUNK_VERSION, **columns}
    with db.transaction() as conn:
        run_service.enqueue(
            conn,
            stage="chunk",
            document_version_id=document.latest_version.id,
            parent_run_id=parse_id,
            **values,
        )


def test_a_run_for_a_chunker_the_code_does_not_have_fails_and_writes_nothing(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store, NOTE, subject_id=make_subject(db))
    parse = queue_parse(db, document)
    run_worker(db, store)
    _queue_chunk_directly(db, document, parse.id, component_version="0")
    run_worker(db, store)
    runs = [r for r in runs_of(db, document.latest_version.id) if r.stage == "chunk"]
    assert [(r.status, r.error_code) for r in runs] == [("failed", "component_unavailable")]
    assert chunk_texts(db, document.latest_version.id) == []


def test_a_run_for_a_document_that_has_no_subject_fails_and_writes_nothing(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store, NOTE)  # never assigned
    parse = queue_parse(db, document)
    run_worker(db, store)
    _queue_chunk_directly(db, document, parse.id)  # queued directly: start_chunk would refuse
    run_worker(db, store)
    runs = [r for r in runs_of(db, document.latest_version.id) if r.stage == "chunk"]
    assert [(r.status, r.error_code) for r in runs] == [("failed", "source_unavailable")]
    assert chunk_texts(db, document.latest_version.id) == []


# --- reassignment (DATA-MODEL 3.2a: the obligation chunks add) ----------------------------------


def test_a_chunked_document_can_no_longer_be_reassigned(db: Database, store: BlobStore) -> None:
    first = make_subject(db, "SYN-A")
    second = make_subject(db, "SYN-B")
    document, _ = chunked_document(db, store, first, NOTE)
    with pytest.raises(AppError) as error:
        assignment_service.create_assignment(
            db, get_actor(), document.id, action="reassign", subject_id=second, reason="Wrong"
        )
    assert (error.value.code, error.value.status_code) == ("document_has_chunks", 409)
    assert "Wrong" not in error.value.title
    unchanged = chunk_texts(db, document.latest_version.id)
    assert unchanged, "the chunks are still there and still the first subject's"


def test_a_document_that_is_parsed_and_asked_to_be_chunked_can_still_be_reassigned(
    db: Database, store: BlobStore
) -> None:
    first = make_subject(db, "SYN-A")
    second = make_subject(db, "SYN-B")
    document = upload(db, store, NOTE, subject_id=first)
    queue_parse(db, document)
    run_worker(db, store)
    chunk_service.start_chunk(db, document.id, document.latest_version.id)  # queued, not run
    reassigned = assignment_service.create_assignment(
        db, get_actor(), document.id, action="reassign", subject_id=second, reason="Wrong"
    )
    assert reassigned.subject_id == second
    # the queued run now chunks the document for its new subject
    run_worker(db, store)
    assert chunk_texts(db, document.latest_version.id)


def test_a_failed_chunk_run_does_not_block_reassignment(db: Database, store: BlobStore) -> None:
    first = make_subject(db, "SYN-A")
    second = make_subject(db, "SYN-B")
    document = upload(db, store, NOTE, subject_id=first)
    parse = queue_parse(db, document)
    run_worker(db, store)
    _queue_chunk_directly(db, document, parse.id, component_version="0")
    run_worker(db, store)  # fails: no such chunker
    reassigned = assignment_service.create_assignment(
        db, get_actor(), document.id, action="reassign", subject_id=second, reason="Wrong"
    )
    assert reassigned.subject_id == second
