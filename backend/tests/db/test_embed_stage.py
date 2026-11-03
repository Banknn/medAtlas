"""Embedding a version through the real services: queue it, run the worker, read the embeddings.

These tests need a database (the worker, the locks, the constraints of migration 0020). The
embedder is the deterministic fake, or a stand-in that fails in the way a test needs.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from medatlas.ai.client.fake_embedder import DIMENSION, MODEL, PROVIDER_NAME, FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingProvider, EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import ProviderFailure
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database, assert_no_transaction_open
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import ProcessingRun
from medatlas.search.service import embed_stage
from medatlas.search.type.embedding import EMBED_COMPONENT, EMBED_VERSION
from tests.db.helpers import (
    new_chunk,
    new_chunk_run,
    new_document,
    new_embed_run,
    new_run,
    new_segment,
    new_version,
)
from tests.db.processing_helpers import queue_parse, runs_of, upload
from tests.db.search_helpers import chunk_texts, chunked_document, make_subject, run_worker

NOTE = b"# Visit\n\nChest pain on exertion.\n\nNo fever. Blood pressure 148/92 mmHg."
FAKE = FakeEmbedder()


class OtherModel:
    """The fake's vectors under another model identifier: a new model, as D2 words it."""

    name = PROVIDER_NAME
    model = "fake-char-pattern@2"
    test_only = True

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        reply = FAKE.embed(request)
        return Embeddings(vectors=reply.vectors, model=self.model, dimension=reply.dimension)


class FailsFrom:
    """The fake, until its `n`th call, and then a failure of the call (for ever)."""

    name = PROVIDER_NAME
    model = MODEL
    test_only = True

    def __init__(self, n: int) -> None:
        self.n = n
        self.calls = 0

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        self.calls += 1
        if self.calls >= self.n:
            return ProviderFailure("unavailable")
        return FAKE.embed(request)


class OutsideTransactions:
    """The fake, but it refuses to answer if a transaction is open in this thread."""

    name = PROVIDER_NAME
    model = MODEL
    test_only = True

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        assert_no_transaction_open("an embedding call in a test")
        self.calls += 1
        return FAKE.embed(request)


def start(db: Database, document: Any, embedder: EmbeddingProvider = FAKE) -> Any:
    return embed_stage.start_embed(db, document.id, document.latest_version.id, embedder)


def embeddings_of(db: Database, version_id: UUID) -> list[dict[str, Any]]:
    with db.transaction() as conn:
        return conn.execute(
            """
            SELECT e.*, c.text FROM embedding AS e
            JOIN text_chunk AS c ON c.id = e.text_chunk_id
            JOIN segment AS s ON s.id = c.segment_id
            WHERE c.document_version_id = %s ORDER BY e.model, s.ordinal, c.start_offset, e.id
            """,
            (version_id,),
        ).fetchall()


def embed_runs(db: Database, version_id: UUID) -> list[ProcessingRun]:
    return [r for r in runs_of(db, version_id) if r.stage == "embed"]


def count(db: Database, table: str) -> int:
    with db.transaction() as conn:
        row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608  (constant)
    assert row is not None
    return int(row["n"])


def many_paragraphs(n: int = 70) -> bytes:
    return "\n\n".join(f"Synthetic paragraph {k} about chest pain." for k in range(n)).encode()


# --- asking for embeddings ----------------------------------------------------------------------


def test_an_embed_run_is_queued_for_the_latest_chunk_run(db: Database, store: BlobStore) -> None:
    document, chunk_run = chunked_document(db, store, make_subject(db), NOTE)
    started = start(db, document)
    assert started.created is True
    run = started.run
    assert (run.stage, run.status, run.attempt) == ("embed", "queued", 1)
    assert (run.component_name, run.component_version) == (EMBED_COMPONENT, EMBED_VERSION)
    assert run.parent_run_id == chunk_run.id
    assert (run.provider, run.model, run.prompt_version_id) == (PROVIDER_NAME, MODEL, None)


def test_a_version_with_no_subject_is_not_embedded(db: Database, store: BlobStore) -> None:
    document = upload(db, store, NOTE)  # never assigned
    queue_parse(db, document)
    run_worker(db, store)
    with pytest.raises(AppError) as error:
        start(db, document)
    assert (error.value.code, error.value.status_code) == ("subject_required", 409)
    assert embed_runs(db, document.latest_version.id) == []


def test_a_version_that_is_not_chunked_is_not_embedded(db: Database, store: BlobStore) -> None:
    document = upload(db, store, NOTE, subject_id=make_subject(db))
    queue_parse(db, document)
    run_worker(db, store)  # parsed, not chunked
    with pytest.raises(AppError) as error:
        start(db, document)
    assert (error.value.code, error.value.status_code) == ("chunk_required", 409)
    assert embed_runs(db, document.latest_version.id) == []


def test_an_unknown_document_or_version_is_not_found(db: Database, store: BlobStore) -> None:
    document, _ = chunked_document(db, store, make_subject(db), NOTE)
    with pytest.raises(AppError) as error:
        embed_stage.start_embed(db, uuid4(), document.latest_version.id, FAKE)
    assert error.value.code == "document_not_found"
    with pytest.raises(AppError) as error:
        embed_stage.start_embed(db, document.id, uuid4(), FAKE)
    assert error.value.code == "document_version_not_found"


# --- the work -------------------------------------------------------------------------------------


def test_the_worker_stores_one_embedding_for_each_chunk(db: Database, store: BlobStore) -> None:
    document, chunk_run = chunked_document(db, store, make_subject(db), NOTE)
    version = document.latest_version.id
    started = start(db, document)
    run_worker(db, store)

    [run] = embed_runs(db, version)
    assert (run.id, run.status, run.error_code) == (started.run.id, "succeeded", None)
    assert run.proposals_accepted is None  # an embedding has no proposals to count
    rows = embeddings_of(db, version)
    assert [r["text"] for r in rows] == chunk_texts(db, version)
    for row in rows:
        assert (row["processing_run_id"], row["chunk_run_id"]) == (run.id, chunk_run.id)
        assert (row["run_stage"], row["model"], row["dimension"]) == ("embed", MODEL, DIMENSION)
        assert tuple(row["vector"]) == FAKE.embed(EmbeddingRequest(texts=(row["text"],))).vectors[0]


def test_asking_again_returns_the_same_run_and_a_finished_one_with_the_same_id(
    db: Database, store: BlobStore
) -> None:
    document, _ = chunked_document(db, store, make_subject(db), NOTE)
    first = start(db, document)
    assert start(db, document).run.id == first.run.id  # queued
    run_worker(db, store)
    done = start(db, document)
    assert (done.created, done.run.id, done.run.status) == (False, first.run.id, "succeeded")


def test_a_changed_component_version_is_not_new_work(db: Database, store: BlobStore) -> None:
    # ADR-0025 P-21b: a run of another component version for the same chunk run and model is
    # returned, not duplicated. (The database's index would allow a second one: it includes it.)
    document, chunk_run = chunked_document(db, store, make_subject(db), NOTE)
    with db.transaction() as conn:
        older = new_embed_run(conn, document.latest_version.id, chunk_run.id, component_version="0")
    started = start(db, document)
    assert (started.created, started.run.id) == (False, older)
    assert started.run.component_version == "0"


def test_a_run_of_a_version_the_code_does_not_have_fails_and_a_new_request_queues_a_new_one(
    db: Database, store: BlobStore
) -> None:
    document, chunk_run = chunked_document(db, store, make_subject(db), NOTE)
    version = document.latest_version.id
    with db.transaction() as conn:
        new_embed_run(conn, version, chunk_run.id, component_version="0")
    run_worker(db, store)
    [doomed] = embed_runs(db, version)
    assert (doomed.status, doomed.error_code) == ("failed", "component_unavailable")
    assert embeddings_of(db, version) == []

    fresh = start(db, document)  # a failed run does not count
    assert (fresh.created, fresh.run.component_version) == (True, EMBED_VERSION)
    run_worker(db, store)
    assert len(embeddings_of(db, version)) == len(chunk_texts(db, version))


def test_a_new_model_is_a_new_run_and_the_old_rows_stay(db: Database, store: BlobStore) -> None:
    document, _ = chunked_document(db, store, make_subject(db), NOTE)
    version = document.latest_version.id
    start(db, document)
    run_worker(db, store)
    before = embeddings_of(db, version)

    other = OtherModel()
    second = start(db, document, other)
    assert second.created is True
    run_worker(db, store, other)
    rows = embeddings_of(db, version)
    assert sorted({r["model"] for r in rows}) == ["fake-char-pattern@1", "fake-char-pattern@2"]
    assert [r for r in rows if r["model"] == MODEL] == before  # the old rows are untouched
    assert len(rows) == 2 * len(before)


def test_a_newer_chunk_run_is_embedded_beside_the_embeddings_of_the_old_one(
    db: Database, store: BlobStore
) -> None:
    document, old_chunk_run = chunked_document(db, store, make_subject(db), NOTE)
    version = document.latest_version.id
    start(db, document)
    run_worker(db, store)
    old_rows = embeddings_of(db, version)

    later = datetime.now(UTC) + timedelta(days=1)  # so that it is the latest successful chunk run
    with db.transaction() as conn:
        parse = old_chunk_run.parent_run_id
        assert parse is not None
        newer = new_chunk_run(
            conn, version, parse, status="succeeded", component_version="2", finished_at=later
        )
        segment = conn.execute(
            "SELECT id, text FROM segment WHERE parse_run_id = %s ORDER BY ordinal LIMIT 1",
            (parse,),
        ).fetchone()
        assert segment is not None
        new_chunk(conn, newer, version, parse, segment["id"], text=segment["text"])
    again = start(db, document)
    assert (again.created, again.run.parent_run_id) == (True, newer)
    run_worker(db, store)
    rows = embeddings_of(db, version)
    assert [r for r in rows if r["chunk_run_id"] == old_chunk_run.id] == old_rows
    assert len([r for r in rows if r["chunk_run_id"] == newer]) == 1


# --- failures leave nothing -----------------------------------------------------------------------


def test_a_failed_call_in_a_later_batch_stores_nothing_and_is_tried_three_times(
    db: Database, store: BlobStore
) -> None:
    document, _ = chunked_document(db, store, make_subject(db), many_paragraphs(70))
    version = document.latest_version.id
    assert len(chunk_texts(db, version)) == 70  # two batches: 64 and 6
    flaky = FailsFrom(2)
    start(db, document, flaky)
    run_worker(db, store, flaky)

    runs = embed_runs(db, version)
    assert [(r.attempt, r.status, r.error_code) for r in runs] == [
        (1, "failed", "provider_unavailable"),
        (2, "failed", "provider_unavailable"),
        (3, "failed", "provider_unavailable"),
    ]
    assert runs[1].retry_of_run_id == runs[0].id  # the worker's retry copies parent and model
    assert (runs[1].parent_run_id, runs[1].model) == (runs[0].parent_run_id, runs[0].model)
    assert runs[1].prompt_version_id is None
    assert embeddings_of(db, version) == []  # the first batch's vectors were not kept


def test_a_chunk_whose_signs_cancel_fails_the_run_and_nothing_is_stored(
    db: Database, store: BlobStore
) -> None:
    # "l6" gives the all-zero vector under fake-char-pattern@1 (ADR-0025 CD-3, fail closed).
    document, _ = chunked_document(db, store, make_subject(db), b"l6")
    version = document.latest_version.id
    assert chunk_texts(db, version) == ["l6"]
    start(db, document)
    run_worker(db, store)

    runs = embed_runs(db, version)
    assert [(r.attempt, r.status, r.error_code) for r in runs] == [
        (1, "failed", "model_output_invalid"),
        (2, "failed", "model_output_invalid"),
        (3, "failed", "model_output_invalid"),
    ]
    assert embeddings_of(db, version) == []
    assert start(db, document).created is True  # a failed run does not count


def test_a_document_that_has_no_subject_when_the_run_starts_fails_and_stores_nothing(
    db: Database, store: BlobStore
) -> None:
    with db.transaction() as conn:
        document = new_document(conn)  # never assigned
        version = new_version(conn, document, content=b"x")
        parse = new_run(conn, version, status="succeeded")
        segment = new_segment(conn, version, parse, text="Chest pain.")
        chunk_run = new_chunk_run(conn, version, parse, status="succeeded")
        new_chunk(conn, chunk_run, version, parse, segment, text="Chest pain.")
        run_service.enqueue_once_per_parent_and_model(  # queued directly: start_embed would refuse
            conn,
            stage="embed",
            document_version_id=version,
            component_name=EMBED_COMPONENT,
            component_version=EMBED_VERSION,
            parent_run_id=chunk_run,
            provider=PROVIDER_NAME,
            model=MODEL,
        )
    run_worker(db, store)
    [run] = embed_runs(db, version)
    assert (run.status, run.error_code) == ("failed", "source_unavailable")
    assert embeddings_of(db, version) == []


# --- a chunk run with no chunks -------------------------------------------------------------------


def test_a_chunk_run_with_no_chunks_gives_a_succeeded_embed_run_with_no_rows(
    db: Database, store: BlobStore
) -> None:
    # ADR-0025 P-21a. The embedder is never called.
    subject = make_subject(db)
    silent = OutsideTransactions()
    with db.transaction() as conn:
        document = new_document(conn, subject_id=subject)
        version = new_version(conn, document, content=b" ")
        parse = new_run(conn, version, status="succeeded")
        new_chunk_run(conn, version, parse, status="succeeded")
    started = embed_stage.start_embed(db, document, version, silent)
    run_worker(db, store, silent)
    [run] = embed_runs(db, version)
    assert (run.id, run.status) == (started.run.id, "succeeded")
    assert embeddings_of(db, version) == []
    assert silent.calls == 0


# --- what the stage must never do -----------------------------------------------------------------


def test_the_embedder_is_never_called_inside_a_transaction(db: Database, store: BlobStore) -> None:
    document, _ = chunked_document(db, store, make_subject(db), many_paragraphs(70))
    watcher = OutsideTransactions()
    start(db, document, watcher)
    run_worker(db, store, watcher)
    [run] = embed_runs(db, document.latest_version.id)
    assert run.status == "succeeded", run.error_code  # an open transaction would be internal_error
    assert watcher.calls == 2  # 70 chunks: batches of 64 and 6


def test_embedding_leaves_no_ai_invocation(db: Database, store: BlobStore) -> None:
    document, _ = chunked_document(db, store, make_subject(db), NOTE)
    before = {t: count(db, t) for t in ("ai_invocation", "ai_invocation_payload")}
    start(db, document)
    run_worker(db, store)
    assert {t: count(db, t) for t in before} == before


# --- reassignment (DATA-MODEL 3.2a, ADR-0025 D12) -----------------------------------------------


def test_an_embedded_document_can_no_longer_be_reassigned_and_that_reason_comes_first(
    db: Database, store: BlobStore
) -> None:
    first = make_subject(db, "SYN-A")
    second = make_subject(db, "SYN-B")
    document, _ = chunked_document(db, store, first, NOTE)

    def reassign() -> AppError:
        with pytest.raises(AppError) as error:
            assignment_service.create_assignment(
                db, get_actor(), document.id, action="reassign", subject_id=second, reason="Wrong"
            )
        return error.value

    assert reassign().code == "document_has_chunks"  # chunked, not embedded
    start(db, document)
    assert reassign().code == "document_has_chunks"  # a queued embed run does not block
    run_worker(db, store)
    refused = reassign()
    assert (refused.code, refused.status_code) == ("document_has_embeddings", 409)
    assert "Wrong" not in refused.title


def test_an_embed_run_with_no_rows_still_blocks_reassignment(
    db: Database, store: BlobStore
) -> None:
    first = make_subject(db, "SYN-A")
    second = make_subject(db, "SYN-B")
    with db.transaction() as conn:
        document = new_document(conn, subject_id=first)
        version = new_version(conn, document, content=b" ")
        parse = new_run(conn, version, status="succeeded")
        chunk_run = new_chunk_run(conn, version, parse, status="succeeded")
        new_embed_run(conn, version, chunk_run, status="succeeded")  # succeeded, no rows
    with pytest.raises(AppError) as error:
        assignment_service.create_assignment(
            db, get_actor(), document, action="reassign", subject_id=second, reason="Wrong"
        )
    assert error.value.code == "document_has_embeddings"
