"""Asking an embedder for vectors in batches and checking each reply (ADR-0014 item 5, ADR-0025 D3).

No database: the embedder is a stand-in that gives the replies a test scripts, so every way a call
or a reply can go wrong is reached. What the stage makes of the failures is the run's error code
(ADR-0014 amendment, item 4), which is all that is stored.
"""

import logging
from collections.abc import Callable
from contextvars import ContextVar
from uuid import uuid4

import pytest

from medatlas.ai.client.fake_embedder import DIMENSION, MODEL, FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import ProviderFailure, ProviderFailureCode
from medatlas.platform import db as db_module
from medatlas.processing.type.run import StageError
from medatlas.search.service.embed_stage import embed_texts, failure_to_stage_error
from medatlas.search.type.embedding import EMBED_BATCH_SIZE

Responder = Callable[[EmbeddingRequest], Embeddings | ProviderFailure]


class Scripted:
    """An embedder that answers each request by calling `respond`, and remembers the requests."""

    name = "scripted-embedder"
    model = "scripted@1"
    test_only = True

    def __init__(self, respond: Responder | None = None) -> None:
        self._respond = respond or self.good
        self.requests: list[EmbeddingRequest] = []

    def good(self, request: EmbeddingRequest) -> Embeddings:
        vectors = tuple((float(len(text) + 1), 1.0) for text in request.texts)
        return Embeddings(vectors=vectors, model=self.model, dimension=2)

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        self.requests.append(request)
        return self._respond(request)


def run(
    embedder: Scripted,
    texts: list[str],
    *,
    batch_size: int = EMBED_BATCH_SIZE,
    events: list[str] | None = None,
) -> list[tuple[float, ...]]:
    def heartbeat() -> None:
        if events is not None:
            events.append(f"heartbeat after {len(embedder.requests)} request(s)")

    return embed_texts(
        texts,
        embedder,
        model=embedder.model,
        heartbeat=heartbeat,
        run_id=uuid4(),
        batch_size=batch_size,
    )


# --- batches --------------------------------------------------------------------------------------


def test_the_vectors_come_back_in_the_order_of_the_texts() -> None:
    embedder = Scripted()
    vectors = run(embedder, ["a", "bb", "ccc", "dddd", "eeeee"], batch_size=2)
    assert [v[0] for v in vectors] == [2.0, 3.0, 4.0, 5.0, 6.0]


def test_a_batch_has_at_most_the_accepted_ceiling_of_texts() -> None:
    assert EMBED_BATCH_SIZE == 64  # P-07, accepted 2026-11-02
    embedder = Scripted()
    run(embedder, [f"text {n}" for n in range(130)])
    assert [len(r.texts) for r in embedder.requests] == [64, 64, 2]


def test_the_heartbeat_is_called_before_each_batch() -> None:
    embedder = Scripted()
    events: list[str] = []
    run(embedder, ["a", "b", "c", "d", "e"], batch_size=2, events=events)
    assert events == [
        "heartbeat after 0 request(s)",
        "heartbeat after 1 request(s)",
        "heartbeat after 2 request(s)",
    ]


def test_no_texts_make_no_call_and_no_heartbeat() -> None:
    embedder = Scripted()
    events: list[str] = []
    assert run(embedder, [], events=events) == []
    assert embedder.requests == []
    assert events == []


def test_a_text_gets_the_same_vector_whatever_batch_it_travels_in() -> None:
    fake = FakeEmbedder()
    texts = [f"synthetic note {n}" for n in range(9)]
    whole = embed_texts(texts, fake, model=MODEL, heartbeat=lambda: None, run_id=uuid4())
    pieces = embed_texts(
        texts, fake, model=MODEL, heartbeat=lambda: None, run_id=uuid4(), batch_size=2
    )
    assert whole == pieces
    assert all(len(v) == DIMENSION for v in whole)


# --- a call that failed ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "error_code", "retryable"),
    [
        ("no_recorded_response", "no_recorded_response", False),
        ("unauthorized", "provider_unavailable", False),
        ("rejected_request", "provider_unavailable", False),
        ("unavailable", "provider_unavailable", True),
        ("timeout", "provider_unavailable", True),
        ("rate_limited", "provider_unavailable", True),
    ],
)
def test_a_failed_call_becomes_the_runs_error_code_as_extraction_does(
    code: ProviderFailureCode, error_code: str, retryable: bool
) -> None:
    error = failure_to_stage_error(ProviderFailure(code))
    assert (error.code, error.retryable) == (error_code, retryable)
    assert str(error) == error.code  # nothing but the code is stored


def test_a_failure_in_a_later_batch_keeps_nothing_of_the_earlier_ones() -> None:
    calls = {"n": 0}

    def respond(request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        calls["n"] += 1
        if calls["n"] == 2:
            return ProviderFailure("unavailable")
        return embedder.good(request)

    embedder = Scripted(respond)
    with pytest.raises(StageError) as error:
        run(embedder, ["a", "b", "c", "d"], batch_size=2)
    assert (error.value.code, error.value.retryable) == ("provider_unavailable", True)
    assert len(embedder.requests) == 2  # it stopped at the failure


def test_an_adapter_that_raises_is_not_caught_here() -> None:
    # The worker records it as `internal_error` without its message (ADR-0014 amendment, item 4).
    def respond(_: EmbeddingRequest) -> Embeddings | ProviderFailure:
        raise RuntimeError("the adapter broke")

    with pytest.raises(RuntimeError):
        run(Scripted(respond), ["a"])


# --- a reply that fails an accepted check ---------------------------------------------------------


def bad_reply(**changes: object) -> Responder:
    def respond(request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        good = Scripted().good(request)
        fields: dict[str, object] = {
            "vectors": good.vectors,
            "model": "scripted@1",
            "dimension": good.dimension,
            **changes,
        }
        return Embeddings(**fields)  # type: ignore[arg-type]

    return respond


@pytest.mark.parametrize(
    "changes",
    [
        {"vectors": ((1.0, 1.0),)},  # (a) too few vectors for two texts
        {"model": "another@1"},  # (b)
        {"dimension": 3},  # (c)
        {"vectors": ((1.0, float("nan")), (1.0, 1.0))},  # (d)
        {"vectors": ((0.0, 0.0), (1.0, 1.0))},  # (e)
        {"vectors": ((1e-101, 0.0), (1.0, 1.0))},  # (f) the norm is below the band (P-14)
        {"vectors": ((1.0, 1.0), (1e101, 0.0))},  # (f) the norm is above the band
    ],
    ids=["count", "model", "dimension", "element", "zero vector", "norm low", "norm high"],
)
def test_a_reply_that_fails_an_accepted_check_fails_the_run_and_can_be_tried_again(
    changes: dict[str, object], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    with pytest.raises(StageError) as error:
        run(Scripted(bad_reply(**changes)), ["secret text one", "secret text two"])
    assert (error.value.code, error.value.retryable) == ("model_output_invalid", True)
    assert str(error.value) == "model_output_invalid"
    # the log names the check, and carries no text and no vector
    logged = " ".join(f"{r.getMessage()} {getattr(r, 'fields', {})}" for r in caplog.records)
    assert "check" in logged
    assert "secret" not in logged


def test_a_second_batch_with_another_dimension_than_the_first_fails() -> None:
    calls = {"n": 0}

    def respond(request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        calls["n"] += 1
        width = 2 if calls["n"] == 1 else 3
        vectors = tuple((1.0,) * width for _ in request.texts)
        return Embeddings(vectors=vectors, model="scripted@1", dimension=width)

    with pytest.raises(StageError) as error:
        run(Scripted(respond), ["a", "b", "c", "d"], batch_size=2)
    assert error.value.code == "model_output_invalid"


# --- never inside a transaction -------------------------------------------------------------------


def test_nothing_is_sent_to_the_embedder_while_a_transaction_is_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Database.transaction() counts the transactions it has open in this variable; here one is.
    monkeypatch.setattr(db_module, "_open_transactions", ContextVar("open_transactions", default=1))
    embedder = Scripted()
    with pytest.raises(db_module.TransactionOpenError):
        run(embedder, ["a"])
    assert embedder.requests == []
