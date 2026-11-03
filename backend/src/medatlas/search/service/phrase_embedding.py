"""Embedding the search phrase (ADR-0025 D9 step 6 and D10; ADR-0014 amendment, item 4).

The phrase is embedded as `clean_query` left it, before any database transaction, by the embedder
that embedded the chunks, and is then dropped: it is never stored, never logged, and never repeated
in an error. A reply is untrusted and is checked as every reply is.

What a failure means in a search (ADR-0014 amendment, item 4, accepted 2026-11-02): a failed call is
`503 embedder_unavailable` (P-13b); a vector that is all zero (check (e)) is the one check that
depends on the phrase, `422 phrase_not_embeddable` (P-13f); **a reply that fails any other
accepted check, the norm band (f) included, is `503 embedder_unavailable`.** A retry could not help
the first of these two refusals and might help the others.
"""

import logging

from medatlas.ai.service.embedding_check import check_reply
from medatlas.ai.type.embedding import EmbeddingProvider, EmbeddingRequest
from medatlas.ai.type.provider import ProviderFailure
from medatlas.platform.db import assert_no_transaction_open
from medatlas.platform.errors import AppError

logger = logging.getLogger(__name__)


def embed_phrase(phrase: str, embedder: EmbeddingProvider) -> tuple[float, ...]:
    """The vector of the phrase, or an `AppError` that says what to tell the caller."""
    assert_no_transaction_open("an embedding call")
    request = EmbeddingRequest(texts=(phrase,))
    reply = embedder.embed(request)
    if isinstance(reply, ProviderFailure):
        # The code of the failure, never the phrase.
        logger.warning(
            "the embedder gave no answer to a search phrase", extra={"fields": {"code": reply.code}}
        )
        raise _unavailable()
    failed = check_reply(request, reply, model=embedder.model)
    if failed == "zero_vector":
        raise AppError(
            "phrase_not_embeddable",
            "This phrase cannot be searched by meaning with the test-only embedder",
            status_code=422,
        )
    if failed is not None:
        # The name of the check, never a value of the reply or the phrase.
        logger.warning(
            "an embedding of a search phrase failed a check", extra={"fields": {"check": failed}}
        )
        raise _unavailable()
    return tuple(reply.vectors[0])


def _unavailable() -> AppError:
    return AppError(
        "embedder_unavailable", "The embedder could not give a usable answer", status_code=503
    )
