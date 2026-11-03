"""The embedding contract: what any embedding provider must do, run against the fake embedder.

A future real adapter joins this file by adding a factory to `FACTORIES`. Normal CI never calls a
live model, so only the fake is here (ADR-0014 amendment, item 7: no replay embedder).
"""

import math
import re
from collections.abc import Callable

import pytest

from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingProvider, EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import MODEL_ID_PATTERN, ProviderFailure

Factory = Callable[[], EmbeddingProvider]

FACTORIES: dict[str, Factory] = {"fake": FakeEmbedder}

# The pattern of `processing_run.provider` (migration 0010): the name is recorded on the run.
PROVIDER_NAME_PATTERN = r"[a-z][a-z0-9_.-]{0,49}"

TEXTS = ("fever", "chest   pain", "caf\u00e9", "\u0e44\u0e02\u0e49", "\U0001f600")


@pytest.fixture(params=sorted(FACTORIES))
def provider(request: pytest.FixtureRequest) -> EmbeddingProvider:
    return FACTORIES[request.param]()


def embed(provider: EmbeddingProvider, *texts: str) -> Embeddings:
    result = provider.embed(EmbeddingRequest(texts=texts))
    assert not isinstance(result, ProviderFailure)
    return result


def test_a_provider_has_a_name_a_model_and_says_whether_it_is_test_only(
    provider: EmbeddingProvider,
) -> None:
    assert re.fullmatch(PROVIDER_NAME_PATTERN, provider.name)
    assert re.fullmatch(MODEL_ID_PATTERN, provider.model)
    assert isinstance(provider.test_only, bool)


def test_an_embedding_provider_is_not_a_generation_provider(provider: EmbeddingProvider) -> None:
    # Embedding is asked of its own protocol, not of `Provider` (ADR-0014 amendment, item 1).
    assert not hasattr(provider, "generate_structured")
    assert not hasattr(provider, "capabilities")


def test_there_is_one_vector_per_text_in_the_order_asked(provider: EmbeddingProvider) -> None:
    result = embed(provider, *TEXTS)
    assert len(result.vectors) == len(TEXTS)
    for text, vector in zip(TEXTS, result.vectors, strict=True):
        assert vector == embed(provider, text).vectors[0]
    assert embed(provider, *reversed(TEXTS)).vectors == tuple(reversed(result.vectors))


def test_the_reply_names_the_model_and_the_dimension_of_its_vectors(
    provider: EmbeddingProvider,
) -> None:
    result = embed(provider, *TEXTS)
    assert result.model == provider.model
    assert result.dimension >= 1
    assert all(len(vector) == result.dimension for vector in result.vectors)


def test_every_element_is_a_finite_number(provider: EmbeddingProvider) -> None:
    result = embed(provider, *TEXTS)
    assert all(math.isfinite(element) for vector in result.vectors for element in vector)


def test_no_texts_give_no_vectors(provider: EmbeddingProvider) -> None:
    assert embed(provider).vectors == ()


def test_the_same_request_gets_the_same_answer_every_time(provider: EmbeddingProvider) -> None:
    first = embed(provider, *TEXTS)
    assert [embed(provider, *TEXTS) for _ in range(3)] == [first] * 3


def test_a_text_gets_the_same_vector_whatever_it_is_batched_with(
    provider: EmbeddingProvider,
) -> None:
    alone = embed(provider, "fever").vectors[0]
    assert embed(provider, "fever", "edema").vectors[0] == alone
    assert embed(provider, "edema", "fever").vectors[1] == alone
    assert embed(provider, "fever", "fever").vectors == (alone, alone)
