"""Search by meaning inside one subject (ADR-0025 D5 to D10; planning records 6.27 and 6.28).

The phrase is compared, by the cosine of their vectors, with every embedded passage of the subject
(there is no threshold: each one has a similarity), and the best `limit` are returned with the
facts list that keyword search gives, because facts are not retrieved by meaning (SD-17). A passage
that was found this way marks no words, since no word found it.

The order of the steps is D9's, and each step can end the request with its own error:

1. the controller's bounds (`422 validation_error`);
2. the phrase (`clean_query`: `422 invalid_query`);
3. the date range (`422 invalid_date_range`), before the subject, as keyword search does;
3a. the operator check (`422 operators_not_supported`): before the subject, before any database
    access, and before the phrase reaches the embedder;
4. the subject (`404 subject_not_found`);
5. the positive-term check, in a short transaction of its own that has closed before the embedder
   is called (`422 invalid_query`): an invalid phrase never reaches the embedder;
6. the embedding, outside any transaction (`503 embedder_unavailable`, or `422
   phrase_not_embeddable` for an all-zero vector);
7. the consistent read (P-17 = M2): one transaction that reads one snapshot, read-only, for the
   scan, the winners' fields, the coverage, and the facts.

A stored vector that fails the length or the norm check fails the request and is never skipped
(`StoredVectorError`, which becomes the generic 500: no accepted text names a code for it, and
nothing of the vector is shown). A request is answered in semantic mode or refused; it never falls
back to keyword search.
"""

import logging
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.platform.db import Connection, Database
from medatlas.search.repo import fact_search_repo, semantic_search_repo
from medatlas.search.service import operator_rule, phrase_embedding, search_service, semantic_rank
from medatlas.search.type.search import (
    FactResults,
    PassageHit,
    PassageResults,
    SearchFilters,
)
from medatlas.search.type.semantic import Coverage, RankedPassage
from medatlas.subject.service import subject_service

logger = logging.getLogger(__name__)


class SemanticResults:
    """The passages found by meaning, the facts of keyword search, and the coverage."""

    def __init__(self, passages: PassageResults, facts: FactResults, coverage: Coverage) -> None:
        self.passages = passages
        self.facts = facts
        self.coverage = coverage


def rank_scope(
    conn: Connection,
    *,
    subject_id: UUID,
    vector: Sequence[float],
    embedder: EmbeddingProvider,
    filters: SearchFilters,
) -> list[RankedPassage]:
    """Every embedded passage of the subject in scope, ordered by similarity to `vector` (D6).

    Call it inside the consistent read. A stored vector that cannot be compared fails the request
    (`StoredVectorError`); the log names the chunk and the check and nothing of the vector.
    """
    try:
        return semantic_rank.rank(
            vector,
            semantic_search_repo.scan(
                conn,
                subject_id=subject_id,
                model=embedder.model,
                document_types=filters.document_types,
                date_from=filters.date_from,
                date_to=filters.date_to,
            ),
        )
    except semantic_rank.StoredVectorError as error:
        logger.error(
            "a stored vector failed a check during a semantic scan",
            extra={"fields": {"chunk_id": str(error.chunk_id), "check": error.check}},
        )
        raise


def meaning_hit(row: dict[str, Any], score: float) -> PassageHit:
    """A passage found by meaning, from the winners' query: no word is marked, as none found it."""
    return PassageHit(
        chunk_id=row["chunk_id"],
        score=score,
        text=row["text"],
        highlights=(),
        matched_terms=(),
        segment_id=row["segment_id"],
        segment_path=row["segment_path"],
        segment_ordinal=row["segment_ordinal"],
        start_offset=row["start_offset"],
        end_offset=row["end_offset"],
        document=search_service.document_ref(row),
    )


def search_subject_by_meaning(
    db: Database,
    subject_id: UUID,
    query: str,
    *,
    filters: SearchFilters,
    limit: int,
    embedder: EmbeddingProvider,
) -> SemanticResults:
    """The `limit` passages of one subject most like `query`, with the facts and the coverage."""
    phrase = search_service.clean_query(query)
    search_service.check_date_range(filters)
    operator_rule.require_no_operator(phrase)
    subject_service.get_subject(db, subject_id)
    with db.transaction() as conn:
        search_service.require_a_word(conn, phrase)
    vector = phrase_embedding.embed_phrase(phrase, embedder)

    with db.transaction() as conn:
        semantic_search_repo.begin_consistent_read(conn)
        ranked = rank_scope(
            conn, subject_id=subject_id, vector=vector, embedder=embedder, filters=filters
        )
        best = ranked[:limit]
        rows = semantic_search_repo.passages(conn, [passage.chunk_id for passage in best])
        coverage = semantic_search_repo.coverage(
            conn,
            subject_id=subject_id,
            model=embedder.model,
            document_types=filters.document_types,
            date_from=filters.date_from,
            date_to=filters.date_to,
        )
        facts = search_service.facts_of(
            conn,
            fact_search_repo.search(
                conn,
                subject_ids=[subject_id],
                query=phrase,
                states=filters.states,
                document_types=filters.document_types,
                date_from=filters.date_from,
                date_to=filters.date_to,
                limit=limit,
            ),
            phrase,
        )

    hits = [meaning_hit(rows[passage.chunk_id], passage.similarity) for passage in best]
    return SemanticResults(
        passages=PassageResults(items=hits, total=len(ranked)), facts=facts, coverage=coverage
    )
