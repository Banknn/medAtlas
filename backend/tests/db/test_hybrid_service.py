"""Search by both methods, service level, on a real database (ADR-0025 D7 to D9; S5 D-01 to D-08).

The passages are built by hand, each in a document of its own created one day after the last, with
the vector and the text a test chooses, and the phrase is embedded by a stand-in that always answers
the same vector. So the keyword rank and the semantic rank of every passage are known, and what
the other two modes answer for the same data is the oracle: hybrid's contributions must carry
exactly the ranks and the scores that keyword mode and semantic mode give, and its order must be
the order of the exact sums computed here with plain fractions.
"""

from collections.abc import Sequence
from datetime import date
from fractions import Fraction
from typing import Any
from uuid import UUID, uuid4

import pytest
from psycopg import Connection as PsycopgConnection
from psycopg.rows import DictRow

from medatlas.ai.client.fake_embedder import MODEL, PROVIDER_NAME
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import ProviderFailure
from medatlas.platform import db as db_module
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.search.repo import passage_search_repo, semantic_search_repo
from medatlas.search.service import hybrid_service, search_service, semantic_service
from medatlas.search.service.semantic_rank import StoredVectorError
from medatlas.search.type.hybrid import FUSION_DEPTH, HybridResults
from medatlas.search.type.search import SearchFilters
from tests.db.helpers import new_subject
from tests.db.semantic_helpers import Added, add_version

QUERY = (1.0, 0.0, 0.0)


class FixedQuery:
    """An embedder that gives every phrase the same vector, and remembers every call."""

    name = PROVIDER_NAME
    model = MODEL
    test_only = True

    def __init__(self, vector: tuple[float, ...] = QUERY, reply: Any = None) -> None:
        self.vector = vector
        self.calls: list[tuple[str, ...]] = []
        self.open_transactions: list[int] = []
        self._reply = reply

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        self.calls.append(request.texts)
        self.open_transactions.append(db_module._open_transactions.get())
        if self._reply is not None:
            reply: Embeddings | ProviderFailure = self._reply(request)
            return reply
        return Embeddings(
            vectors=tuple(self.vector for _ in request.texts),
            model=MODEL,
            dimension=len(self.vector),
        )


def hybrid(
    db: Database,
    subject: UUID,
    phrase: str,
    *,
    embedder: Any = None,
    limit: int = 100,
    filters: SearchFilters | None = None,
) -> HybridResults:
    return hybrid_service.search_subject_hybrid(
        db,
        subject,
        phrase,
        filters=filters or SearchFilters(),
        limit=limit,
        embedder=embedder or FixedQuery(),
    )


def keyword_mode(db: Database, subject: UUID, phrase: str) -> list[tuple[UUID, float]]:
    found = search_service.search_subject(
        db, subject, phrase, filters=SearchFilters(), limit=FUSION_DEPTH
    )
    return [(hit.chunk_id, hit.score) for hit in found.passages.items]


def meaning_mode(db: Database, subject: UUID, phrase: str) -> list[tuple[UUID, float]]:
    found = semantic_service.search_subject_by_meaning(
        db, subject, phrase, filters=SearchFilters(), limit=FUSION_DEPTH, embedder=FixedQuery()
    )
    return [(hit.chunk_id, hit.score) for hit in found.passages.items]


def passages(
    conn: Any, subject: UUID, specs: Sequence[tuple[str, tuple[float, ...] | None]]
) -> list[Added]:
    """One document per spec, created one day after the previous one: its text, and its vector
    (None: not embedded)."""
    return [
        add_version(
            conn,
            subject,
            texts=(text,),
            vectors=None if vector is None else (list(vector),),
            embed=None if vector is None else "succeeded",
            document_created=day,
        )
        for day, (text, vector) in enumerate(specs)
    ]


def oracle(
    keyword: list[tuple[UUID, float]], meaning: list[tuple[UUID, float]], order: list[UUID]
) -> list[tuple[UUID, Fraction]]:
    """The exact fused sums, best first; a tie goes to the passage created earlier (`order`)."""
    sums: dict[UUID, Fraction] = {}
    for placed in (keyword[:FUSION_DEPTH], meaning[:FUSION_DEPTH]):
        for rank, (chunk, _) in enumerate(placed, start=1):
            sums[chunk] = sums.get(chunk, Fraction(0)) + Fraction(1, 60 + rank)
    return sorted(sums.items(), key=lambda item: (-item[1], order.index(item[0])))


# Five passages. The phrase "alpha" is in three of them; the vectors give the semantic order
# gamma, delta-ish ... as the comments say.
FIVE: list[tuple[str, tuple[float, ...] | None]] = [
    ("alpha one", (0.0, 1.0, 0.0)),  # keyword 1, similarity 0.0
    ("alpha two", (1.0, 1.0, 0.0)),  # keyword 2, similarity 0.707107
    ("beta three", (1.0, 0.0, 0.0)),  # not a keyword match, similarity 1.0
    ("alpha four", (-1.0, 0.0, 0.0)),  # keyword 3, similarity -1.0
    ("gamma five", (1.0, 0.5, 0.0)),  # not a keyword match, similarity 0.894427
]


@pytest.fixture
def five(db: Database) -> tuple[UUID, list[Added]]:
    with db.transaction() as conn:
        subject = new_subject(conn)
        made = passages(conn, subject, FIVE)
    return subject, made


def chunk_ids(made: list[Added]) -> list[UUID]:
    return [a.chunk_ids[0] for a in made]


# --- D-05: the keyword query returns the two keys it did not return ------------------------------


def test_the_keyword_query_returns_the_creation_time_and_the_hash_it_orders_by(
    db: Database,
) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        (made,) = passages(conn, subject, [("alpha one", None)])
        stored = conn.execute(
            """
            SELECT d.created_at, v.content_hash FROM document_version AS v
            JOIN document AS d ON d.id = v.document_id WHERE v.id = %s
            """,
            (made.version_id,),
        ).fetchone()
        rows = passage_search_repo.search(
            conn,
            subject_ids=[subject],
            query="alpha",
            document_types=None,
            date_from=None,
            date_to=None,
            limit=10,
        )
    assert stored is not None
    (row,) = rows
    assert row["document_created_at"] == stored["created_at"]
    assert row["content_hash"] == stored["content_hash"]
    assert len(row["content_hash"]) == 64


def test_keyword_mode_still_answers_in_the_same_order_with_the_same_fields(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, made = five
    found = search_service.search_subject(db, subject, "alpha", filters=SearchFilters(), limit=10)
    ids = chunk_ids(made)
    assert [hit.chunk_id for hit in found.passages.items] == [ids[0], ids[1], ids[3]]
    assert found.passages.total == 3
    first = found.passages.items[0]
    assert first.text == "alpha one"
    assert [(h.start, h.end) for h in first.highlights] == [(0, 5)]
    assert first.matched_terms == ("alpha",)


# --- the fusion of the two lists ------------------------------------------------------------------


def test_the_answer_is_the_exact_fusion_of_what_the_other_two_modes_answer(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, made = five
    ids = chunk_ids(made)
    keyword, meaning = keyword_mode(db, subject, "alpha"), meaning_mode(db, subject, "alpha")
    assert [chunk for chunk, _ in keyword] == [ids[0], ids[1], ids[3]]
    assert [chunk for chunk, _ in meaning] == [ids[2], ids[4], ids[1], ids[0], ids[3]]
    found = hybrid(db, subject, "alpha")
    expected = oracle(keyword, meaning, ids)
    assert [hit.passage.chunk_id for hit in found.items] == [chunk for chunk, _ in expected]
    assert [hit.score for hit in found.items] == [float(total) for _, total in expected]
    # the passage both methods place first outranks the one only meaning places first
    assert found.items[0].passage.chunk_id == ids[0]


def test_a_passage_that_both_methods_place_is_one_hit_with_both_contributions(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, made = five
    ids = chunk_ids(made)
    found = hybrid(db, subject, "alpha")
    assert len({hit.passage.chunk_id for hit in found.items}) == len(found.items) == 5
    both = next(hit for hit in found.items if hit.passage.chunk_id == ids[0])
    assert [(c.method, c.rank) for c in both.contributions] == [("keyword", 1), ("semantic", 4)]


def test_each_contribution_carries_the_score_its_own_method_gives(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, _ = five
    keyword, meaning = keyword_mode(db, subject, "alpha"), meaning_mode(db, subject, "alpha")
    own = {("keyword", c): s for c, s in keyword} | {("semantic", c): s for c, s in meaning}
    found = hybrid(db, subject, "alpha")
    seen = 0
    for hit in found.items:
        for contribution in hit.contributions:
            assert contribution.score == own[(contribution.method, hit.passage.chunk_id)]
            seen += 1
    assert seen == len(keyword) + len(meaning)


def test_contributions_list_the_keyword_method_first_and_ranks_are_positions_in_each_list(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, _ = five
    keyword, meaning = keyword_mode(db, subject, "alpha"), meaning_mode(db, subject, "alpha")
    found = hybrid(db, subject, "alpha")
    for hit in found.items:
        methods = [c.method for c in hit.contributions]
        assert methods in (["keyword"], ["semantic"], ["keyword", "semantic"])
        for c in hit.contributions:
            ordered = keyword if c.method == "keyword" else meaning
            assert [chunk for chunk, _ in ordered].index(hit.passage.chunk_id) + 1 == c.rank


def test_the_total_is_the_number_of_distinct_passages_not_of_placements(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, _ = five
    found = hybrid(db, subject, "alpha")
    assert found.total == 5  # three keyword placements and five semantic ones, five passages
    with db.transaction() as conn:
        passages(conn, subject, [("alpha six", None)])  # a keyword match that is not embedded
    found = hybrid(db, subject, "alpha")
    assert found.total == 6
    assert (found.coverage.embedded, found.coverage.not_embedded) == (5, 1)


def test_the_limit_cuts_the_fused_list_and_not_the_total(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, _ = five
    everything = hybrid(db, subject, "alpha")
    two = hybrid(db, subject, "alpha", limit=2)
    assert [h.passage.chunk_id for h in two.items] == [
        h.passage.chunk_id for h in everything.items[:2]
    ]
    assert two.total == everything.total == 5


def test_the_limit_applies_after_the_fusion_so_a_low_keyword_rank_can_still_win(
    db: Database,
) -> None:
    # Keyword order is creation order: a, b, c. Semantic order: c, e, d, a, b. So c is keyword
    # rank 3 and semantic rank 1 and has the best fused score, which a keyword list cut at the
    # request's limit (2) would lose.
    specs: list[tuple[str, tuple[float, ...] | None]] = [
        ("alpha a", (0.0, 1.0, 0.0)),
        ("alpha b", (-1.0, 0.0, 0.0)),
        ("alpha c", (1.0, 0.0, 0.0)),
        ("beta d", (1.0, 1.0, 0.0)),
        ("beta e", (1.0, 0.5, 0.0)),
    ]
    with db.transaction() as conn:
        subject = new_subject(conn)
        made = passages(conn, subject, specs)
    ids = chunk_ids(made)
    full = hybrid(db, subject, "alpha")
    assert [h.passage.chunk_id for h in full.items][:3] == [ids[2], ids[0], ids[1]]
    two = hybrid(db, subject, "alpha", limit=2)
    assert [h.passage.chunk_id for h in two.items] == [ids[2], ids[0]]
    assert [(c.method, c.rank) for c in two.items[0].contributions] == [
        ("keyword", 3),
        ("semantic", 1),
    ]
    assert two.total == full.total == 5


def test_a_passage_beyond_the_depth_of_a_list_is_not_fused_from_that_list(db: Database) -> None:
    count = FUSION_DEPTH + 5
    # keyword order is creation order; the vectors make the semantic order the reverse
    specs = [(f"alpha {n}", (1.0, (count + 1 - n) / count, 0.0)) for n in range(1, count + 1)]
    with db.transaction() as conn:
        subject = new_subject(conn)
        made = passages(conn, subject, specs)
    ids = chunk_ids(made)
    keyword, meaning = keyword_mode(db, subject, "alpha"), meaning_mode(db, subject, "alpha")
    assert [c for c, _ in keyword] == ids[:FUSION_DEPTH]
    assert [c for c, _ in meaning] == ids[::-1][:FUSION_DEPTH]
    found = hybrid(db, subject, "alpha", limit=2 * FUSION_DEPTH)  # the service does not cut at 100
    assert found.total == count  # the union of the two top hundreds
    by_id = {h.passage.chunk_id: h for h in found.items}
    assert len(by_id) == count
    assert [c.method for c in by_id[ids[0]].contributions] == ["keyword"]  # rank 105 in meaning
    assert [c.method for c in by_id[ids[-1]].contributions] == ["semantic"]  # rank 105 in keyword
    assert len(by_id[ids[50]].contributions) == 2
    expected = oracle(keyword, meaning, ids)
    assert [h.passage.chunk_id for h in found.items] == [c for c, _ in expected]


# --- one-sided answers stay hybrid answers (D-07) ----------------------------------------------


def test_with_nothing_embedded_the_answer_is_the_keyword_list_in_hybrid_form(
    db: Database,
) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        made = passages(conn, subject, [("alpha one", None), ("alpha two", None), ("beta", None)])
    found = hybrid(db, subject, "alpha")
    ids = chunk_ids(made)
    assert [h.passage.chunk_id for h in found.items] == [ids[0], ids[1]]
    assert all([c.method for c in h.contributions] == ["keyword"] for h in found.items)
    assert (found.coverage.embedded, found.coverage.not_embedded) == (0, 3)
    assert found.total == 2


def test_with_no_keyword_match_the_answer_is_the_semantic_list_in_hybrid_form(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, made = five
    found = hybrid(db, subject, "zzzz")
    assert len(found.items) == found.total == 5
    assert all([c.method for c in h.contributions] == ["semantic"] for h in found.items)
    ids = chunk_ids(made)
    assert [h.passage.chunk_id for h in found.items] == [ids[2], ids[4], ids[1], ids[0], ids[3]]


def test_with_neither_a_match_nor_an_embedding_the_answer_is_empty_and_says_so(
    db: Database,
) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        passages(conn, subject, [("beta", None)])
    found = hybrid(db, subject, "alpha")
    assert (found.items, found.total) == ([], 0)
    assert (found.coverage.embedded, found.coverage.not_embedded) == (0, 1)


# --- the words (D-08) ---------------------------------------------------------------------------


def test_the_words_are_marked_only_in_the_passages_the_keyword_method_placed(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, made = five
    ids = chunk_ids(made)
    found = hybrid(db, subject, "alpha")
    for hit in found.items:
        placed_by_keyword = any(c.method == "keyword" for c in hit.contributions)
        if placed_by_keyword:
            assert [(h.start, h.end) for h in hit.passage.highlights] == [(0, 5)]
            assert hit.passage.matched_terms == ("alpha",)
        else:
            assert hit.passage.highlights == ()
            assert hit.passage.matched_terms == ()
    assert {h.passage.chunk_id for h in found.items if h.passage.highlights} == {
        ids[0],
        ids[1],
        ids[3],
    }


def test_a_hit_has_its_text_where_it_is_and_its_document(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, made = five
    found = hybrid(db, subject, "alpha")
    for hit in found.items:
        origin = next(a for a in made if a.chunk_ids[0] == hit.passage.chunk_id)
        assert hit.passage.document.version_id == origin.version_id
        assert (hit.passage.start_offset, hit.passage.segment_path) == (0, "p1")
        assert hit.passage.end_offset == len(hit.passage.text)


def test_the_filters_narrow_both_halves(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        keep = add_version(
            conn, subject, texts=("alpha note",), vectors=([1.0, 0.0, 0.0],), document_type="note"
        )
        add_version(
            conn,
            subject,
            texts=("alpha report",),
            vectors=([1.0, 0.0, 0.0],),
            document_type="lab_report",
            document_created=1,
        )
        add_version(
            conn,
            subject,
            texts=("alpha dated",),
            vectors=([1.0, 0.0, 0.0],),
            document_date=("2020-01-01", "day"),
            document_created=2,
        )
    only_notes = hybrid(db, subject, "alpha", filters=SearchFilters(document_types=("note",)))
    # the lab report is out; the dated document is a note, so it stays
    assert len(only_notes.items) == only_notes.coverage.embedded == 2
    assert keep.chunk_ids[0] in {h.passage.chunk_id for h in only_notes.items}
    assert {h.passage.document.document_type for h in only_notes.items} == {"note"}
    recent = hybrid(db, subject, "alpha", filters=SearchFilters(date_from=date(2021, 1, 1)))
    assert len(recent.items) == 2  # the dated one is out; the one with no date is never removed


def test_another_subjects_passages_are_never_fused(db: Database) -> None:
    with db.transaction() as conn:
        mine, other = new_subject(conn, "SYN-A"), new_subject(conn, "SYN-B")
        passages(conn, mine, [("alpha mine", (1.0, 0.0, 0.0))])
        theirs = passages(conn, other, [("alpha theirs", (1.0, 0.0, 0.0))])
    found = hybrid(db, mine, "alpha")
    assert theirs[0].chunk_ids[0] not in {h.passage.chunk_id for h in found.items}
    assert found.total == 1


# --- one consistent read (D8, P-17 = M2) and the positive-term check again (D-06) ------


def test_the_steps_run_in_the_order_of_d9_with_the_check_again_after_set_transaction(
    db: Database, five: tuple[UUID, list[Added]], monkeypatch: pytest.MonkeyPatch
) -> None:
    subject, _ = five
    events: list[str] = []
    real_word, real_begin = (
        search_service.require_a_word,
        semantic_search_repo.begin_consistent_read,
    )
    real_search = passage_search_repo.search

    def word(*args: Any, **kwargs: Any) -> None:
        events.append("word check")
        real_word(*args, **kwargs)

    def begin(*args: Any, **kwargs: Any) -> None:
        events.append("SET TRANSACTION")
        real_begin(*args, **kwargs)

    def keyword(*args: Any, **kwargs: Any) -> Any:
        events.append("keyword half")
        return real_search(*args, **kwargs)

    class Recording(FixedQuery):
        def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
            events.append("embed")
            return super().embed(request)

    monkeypatch.setattr(search_service, "require_a_word", word)
    monkeypatch.setattr(semantic_search_repo, "begin_consistent_read", begin)
    monkeypatch.setattr(passage_search_repo, "search", keyword)
    embedder = Recording()
    hybrid(db, subject, "alpha", embedder=embedder)
    assert events == ["word check", "embed", "SET TRANSACTION", "word check", "keyword half"]
    assert embedder.open_transactions == [0]  # the embedder was asked outside every transaction


def test_both_halves_and_the_coverage_read_one_snapshot_while_another_session_commits(
    db: Database,
    five: tuple[UUID, list[Added]],
    conn: PsycopgConnection[DictRow],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject, made = five
    ids = chunk_ids(made)
    real_search = passage_search_repo.search
    committed: list[Added] = []

    def search_then_commit(*args: Any, **kwargs: Any) -> Any:
        rows = real_search(*args, **kwargs)
        # After the keyword half and before the semantic scan, another session commits a passage
        # that matches the words and is embedded. One snapshot sees it in neither half.
        committed.extend(passages(conn, subject, [("alpha late", (1.0, 0.0, 0.0))]))
        return rows

    monkeypatch.setattr(passage_search_repo, "search", search_then_commit)
    during = hybrid(db, subject, "alpha")
    monkeypatch.undo()
    late = committed[0].chunk_ids[0]
    assert late not in {h.passage.chunk_id for h in during.items}
    assert during.total == 5
    assert (during.coverage.embedded, during.coverage.not_embedded) == (5, 0)
    after = hybrid(db, subject, "alpha")
    assert late in {h.passage.chunk_id for h in after.items}  # a new request sees the commit
    assert after.total == 6
    assert ids[0] in {h.passage.chunk_id for h in after.items}


def test_the_coverage_and_the_facts_read_the_same_snapshot_as_the_halves(
    db: Database,
    five: tuple[UUID, list[Added]],
    conn: PsycopgConnection[DictRow],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject, _ = five
    real_coverage = semantic_search_repo.coverage

    def coverage_after_a_commit(*args: Any, **kwargs: Any) -> Any:
        passages(conn, subject, [("alpha late", (1.0, 0.0, 0.0))])
        return real_coverage(*args, **kwargs)

    monkeypatch.setattr(semantic_search_repo, "coverage", coverage_after_a_commit)
    found = hybrid(db, subject, "alpha")
    assert (found.coverage.embedded, found.total) == (5, 5)


# --- refusals, in the order of D9, and no silent fallback ---------------------------------------


def test_an_operator_is_refused_before_the_database_the_subject_and_the_embedder() -> None:
    unreachable = Database("postgresql://medatlas@127.0.0.1:1/none")  # never opened
    spy = FixedQuery()
    for phrase in ('"chest pain"', "fever or cough", "-fever"):
        with pytest.raises(AppError) as error:
            hybrid_service.search_subject_hybrid(
                unreachable, uuid4(), phrase, filters=SearchFilters(), limit=5, embedder=spy
            )
        assert (error.value.code, error.value.status_code) == ("operators_not_supported", 422)
    assert spy.calls == []


def test_an_unknown_subject_is_not_found_and_the_embedder_is_not_asked(db: Database) -> None:
    spy = FixedQuery()
    with pytest.raises(AppError) as error:
        hybrid(db, uuid4(), "alpha", embedder=spy)
    assert (error.value.code, error.value.status_code) == ("subject_not_found", 404)
    assert spy.calls == []


def test_a_phrase_with_no_word_is_refused_before_the_embedder(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
    spy = FixedQuery()
    for phrase in ("!!!", "..."):
        with pytest.raises(AppError) as error:
            hybrid(db, subject, phrase, embedder=spy)
        assert (error.value.code, error.value.status_code) == ("invalid_query", 422)
    assert spy.calls == []


def test_a_phrase_whose_vector_is_zero_is_refused_and_nothing_is_answered_by_keyword(
    db: Database, five: tuple[UUID, list[Added]]
) -> None:
    subject, _ = five
    with pytest.raises(AppError) as error:
        hybrid(db, subject, "alpha", embedder=FixedQuery(vector=(0.0, 0.0, 0.0)))
    assert (error.value.code, error.value.status_code) == ("phrase_not_embeddable", 422)


@pytest.mark.parametrize(
    "reply",
    [
        lambda request: ProviderFailure("unavailable"),
        lambda request: Embeddings(
            vectors=tuple((1e101, 0.0, 0.0) for _ in request.texts), model=MODEL, dimension=3
        ),
        lambda request: Embeddings(
            vectors=tuple((1.0, 0.0, 0.0) for _ in request.texts), model="other@1", dimension=3
        ),
    ],
    ids=["the call fails", "the norm is outside the band", "another model"],
)
def test_an_embedder_that_fails_or_answers_badly_is_503_and_keyword_does_not_answer_instead(
    db: Database, five: tuple[UUID, list[Added]], reply: Any
) -> None:
    subject, _ = five
    with pytest.raises(AppError) as error:
        hybrid(db, subject, "alpha", embedder=FixedQuery(reply=reply))
    assert (error.value.code, error.value.status_code) == ("embedder_unavailable", 503)


def test_a_stored_vector_that_cannot_be_compared_fails_the_whole_request(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        bad = add_version(conn, subject, texts=("alpha tiny",), vectors=([1e-200, 0.0, 0.0],))
        passages(conn, subject, [("alpha fine", (1.0, 0.0, 0.0))])
    with pytest.raises(StoredVectorError) as error:
        hybrid(db, subject, "alpha")
    assert (error.value.check, error.value.chunk_id) == ("norm", bad.chunk_ids[0])
