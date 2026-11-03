"""Search by both methods inside one subject (ADR-0025 D7, D8, D9; the Owner's S5 decisions).

The keyword list (M11's passage search, the same words in the same order) and the semantic list
(every embedded passage of the scope ordered by similarity) are fused by reciprocal rank fusion
(`fusion.fuse`, P-10 = 60 and P-11 = 100), and the best `limit` passages are returned with the
facts list that keyword search gives. Nothing is answered in another mode: a request for this mode
is answered in it or refused, also when one of the two lists is empty (D-07), in which case the
coverage and each hit's contributions say what each method placed.

The order of the steps is D9's, and it is the order of `semantic_service` up to the embedding:

1. the controller's bounds; 2. the phrase (`422 invalid_query`); 3. the date range; 3a. the operator
check (`422 operators_not_supported`, before the subject and the embedder); 4. the subject (`404`);
5. the positive-term check, in a short transaction of its own; 6. the embedding, outside any
transaction (`503 embedder_unavailable`, or `422 phrase_not_embeddable`); 7. **one consistent read**
(P-17 = M2), in which, in this order: `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`
(its first statement), the positive-term check **again** (D-06), the keyword half with its limit set
to the depth (D-05), the semantic scan, the winners' fields for the passages only meaning placed,
the words that matched for the passages the keyword method placed (D-08), the coverage, and the
facts. A stored vector that fails the length or norm check fails the request (the generic 500).
"""

from typing import Any
from uuid import UUID

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.platform.db import Database
from medatlas.search.repo import fact_search_repo, passage_search_repo, semantic_search_repo
from medatlas.search.service import (
    fusion,
    operator_rule,
    phrase_embedding,
    search_service,
    semantic_service,
)
from medatlas.search.type.hybrid import FUSION_DEPTH, HybridHit, HybridResults, Placed
from medatlas.search.type.search import PassageHit, SearchFilters
from medatlas.subject.service import subject_service


def keyword_placements(rows: list[dict[str, Any]]) -> list[Placed]:
    """The keyword list for the fusion: M11's rows in the order M11 gave them, each with its
    `ts_rank_cd` score and the keys of ADR-0024 D5 as amended (the last is the passage's own id)."""
    return [
        Placed(
            chunk_id=row["chunk_id"],
            score=float(row["score"]),
            keys=(
                row["document_created_at"],
                row["version_number"],
                row["segment_ordinal"],
                row["start_offset"],
                row["content_hash"],
                row["chunk_id"],
            ),
        )
        for row in rows
    ]


def search_subject_hybrid(
    db: Database,
    subject_id: UUID,
    query: str,
    *,
    filters: SearchFilters,
    limit: int,
    embedder: EmbeddingProvider,
) -> HybridResults:
    """The `limit` best passages of one subject by both methods, with the facts and the coverage."""
    phrase = search_service.clean_query(query)
    search_service.check_date_range(filters)
    operator_rule.require_no_operator(phrase)
    subject_service.get_subject(db, subject_id)
    with db.transaction() as conn:
        search_service.require_a_word(conn, phrase)
    vector = phrase_embedding.embed_phrase(phrase, embedder)

    with db.transaction() as conn:
        semantic_search_repo.begin_consistent_read(conn)
        search_service.require_a_word(conn, phrase)  # D-06: again, inside the consistent read
        keyword_rows = passage_search_repo.search(
            conn,
            subject_ids=[subject_id],
            query=phrase,
            document_types=filters.document_types,
            date_from=filters.date_from,
            date_to=filters.date_to,
            limit=FUSION_DEPTH,
        )
        ranked = semantic_service.rank_scope(
            conn, subject_id=subject_id, vector=vector, embedder=embedder, filters=filters
        )
        fused = fusion.fuse(keyword_placements(keyword_rows), fusion.semantic_placements(ranked))
        best = fused[:limit]

        # A passage the keyword method placed is already here with all its fields; marking the
        # words that matched is done for those that are shown (D-08). The others come from the
        # winners' query, with no word marked, because no word found them.
        keyword_row_of = {row["chunk_id"]: row for row in keyword_rows}
        keyword_hits: dict[UUID, PassageHit] = {
            hit.chunk_id: hit
            for hit in search_service.passage_hits(
                conn,
                [keyword_row_of[item.chunk_id] for item in best if item.chunk_id in keyword_row_of],
                phrase,
                highlight=True,
            ).items
        }
        meaning_rows = semantic_search_repo.passages(
            conn, [item.chunk_id for item in best if item.chunk_id not in keyword_row_of]
        )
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

    items: list[HybridHit] = []
    for item in best:
        passage = keyword_hits.get(item.chunk_id)
        if passage is None:
            meaning = next(c for c in item.contributions if c.method == "semantic")
            passage = semantic_service.meaning_hit(meaning_rows[item.chunk_id], meaning.score)
        items.append(HybridHit(passage=passage, score=item.score, contributions=item.contributions))
    return HybridResults(items=items, total=len(fused), facts=facts, coverage=coverage)
