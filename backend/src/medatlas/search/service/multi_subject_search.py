"""Search by meaning and by both methods across several subjects: for the evaluation only.

The retrieval evaluation asks every query across the subjects of a batch it made, and the
application's search is always one subject (`semantic_service`, `hybrid_service`). These are those
two searches with the subject test applied to a list, as `search_service.search_passages` is for
keyword search: the caller names the subjects, so the scope is explicit, and nothing in the API
reaches them (ADR-0025 D9, "the internal variants are unreachable from the API"; a boundary test
pins that). They return passages only: no facts, no filters, no marked words except where the
one-subject hybrid search has them, and the coverage is asked for separately (`coverage_of`).

They do the steps of the one-subject searches in their order, so a request is refused by the same
rule at the same step:

1. the phrase (`clean_query`: `422 invalid_query`);
2. the operator check (`422 operators_not_supported`), before any database access and before the
   phrase reaches the embedder;
3. the positive-term check, in a short transaction of its own that has closed before the embedder is
   called (`422 invalid_query`);
4. the embedding, outside any transaction (ADR-0014; `503 embedder_unavailable`, or `422
   phrase_not_embeddable`);
5. one consistent read (P-17 = M2): `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` as
   its first statement, then, for hybrid, the positive-term check again (D-06), the keyword half
   with its limit set to the depth (D-05), the scan, and the winners' fields.

There is no fallback to another method and no partial answer: a stored vector that fails a check
fails the request (`StoredVectorError`). Ranking and fusion are `semantic_rank` and `fusion`,
unchanged; only the scan is the multi-subject one.

*Order and ties.* The order is `semantic_rank`'s: rounded similarity, then the keys of ADR-0024 D5
as amended, the last of which is the passage's own id. None of those keys depends on the subject,
so the order of several subjects' passages together is one total order, and it does not depend on
the order or the batching in which the database returns the rows. Within one database every tie is
decided by the keys. Chunk ids are made by the database, so across two databases built from the
same data the one case that can come out the other way round is a tie of every key before the
last, which the chunk id then decides; that is the accepted D5 amendment and is not new here.

*Snapshots.* `coverage_of` reads in a transaction of its own and each search reads in another, so
they are not one snapshot. The evaluation calls them one after the other, in one process, after the
documents are prepared, so nothing writes between them; nothing here enforces that.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.platform.db import Connection, Database
from medatlas.search.repo import passage_search_repo, semantic_multi_repo, semantic_search_repo
from medatlas.search.service import (
    fusion,
    hybrid_service,
    operator_rule,
    phrase_embedding,
    search_service,
    semantic_rank,
    semantic_service,
)
from medatlas.search.type.hybrid import FUSION_DEPTH, HybridHit
from medatlas.search.type.search import PassageHit, PassageResults
from medatlas.search.type.semantic import Coverage, RankedPassage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HybridPassages:
    """The best passages of a hybrid answer across subjects, and how many the fusion placed."""

    items: list[HybridHit]
    total: int


def _require_subjects(subject_ids: Sequence[UUID]) -> None:
    if not subject_ids:
        raise ValueError("a search across subjects needs at least one subject")


def coverage_of(db: Database, subject_ids: Sequence[UUID], embedder: EmbeddingProvider) -> Coverage:
    """How many passages of these subjects the embedder's model has embedded, and how many not."""
    _require_subjects(subject_ids)
    with db.transaction() as conn:
        semantic_search_repo.begin_consistent_read(conn)
        return semantic_multi_repo.coverage_subjects(
            conn,
            subject_ids=subject_ids,
            model=embedder.model,
            document_types=None,
            date_from=None,
            date_to=None,
        )


def _rank_subjects(
    conn: Connection,
    *,
    subject_ids: Sequence[UUID],
    vector: Sequence[float],
    embedder: EmbeddingProvider,
) -> list[RankedPassage]:
    """Every embedded passage of the subjects, ordered by similarity to `vector` (D6).

    Call it inside the consistent read. The keys of the order (ADR-0024 D5 as amended) do not
    depend on the subject, so this is the order of the union of the subjects' passages.
    """
    try:
        return semantic_rank.rank(
            vector,
            semantic_multi_repo.scan_subjects(
                conn,
                subject_ids=subject_ids,
                model=embedder.model,
                document_types=None,
                date_from=None,
                date_to=None,
            ),
        )
    except semantic_rank.StoredVectorError as error:
        logger.error(
            "a stored vector failed a check during a semantic scan",
            extra={"fields": {"chunk_id": str(error.chunk_id), "check": error.check}},
        )
        raise


def _vector_of(
    db: Database, subject_ids: Sequence[UUID], query: str, embedder: EmbeddingProvider
) -> tuple[str, tuple[float, ...]]:
    """Steps 1 to 4: the cleaned phrase and its vector, before any consistent read."""
    _require_subjects(subject_ids)
    phrase = search_service.clean_query(query)
    operator_rule.require_no_operator(phrase)
    with db.transaction() as conn:
        search_service.require_a_word(conn, phrase)
    return phrase, phrase_embedding.embed_phrase(phrase, embedder)


def search_subjects_by_meaning(
    db: Database,
    subject_ids: Sequence[UUID],
    query: str,
    *,
    limit: int,
    embedder: EmbeddingProvider,
) -> PassageResults:
    """The `limit` passages of these subjects most like `query`, and how many there are."""
    _, vector = _vector_of(
        db, subject_ids, query, embedder
    )  # no word is marked, no fact looked for
    with db.transaction() as conn:
        semantic_search_repo.begin_consistent_read(conn)
        ranked = _rank_subjects(conn, subject_ids=subject_ids, vector=vector, embedder=embedder)
        best = ranked[:limit]
        rows = semantic_search_repo.passages(conn, [passage.chunk_id for passage in best])
    hits = [
        semantic_service.meaning_hit(rows[passage.chunk_id], passage.similarity) for passage in best
    ]
    return PassageResults(items=hits, total=len(ranked))


def search_subjects_hybrid(
    db: Database,
    subject_ids: Sequence[UUID],
    query: str,
    *,
    limit: int,
    embedder: EmbeddingProvider,
) -> HybridPassages:
    """The `limit` best passages of these subjects by both methods, and how many were placed."""
    phrase, vector = _vector_of(db, subject_ids, query, embedder)
    with db.transaction() as conn:
        semantic_search_repo.begin_consistent_read(conn)
        search_service.require_a_word(conn, phrase)  # D-06: again, inside the consistent read
        keyword_rows = passage_search_repo.search(
            conn,
            subject_ids=subject_ids,
            query=phrase,
            document_types=None,
            date_from=None,
            date_to=None,
            limit=FUSION_DEPTH,
        )
        ranked = _rank_subjects(conn, subject_ids=subject_ids, vector=vector, embedder=embedder)
        fused = fusion.fuse(
            hybrid_service.keyword_placements(keyword_rows), fusion.semantic_placements(ranked)
        )
        best = fused[:limit]

        # As the one-subject search: a passage the keyword method placed has all its fields and its
        # matched words are marked (D-08); the others come from the winners' query, with no word
        # marked, because no word found them.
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

    items: list[HybridHit] = []
    for item in best:
        passage = keyword_hits.get(item.chunk_id)
        if passage is None:
            meaning = next(c for c in item.contributions if c.method == "semantic")
            passage = semantic_service.meaning_hit(meaning_rows[item.chunk_id], meaning.score)
        items.append(HybridHit(passage=passage, score=item.score, contributions=item.contributions))
    return HybridPassages(items=items, total=len(fused))
