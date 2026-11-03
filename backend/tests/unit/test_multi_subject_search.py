"""The search across subjects does the steps of the one-subject searches, in their order (pure).

`multi_subject_search` is for the evaluation (ADR-0025 D13) and is a list-of-subjects version of
`semantic_service` and `hybrid_service`. Whether its SQL returns what the one-subject SQL returns is
a question for a database (the parity tests of the database suite). What can be checked without one
is everything around the SQL, with a fake database and fake repositories: which step refuses which
phrase and how early, that the embedder is called outside any transaction and before the consistent
read, that the multi-subject scan and not the one-subject scan is used, how the rows of several
subjects are ordered and fused, and that a failure ends the request with no partial answer.

Nothing here opens a connection: the "database" is an object that counts its transactions.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.search.repo import passage_search_repo, semantic_multi_repo, semantic_search_repo
from medatlas.search.service import (
    multi_subject_search,
    phrase_embedding,
    search_service,
    semantic_rank,
)
from medatlas.search.type.hybrid import FUSION_DEPTH
from medatlas.search.type.search import DocumentRef, PassageHit, PassageResults
from medatlas.search.type.semantic import Coverage, ScanRow

SUBJECTS = [uuid4(), uuid4()]
WHEN = datetime(2026, 1, 1, tzinfo=UTC)
QUERY_VECTOR = (1.0, 0.0, 0.0)
EMBEDDER = FakeEmbedder()


class _Conn:
    """What a transaction hands out. The fakes below never use it."""


class _FakeDatabase:
    """A database that is only a count of the transactions open, and a log of when they open."""

    def __init__(self, log: list[str]) -> None:
        self.log = log
        self.open = 0

    @contextmanager
    def transaction(self) -> Iterator[_Conn]:
        self.open += 1
        self.log.append("transaction opens")
        try:
            yield _Conn()
        finally:
            self.open -= 1
            self.log.append("transaction closes")


def _scan_row(chunk_id: UUID, vector: Sequence[float], start: int = 0) -> ScanRow:
    return ScanRow(
        chunk_id=chunk_id,
        vector=vector,
        created_at=WHEN,
        version_number=1,
        segment_ordinal=0,
        start_offset=start,
        content_hash="h" * 64,
    )


def _passage_row(chunk_id: UUID, text: str = "text") -> dict[str, Any]:
    """The fields the winners' query gives for a passage (`semantic_search_repo.passages`)."""
    return {
        "chunk_id": chunk_id,
        "text": text,
        "start_offset": 0,
        "end_offset": len(text),
        "segment_id": uuid4(),
        "segment_path": "p1",
        "segment_ordinal": 0,
        "version_id": uuid4(),
        "version_number": 1,
        "file_name": "note.txt",
        "document_date": None,
        "document_date_precision": None,
        "document_id": uuid4(),
        "document_type": "note",
    }


class _World:
    """Fakes for everything the search reaches, and the log of what was called, in order."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.log: list[str] = []
        self.db = _FakeDatabase(self.log)
        self.scan_batches: list[list[ScanRow]] = []
        self.keyword_rows: list[dict[str, Any]] = []
        self.passage_rows: dict[UUID, dict[str, Any]] = {}
        self.embed_open: list[int] = []
        self.scanned_with: dict[str, Any] = {}
        self.keyword_with: dict[str, Any] = {}
        self.fetched: list[list[UUID]] = []
        patch = monkeypatch.setattr

        def require_a_word(_conn: Any, _phrase: str) -> None:
            self.log.append("positive-term check")

        def embed_phrase(_phrase: str, _embedder: Any) -> tuple[float, ...]:
            self.embed_open.append(self.db.open)
            self.log.append("embed")
            return QUERY_VECTOR

        def begin(_conn: Any) -> None:
            self.log.append("consistent read")

        def scan_subjects(_conn: Any, **kwargs: Any) -> Iterator[list[ScanRow]]:
            self.scanned_with = kwargs
            self.log.append("scan subjects")
            yield from self.scan_batches

        def passages(_conn: Any, chunk_ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
            self.fetched.append(list(chunk_ids))
            self.log.append("winners' fields")
            return {i: self.passage_rows[i] for i in chunk_ids}

        def keyword_search(_conn: Any, **kwargs: Any) -> list[dict[str, Any]]:
            self.keyword_with = kwargs
            self.log.append("keyword half")
            return self.keyword_rows

        def passage_hits(
            _conn: Any, rows: list[dict[str, Any]], _phrase: str, *, highlight: bool
        ) -> PassageResults:
            assert highlight is True  # as the one-subject hybrid search marks the keyword hits
            self.log.append("keyword hits")
            return PassageResults(
                items=[
                    PassageHit(
                        chunk_id=row["chunk_id"],
                        score=float(row["score"]),
                        text=row["text"],
                        highlights=(),
                        matched_terms=("kw",),
                        segment_id=row["segment_id"],
                        segment_path=row["segment_path"],
                        segment_ordinal=row["segment_ordinal"],
                        start_offset=row["start_offset"],
                        end_offset=row["end_offset"],
                        document=DocumentRef(
                            document_id=row["document_id"],
                            version_id=row["version_id"],
                            version_number=row["version_number"],
                            file_name=row["file_name"],
                            document_type=row["document_type"],
                            document_date=None,
                        ),
                    )
                    for row in rows
                ],
                total=len(rows),
            )

        def coverage_subjects(_conn: Any, **kwargs: Any) -> Coverage:
            self.scanned_with = kwargs
            self.log.append("coverage")
            return Coverage(embedded=4, not_embedded=1)

        def tripwire(name: str) -> Any:
            def fail(*_args: Any, **_kwargs: Any) -> Any:
                raise AssertionError(f"the one-subject {name} must not be used across subjects")

            return fail

        patch(search_service, "require_a_word", require_a_word)
        patch(phrase_embedding, "embed_phrase", embed_phrase)
        patch(semantic_search_repo, "begin_consistent_read", begin)
        patch(semantic_search_repo, "passages", passages)
        patch(semantic_search_repo, "scan", tripwire("scan"))
        patch(semantic_search_repo, "coverage", tripwire("coverage"))
        patch(semantic_multi_repo, "scan_subjects", scan_subjects)
        patch(semantic_multi_repo, "coverage_subjects", coverage_subjects)
        patch(passage_search_repo, "search", keyword_search)
        patch(search_service, "passage_hits", passage_hits)

    @property
    def database(self) -> Database:
        return cast(Database, self.db)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> _World:
    return _World(monkeypatch)


class _PoisonedEmbedder(FakeEmbedder):
    def embed(self, request: Any) -> Any:
        raise AssertionError("the embedder must not be called")


def _ids(count: int) -> list[UUID]:
    return [uuid4() for _ in range(count)]


# --- what is refused, and how early --------------------------------------------------------------


@pytest.mark.parametrize("function", ["semantic", "hybrid"])
@pytest.mark.parametrize("phrase", ['"two words"', "-fever", "fever -cough"])
def test_a_phrase_with_an_operator_is_refused_before_any_database_access_or_embedding(
    world: _World, function: str, phrase: str
) -> None:
    search = (
        multi_subject_search.search_subjects_by_meaning
        if function == "semantic"
        else multi_subject_search.search_subjects_hybrid
    )
    with pytest.raises(AppError) as refused:
        search(world.database, SUBJECTS, phrase, limit=10, embedder=_PoisonedEmbedder())
    assert refused.value.code == "operators_not_supported"
    assert world.log == []


@pytest.mark.parametrize("function", ["semantic", "hybrid"])
@pytest.mark.parametrize("phrase", ["", "   ", "a\x07b"])
def test_an_unusable_phrase_is_refused_by_the_same_rule_before_the_database(
    world: _World, function: str, phrase: str
) -> None:
    search = (
        multi_subject_search.search_subjects_by_meaning
        if function == "semantic"
        else multi_subject_search.search_subjects_hybrid
    )
    with pytest.raises(AppError) as refused:
        search(world.database, SUBJECTS, phrase, limit=10, embedder=_PoisonedEmbedder())
    assert refused.value.code == "invalid_query"
    assert world.log == []


def test_no_subject_is_a_mistake_of_the_caller_not_an_empty_answer(world: _World) -> None:
    for call in (
        lambda: multi_subject_search.search_subjects_by_meaning(
            world.database, [], "fever", limit=10, embedder=EMBEDDER
        ),
        lambda: multi_subject_search.search_subjects_hybrid(
            world.database, [], "fever", limit=10, embedder=EMBEDDER
        ),
        lambda: multi_subject_search.coverage_of(world.database, [], EMBEDDER),
    ):
        with pytest.raises(ValueError, match="at least one subject"):
            call()
    assert world.log == []


def test_a_phrase_with_no_word_to_look_for_never_reaches_the_embedder(
    world: _World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_conn: Any, _phrase: str) -> None:
        world.log.append("positive-term check")
        raise AppError("invalid_query", "Include at least one word to look for", status_code=422)

    monkeypatch.setattr(search_service, "require_a_word", refuse)
    with pytest.raises(AppError) as refused:
        multi_subject_search.search_subjects_by_meaning(
            world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
        )
    assert refused.value.code == "invalid_query"
    assert world.log == ["transaction opens", "positive-term check", "transaction closes"]
    assert world.embed_open == []


@pytest.mark.parametrize("function", ["semantic", "hybrid"])
def test_a_failed_embedding_ends_the_request_before_the_consistent_read(
    world: _World, monkeypatch: pytest.MonkeyPatch, function: str
) -> None:
    def unavailable(_phrase: str, _embedder: Any) -> tuple[float, ...]:
        world.log.append("embed")
        raise AppError("embedder_unavailable", "Search by meaning is unavailable", status_code=503)

    monkeypatch.setattr(phrase_embedding, "embed_phrase", unavailable)
    search = (
        multi_subject_search.search_subjects_by_meaning
        if function == "semantic"
        else multi_subject_search.search_subjects_hybrid
    )
    with pytest.raises(AppError) as failed:
        search(world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER)
    assert failed.value.code == "embedder_unavailable"
    assert world.log == [
        "transaction opens",
        "positive-term check",
        "transaction closes",
        "embed",
    ]  # no consistent read, no scan, nothing falls back to keyword search


# --- the order of the steps ----------------------------------------------------------------------


def test_semantic_search_embeds_outside_a_transaction_then_reads_one_snapshot(
    world: _World,
) -> None:
    a, b = _ids(2)
    world.scan_batches = [[_scan_row(a, (1.0, 0.0, 0.0))], [_scan_row(b, (0.0, 1.0, 0.0))]]
    world.passage_rows = {a: _passage_row(a), b: _passage_row(b)}
    multi_subject_search.search_subjects_by_meaning(
        world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
    )
    assert world.log == [
        "transaction opens",
        "positive-term check",
        "transaction closes",
        "embed",
        "transaction opens",
        "consistent read",  # the first thing the transaction does (it must be the first statement)
        "scan subjects",
        "winners' fields",
        "transaction closes",
    ]
    assert world.embed_open == [0]  # ADR-0014: no model call inside a transaction


def test_hybrid_search_checks_for_a_word_again_inside_the_consistent_read(world: _World) -> None:
    a = uuid4()
    world.scan_batches = [[_scan_row(a, (1.0, 0.0, 0.0))]]
    world.passage_rows = {a: _passage_row(a)}
    multi_subject_search.search_subjects_hybrid(
        world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
    )
    assert world.log == [
        "transaction opens",
        "positive-term check",
        "transaction closes",
        "embed",
        "transaction opens",
        "consistent read",
        "positive-term check",  # D-06
        "keyword half",
        "scan subjects",
        "keyword hits",
        "winners' fields",
        "transaction closes",
    ]
    assert world.embed_open == [0]


def test_the_scan_and_the_keyword_half_are_asked_for_all_the_subjects_and_no_filter(
    world: _World,
) -> None:
    a = uuid4()
    world.scan_batches = [[_scan_row(a, (1.0, 0.0, 0.0))]]
    world.passage_rows = {a: _passage_row(a)}
    multi_subject_search.search_subjects_hybrid(
        world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
    )
    assert world.keyword_with["subject_ids"] == SUBJECTS
    assert world.keyword_with["limit"] == FUSION_DEPTH  # D-05, P-11
    assert world.keyword_with["document_types"] is None
    assert world.keyword_with["date_from"] is None
    assert world.keyword_with["date_to"] is None
    assert world.scanned_with["subject_ids"] == SUBJECTS
    assert world.scanned_with["model"] == EMBEDDER.model
    assert world.scanned_with["document_types"] is None


# --- what comes back -----------------------------------------------------------------------------


def test_the_passages_of_several_subjects_are_ordered_together_by_similarity(
    world: _World,
) -> None:
    near, middle, far = _ids(3)
    # two batches, as the rows of two subjects arrive; the order is made after the scan
    world.scan_batches = [
        [_scan_row(far, (0.0, 1.0, 0.0)), _scan_row(near, (1.0, 0.0, 0.0))],
        [_scan_row(middle, (1.0, 1.0, 0.0))],
    ]
    world.passage_rows = {i: _passage_row(i) for i in (near, middle, far)}
    result = multi_subject_search.search_subjects_by_meaning(
        world.database, SUBJECTS, "fever", limit=2, embedder=EMBEDDER
    )
    assert [hit.chunk_id for hit in result.items] == [near, middle]
    assert result.total == 3  # the passages ranked, not the passages shown
    assert world.fetched == [[near, middle]]  # only the winners' fields are fetched
    assert [hit.score for hit in result.items] == [1.0, 0.707107]
    for hit in result.items:
        assert hit.highlights == ()  # no word found these
        assert hit.matched_terms == ()


def test_equal_similarities_are_ordered_by_the_keys_of_the_tie_break(world: _World) -> None:
    first, second = _ids(2)
    world.scan_batches = [
        [_scan_row(second, (1.0, 0.0, 0.0), start=50), _scan_row(first, (1.0, 0.0, 0.0), start=10)]
    ]
    world.passage_rows = {first: _passage_row(first), second: _passage_row(second)}
    result = multi_subject_search.search_subjects_by_meaning(
        world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
    )
    assert [hit.chunk_id for hit in result.items] == [first, second]  # the lower offset first


def test_hybrid_fuses_the_keyword_list_with_the_ranked_union(world: _World) -> None:
    only_meaning, both, only_far = _ids(3)
    world.scan_batches = [
        [_scan_row(only_meaning, (1.0, 0.0, 0.0))],
        [_scan_row(both, (1.0, 1.0, 0.0)), _scan_row(only_far, (0.0, 1.0, 0.0))],
    ]
    keyword_row = _passage_row(both, "fever text") | {
        "score": 0.5,
        "document_created_at": WHEN,
        "content_hash": "h" * 64,
        "total_count": 1,
    }
    world.keyword_rows = [keyword_row]
    world.passage_rows = {
        only_meaning: _passage_row(only_meaning),
        only_far: _passage_row(only_far),
    }
    result = multi_subject_search.search_subjects_hybrid(
        world.database, SUBJECTS, "fever", limit=2, embedder=EMBEDDER
    )
    # reciprocal rank fusion, k = 60: `both` has keyword rank 1 and semantic rank 2
    # (1/61 + 1/62), `only_meaning` has semantic rank 1 (1/61), `only_far` semantic rank 3 (1/63)
    assert [hit.passage.chunk_id for hit in result.items] == [both, only_meaning]
    assert result.total == 3
    assert [c.method for c in result.items[0].contributions] == ["keyword", "semantic"]
    assert [c.method for c in result.items[1].contributions] == ["semantic"]
    assert result.items[0].passage.matched_terms == ("kw",)  # the keyword method placed it
    assert result.items[1].passage.matched_terms == ()  # only meaning placed it: no word marked
    assert world.fetched == [[only_meaning]]  # fields only for what the keyword half did not give


def test_hybrid_with_an_empty_keyword_half_is_still_a_hybrid_answer(world: _World) -> None:
    a, b = _ids(2)
    world.scan_batches = [[_scan_row(a, (1.0, 0.0, 0.0)), _scan_row(b, (0.0, 1.0, 0.0))]]
    world.passage_rows = {a: _passage_row(a), b: _passage_row(b)}
    result = multi_subject_search.search_subjects_hybrid(
        world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
    )
    assert [hit.passage.chunk_id for hit in result.items] == [a, b]  # D-07: not keyword's answer
    assert all([c.method for c in hit.contributions] == ["semantic"] for hit in result.items)


def test_a_stored_vector_that_cannot_be_compared_fails_the_request_with_no_partial_answer(
    world: _World,
) -> None:
    good, bad = _ids(2)
    world.scan_batches = [[_scan_row(good, (1.0, 0.0, 0.0)), _scan_row(bad, (1.0, 0.0))]]
    world.passage_rows = {good: _passage_row(good)}
    with pytest.raises(semantic_rank.StoredVectorError):
        multi_subject_search.search_subjects_by_meaning(
            world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
        )
    assert world.fetched == []  # no winners' query: nothing is answered
    assert world.log[-1] == "transaction closes"


# --- the coverage --------------------------------------------------------------------------------


def test_coverage_is_asked_in_a_read_only_snapshot_for_all_the_subjects(world: _World) -> None:
    coverage = multi_subject_search.coverage_of(world.database, SUBJECTS, EMBEDDER)
    assert (coverage.embedded, coverage.not_embedded) == (4, 1)
    assert world.log == ["transaction opens", "consistent read", "coverage", "transaction closes"]
    assert world.scanned_with["subject_ids"] == SUBJECTS
    assert world.scanned_with["model"] == EMBEDDER.model


# --- the order is one total order, whatever the database returns first ----------------------------


def _arrangements(rows: list[ScanRow]) -> list[list[list[ScanRow]]]:
    """The same rows as a database may hand them over: in another order, in other batches."""
    rotated = rows[2:] + rows[:2]
    return [
        [rows],
        [list(reversed(rows))],
        [rotated[:1], rotated[1:]],
        [[row] for row in rows],
    ]


def _tied_rows(ids: Sequence[UUID]) -> list[ScanRow]:
    """Five passages: the best; two that tie on similarity and differ in an offset; and two that
    tie on similarity and on every key but their own id (the one case the id decides)."""
    best, left, right, twin, other_twin = ids
    return [
        _scan_row(best, (1.0, 0.0, 0.0), start=0),
        _scan_row(left, (1.0, 1.0, 0.0), start=10),
        _scan_row(right, (1.0, 1.0, 0.0), start=20),
        _scan_row(twin, (0.0, 1.0, 0.0), start=0),
        _scan_row(other_twin, (0.0, 1.0, 0.0), start=0),
    ]


def test_the_semantic_order_does_not_depend_on_how_the_database_returns_the_rows(
    world: _World,
) -> None:
    ids = _ids(5)
    best, left, right, twin, other_twin = ids
    world.passage_rows = {i: _passage_row(i) for i in ids}
    expected = [best, left, right, *sorted([twin, other_twin])]  # a complete tie: by the id
    for batches in _arrangements(_tied_rows(ids)):
        world.scan_batches = batches
        result = multi_subject_search.search_subjects_by_meaning(
            world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
        )
        assert [hit.chunk_id for hit in result.items] == expected


def test_the_hybrid_order_and_scores_do_not_depend_on_how_the_database_returns_the_rows(
    world: _World,
) -> None:
    ids = _ids(5)
    best, left, right, twin, other_twin = ids
    world.passage_rows = {i: _passage_row(i) for i in ids}
    world.keyword_rows = [
        _passage_row(twin, "fever text")
        | {"score": 0.5, "document_created_at": WHEN, "content_hash": "h" * 64, "total_count": 1}
    ]
    outcomes = []
    for batches in _arrangements(_tied_rows(ids)):
        world.scan_batches = batches
        result = multi_subject_search.search_subjects_hybrid(
            world.database, SUBJECTS, "fever", limit=10, embedder=EMBEDDER
        )
        outcomes.append(
            [(hit.passage.chunk_id, hit.score, hit.contributions) for hit in result.items]
        )
    assert all(outcome == outcomes[0] for outcome in outcomes)
    # `twin` has both methods (keyword rank 1, semantic rank 4 or 5) and so comes first; then the
    # semantic ranks 1, 2, 3 (1/61, 1/62, 1/63), then `other_twin` (1/64 or 1/65)
    assert [chunk_id for chunk_id, _, _ in outcomes[0]] == [twin, best, left, right, other_twin]
