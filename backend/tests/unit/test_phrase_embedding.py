"""Embedding the search phrase (ADR-0025 D9 step 6, D10; ADR-0014 amendment, item 4). No database.

A failed call is 503 `embedder_unavailable`; an all-zero vector is 422 `phrase_not_embeddable`; any
other failed check, the norm band among them, is 503. The phrase is never in an error or a log.
"""

import logging
from collections.abc import Callable
from contextvars import ContextVar

import pytest

from medatlas.ai.client.fake_embedder import DIMENSION, MODEL, FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import ProviderFailure, ProviderFailureCode
from medatlas.platform import db as db_module
from medatlas.platform.errors import AppError
from medatlas.search.service.phrase_embedding import embed_phrase

Responder = Callable[[EmbeddingRequest], Embeddings | ProviderFailure]
SECRET = "secret diagnosis phrase"


class Scripted:
    name = "scripted-embedder"
    model = "scripted@1"
    test_only = True

    def __init__(self, respond: Responder) -> None:
        self._respond = respond
        self.requests: list[EmbeddingRequest] = []

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        self.requests.append(request)
        return self._respond(request)


def answering(vectors: object = ((3.0, 4.0),), **changes: object) -> Scripted:
    def respond(_: EmbeddingRequest) -> Embeddings:
        fields: dict[str, object] = {
            "vectors": vectors,
            "model": "scripted@1",
            "dimension": 2,
            **changes,
        }
        return Embeddings(**fields)  # type: ignore[arg-type]

    return Scripted(respond)


def refused(embedder: Scripted | FakeEmbedder, phrase: str = SECRET) -> AppError:
    with pytest.raises(AppError) as error:
        embed_phrase(phrase, embedder)
    return error.value


def test_a_phrase_gets_the_vector_of_the_embedder() -> None:
    embedder = FakeEmbedder()
    vector = embed_phrase("fever", embedder)
    reply = embedder.embed(EmbeddingRequest(texts=("fever",)))
    assert not isinstance(reply, ProviderFailure)
    assert vector == reply.vectors[0]
    assert len(vector) == DIMENSION
    assert reply.model == MODEL


def test_the_embedder_is_asked_for_exactly_the_phrase_once() -> None:
    embedder = answering()
    assert embed_phrase("chest pain", embedder) == (3.0, 4.0)
    assert embedder.requests == [EmbeddingRequest(texts=("chest pain",))]


@pytest.mark.parametrize(
    "code",
    [
        "unavailable",
        "no_recorded_response",
        "timeout",
        "rate_limited",
        "unauthorized",
        "rejected_request",
    ],
)
def test_a_failed_call_is_503_embedder_unavailable(code: ProviderFailureCode) -> None:
    error = refused(Scripted(lambda _: ProviderFailure(code=code)))
    assert (error.code, error.status_code) == ("embedder_unavailable", 503)


def test_an_all_zero_vector_is_422_phrase_not_embeddable_after_one_call() -> None:
    embedder = FakeEmbedder()
    # "l6" cancels in every bucket of the fake (sheet 6.23), so the fake returns the zero vector.
    error = refused(embedder, "l6")
    assert (error.code, error.status_code) == ("phrase_not_embeddable", 422)
    scripted = answering(vectors=((0.0, 0.0),))
    error = refused(scripted)
    assert (error.code, error.status_code) == ("phrase_not_embeddable", 422)
    assert len(scripted.requests) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"vectors": ()},  # (a) count
        {"vectors": ((3.0, 4.0), (3.0, 4.0))},  # (a) count
        {"model": "another@1"},  # (b)
        {"dimension": 3},  # (c)
        {"vectors": ((3.0, float("nan")),)},  # (d)
        {"vectors": ((1e-101, 0.0),)},  # (f) the norm is below the band
        {"vectors": ((1e101, 0.0),)},  # (f) the norm is above the band
    ],
    ids=["none", "two", "model", "dimension", "element", "norm low", "norm high"],
)
def test_a_reply_that_fails_any_other_accepted_check_is_503_embedder_unavailable(
    changes: dict[str, object],
) -> None:
    error = refused(answering(**changes))
    assert (error.code, error.status_code) == ("embedder_unavailable", 503)


def test_the_phrase_is_in_no_error_and_no_log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    cases = [
        Scripted(lambda _: ProviderFailure(code="unavailable")),
        answering(vectors=((0.0, 0.0),)),
        answering(vectors=((1e101, 0.0),)),
        answering(model="another@1"),
    ]
    for embedder in cases:
        error = refused(embedder)
        shown = f"{error.code} {error.title} {error} {error.__cause__!r}"
        assert "secret" not in shown
        assert "diagnosis" not in shown
    logged = " ".join(f"{r.getMessage()} {getattr(r, 'fields', {})}" for r in caplog.records)
    assert logged  # the failures are logged, by name
    assert "secret" not in logged
    assert "diagnosis" not in logged
    assert "1e+101" not in logged


def test_the_embedder_is_not_called_inside_a_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    embedder = answering()
    monkeypatch.setattr(db_module, "_open_transactions", ContextVar("open_transactions", default=1))
    with pytest.raises(db_module.TransactionOpenError):
        embed_phrase("fever", embedder)
    assert embedder.requests == []
