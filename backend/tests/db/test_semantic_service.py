"""Search by meaning, service level, on a real database (ADR-0025 D5 to D10; planning record 6.28).

What must hold: the best passages come first by a similarity that can be recomputed from the stored
vectors; every passage in scope has a similarity, so `total` is the number of embedded passages and
equals `coverage.embedded`; a passage that no embedding covers is counted and never returned; the
steps of D9 refuse in their order, and the embedder is never called by a request that an earlier
step refused, and never inside a transaction; the read is one snapshot; a stored vector that cannot
be compared fails the request.
"""

import math
from datetime import date
from typing import Any
from uuid import UUID, uuid4

import pytest

from medatlas.ai.client.fake_embedder import MODEL as FAKE_MODEL
from medatlas.ai.client.fake_embedder import PROVIDER_NAME, FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import ProviderFailure
from medatlas.document.client.blob_store import BlobStore
from medatlas.platform import db as db_module
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.search.repo import semantic_search_repo
from medatlas.search.service import semantic_service
from medatlas.search.service.semantic_rank import StoredVectorError
from medatlas.search.type.search import SearchFilters
from tests.db.helpers import new_subject
from tests.db.search_helpers import chunk_texts, chunked_document, embed_document, make_subject
from tests.db.semantic_helpers import add_version, embed_in_another_session

FAKE = FakeEmbedder()
NOTE = (
    b"# Visit\n\nEdema of both ankles.\n\nBlood pressure is normal today.\n\n"
    b"The patient walks daily in the park."
)


class Spy:
    """An embedder that remembers every call, and whether a transaction was open at the time."""

    name = PROVIDER_NAME
    model = FAKE_MODEL
    test_only = True

    def __init__(self, reply: Any = None) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.open_transactions: list[int] = []
        self._reply = reply

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        self.calls.append(request.texts)
        self.open_transactions.append(db_module._open_transactions.get())
        return self._reply(request) if self._reply else FAKE.embed(request)


def vector_of(text: str) -> tuple[float, ...]:
    reply = FAKE.embed(EmbeddingRequest(texts=(text,)))
    assert isinstance(reply, Embeddings)
    return reply.vectors[0]


def similarity(a: str, b: str) -> float:
    first, second = vector_of(a), vector_of(b)
    dot = math.fsum(x * y for x, y in zip(first, second, strict=True))
    norms = math.sqrt(math.fsum(x * x for x in first)) * math.sqrt(math.fsum(y * y for y in second))
    return round(dot / norms, 6)


def search(
    db: Database,
    subject_id: UUID,
    phrase: str,
    embedder: Any = FAKE,
    limit: int = 20,
    filters: SearchFilters | None = None,
) -> semantic_service.SemanticResults:
    return semantic_service.search_subject_by_meaning(
        db, subject_id, phrase, filters=filters or SearchFilters(), limit=limit, embedder=embedder
    )


@pytest.fixture
def prepared(db: Database, store: BlobStore) -> tuple[UUID, Any]:
    subject = make_subject(db)
    document, _ = chunked_document(db, store, subject, NOTE)
    embed_document(db, store, document)
    return subject, document


# --- what comes back ------------------------------------------------------------------------


def test_the_closest_passage_comes_first_with_a_similarity_that_can_be_recomputed(
    db: Database, prepared: tuple[UUID, Any]
) -> None:
    subject, document = prepared
    found = search(db, subject, "oedema of both ankles")
    texts = chunk_texts(db, document.latest_version.id)
    assert found.passages.items[0].text == "Edema of both ankles."
    assert {hit.text for hit in found.passages.items} == set(texts)
    scores = [hit.score for hit in found.passages.items]
    assert scores == sorted(scores, reverse=True)
    for hit in found.passages.items:
        assert hit.score == similarity("oedema of both ankles", hit.text)
        assert hit.highlights == ()
        assert hit.matched_terms == ()


def test_total_is_the_number_of_embedded_passages_and_equals_the_coverage(
    db: Database, prepared: tuple[UUID, Any]
) -> None:
    subject, document = prepared
    found = search(db, subject, "ankles", limit=2)
    embedded = len(chunk_texts(db, document.latest_version.id))
    assert len(found.passages.items) == 2
    assert found.passages.total == embedded > 2
    assert (found.coverage.embedded, found.coverage.not_embedded) == (embedded, 0)


def test_a_hit_says_where_it_is_and_its_text_is_the_segments_text_at_the_offsets(
    db: Database, prepared: tuple[UUID, Any]
) -> None:
    subject, document = prepared
    found = search(db, subject, "park")
    with db.transaction() as conn:
        for hit in found.passages.items:
            row = conn.execute(
                "SELECT text FROM segment WHERE id = %s", (hit.segment_id,)
            ).fetchone()
            assert row is not None
            assert row["text"][hit.start_offset : hit.end_offset] == hit.text
            assert hit.document.version_id == document.latest_version.id
            assert hit.document.version_number == 1


def test_a_passage_that_is_not_embedded_is_counted_and_never_returned(
    db: Database, store: BlobStore, prepared: tuple[UUID, Any]
) -> None:
    subject, _ = prepared
    other, _ = chunked_document(
        db, store, subject, b"Unembedded note.\n\nNothing here has a vector yet.", filename="b.txt"
    )
    found = search(db, subject, "vector")
    unembedded = set(chunk_texts(db, other.latest_version.id))
    assert found.coverage.not_embedded == len(unembedded) > 0
    assert unembedded.isdisjoint({hit.text for hit in found.passages.items})
    assert found.passages.total == found.coverage.embedded


def test_another_subjects_passages_are_never_searched(
    db: Database, store: BlobStore, prepared: tuple[UUID, Any]
) -> None:
    subject, _ = prepared
    stranger = make_subject(db, "SYN-OTHER")
    other, _ = chunked_document(db, store, stranger, b"Edema of both ankles.", filename="o.txt")
    embed_document(db, store, other)
    mine = search(db, subject, "edema")
    theirs = search(db, stranger, "edema")
    assert {hit.chunk_id for hit in mine.passages.items}.isdisjoint(
        {hit.chunk_id for hit in theirs.passages.items}
    )
    assert theirs.passages.total == 1


def test_a_subject_with_nothing_embedded_gets_an_empty_answer_with_its_coverage(
    db: Database, store: BlobStore
) -> None:
    subject = make_subject(db)
    document, _ = chunked_document(db, store, subject, NOTE)
    found = search(db, subject, "ankles")
    assert (found.passages.items, found.passages.total) == ([], 0)
    assert (found.coverage.embedded, found.coverage.not_embedded) == (
        0,
        len(chunk_texts(db, document.latest_version.id)),
    )


def test_the_filters_narrow_the_search_by_meaning(db: Database, store: BlobStore) -> None:
    subject = make_subject(db)
    note, _ = chunked_document(db, store, subject, b"Edema of both ankles.", filename="n.txt")
    embed_document(db, store, note)
    found = search(db, subject, "edema", filters=SearchFilters(document_types=("lab_report",)))
    assert (found.passages.total, found.coverage.embedded, found.coverage.not_embedded) == (0, 0, 0)


# --- the order of the steps (D9) ---------------------------------------------------------------


def test_an_operator_is_refused_before_the_database_the_subject_and_the_embedder() -> None:
    unreachable = Database("postgresql://medatlas@127.0.0.1:1/none")  # never opened
    spy = Spy()
    for phrase in ('"chest pain"', "fever or cough", "-fever"):
        with pytest.raises(AppError) as error:
            search(unreachable, uuid4(), phrase, spy)
        assert (error.value.code, error.value.status_code) == ("operators_not_supported", 422)
    assert spy.calls == []


def test_the_phrase_and_the_date_range_are_checked_before_the_operator_rule() -> None:
    unreachable = Database("postgresql://medatlas@127.0.0.1:1/none")
    with pytest.raises(AppError) as empty:
        search(unreachable, uuid4(), "   ")
    assert empty.value.code == "invalid_query"
    inverted = SearchFilters(date_from=date(2024, 5, 1), date_to=date(2024, 1, 1))
    with pytest.raises(AppError) as reversed_range:
        search(unreachable, uuid4(), '"fever"', filters=inverted)
    assert reversed_range.value.code == "invalid_date_range"


def test_an_unknown_subject_is_not_found_and_the_embedder_is_not_asked(db: Database) -> None:
    spy = Spy()
    with pytest.raises(AppError) as error:
        search(db, uuid4(), "fever", spy)
    assert (error.value.code, error.value.status_code) == ("subject_not_found", 404)
    assert spy.calls == []


def test_a_phrase_with_no_word_is_refused_before_the_embedder(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
    spy = Spy()
    for phrase in ("!!!", "..."):
        with pytest.raises(AppError) as error:
            search(db, subject, phrase, spy)
        assert (error.value.code, error.value.status_code) == ("invalid_query", 422)
    assert spy.calls == []


def test_the_embedder_is_called_once_and_outside_every_transaction(
    db: Database, prepared: tuple[UUID, Any]
) -> None:
    subject, _ = prepared
    spy = Spy()
    search(db, subject, "ankles", spy)
    assert spy.calls == [("ankles",)]
    assert spy.open_transactions == [0]


def test_a_phrase_whose_vector_is_zero_is_refused_after_one_call(
    db: Database, prepared: tuple[UUID, Any]
) -> None:
    subject, _ = prepared
    spy = Spy()
    with pytest.raises(AppError) as error:
        search(db, subject, "l6", spy)  # two characters that cancel in every bucket of the fake
    assert (error.value.code, error.value.status_code) == ("phrase_not_embeddable", 422)
    assert spy.calls == [("l6",)]


def test_an_embedder_that_fails_or_answers_badly_is_503(
    db: Database, prepared: tuple[UUID, Any]
) -> None:
    subject, _ = prepared
    outside_the_band = Spy(
        lambda request: Embeddings(
            vectors=tuple((1e101,) + (0.0,) * 255 for _ in request.texts),
            model=FAKE_MODEL,
            dimension=256,
        )
    )
    failing = Spy(lambda request: ProviderFailure("unavailable"))
    wrong_model = Spy(
        lambda request: Embeddings(
            vectors=tuple((1.0,) * 256 for _ in request.texts), model="other@1", dimension=256
        )
    )
    for embedder in (failing, outside_the_band, wrong_model):
        with pytest.raises(AppError) as error:
            search(db, subject, "ankles", embedder)
        assert (error.value.code, error.value.status_code) == ("embedder_unavailable", 503)


# --- the read is one snapshot (D8, P-17 = M2) ----------------------------------------------------


def test_the_scan_the_coverage_and_the_facts_read_one_snapshot(
    db: Database,
    store: BlobStore,
    prepared: tuple[UUID, Any],
    writable_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject, _ = prepared
    waiting, _ = chunked_document(db, store, subject, b"Not embedded yet.", filename="w.txt")
    with db.transaction() as conn:
        run = conn.execute(
            "SELECT id FROM processing_run WHERE document_version_id = %s AND stage = 'chunk'",
            (waiting.latest_version.id,),
        ).fetchone()
        chunk = conn.execute(
            "SELECT id FROM text_chunk WHERE document_version_id = %s", (waiting.latest_version.id,)
        ).fetchone()
    assert run is not None
    assert chunk is not None
    real = semantic_search_repo.coverage

    def coverage_after_a_commit(*args: Any, **kwargs: Any) -> Any:
        # Another session embeds the waiting chunk after the scan finished and before the coverage
        # is counted. One snapshot must not see it; the default level would.
        embed_in_another_session(
            writable_database_url,
            waiting.latest_version.id,
            run["id"],
            chunk["id"],
            vector=[1.0] + [0.0] * 255,  # the length of the fake's vectors
        )
        return real(*args, **kwargs)

    monkeypatch.setattr(semantic_search_repo, "coverage", coverage_after_a_commit)
    found = search(db, subject, "ankles")
    assert found.passages.total == found.coverage.embedded
    assert found.coverage.not_embedded == 1  # the waiting chunk, as the snapshot saw it
    monkeypatch.undo()
    assert search(db, subject, "ankles").coverage.not_embedded == 0  # a new request sees it


# --- a stored vector that cannot be compared fails the request ---------------------------------


def test_a_stored_vector_of_another_length_fails_the_whole_request(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        add_version(conn, subject, texts=("fine",), vectors=([1.0] * 256,))
        bad = add_version(conn, subject, texts=("short",), vectors=([1.0, 2.0, 3.0],))
    with pytest.raises(StoredVectorError) as error:
        search(db, subject, "fine")
    assert (error.value.check, error.value.chunk_id) == ("dimension", bad.chunk_ids[0])


def test_a_stored_vector_outside_the_norm_band_fails_the_whole_request(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        add_version(conn, subject, texts=("fine",), vectors=([1.0] * 256,))
        bad = add_version(conn, subject, texts=("tiny",), vectors=([1e-200] + [0.0] * 255,))
    with pytest.raises(StoredVectorError) as error:
        search(db, subject, "fine")
    assert (error.value.check, error.value.chunk_id) == ("norm", bad.chunk_ids[0])
