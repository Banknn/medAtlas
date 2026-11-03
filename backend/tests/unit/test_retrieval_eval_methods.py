"""The retrieval evaluation asks keyword, semantic, and hybrid search (pure).

What the harness does with a method, without a database: which (method, form) pairs are asked, that
semantic and hybrid search are only asked in the words form, that they are refused unless every
passage is embedded, how a method is dispatched, how the report says which method a line is of, and
that the default is still keyword search alone with the report it had in M11. The searches, the key,
and the passage count are replaced with fakes; what the real searches return is for the database
suite.
"""

from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.evaluation.service import retrieval_eval
from medatlas.evaluation.type.retrieval import (
    MODES,
    LabelledQuery,
    Method,
    Metrics,
    ModeReport,
    Place,
    RetrievalEvalError,
    RetrievalReport,
)
from medatlas.extraction.type.golden import GoldenFile
from medatlas.platform.db import Database
from medatlas.search.service import multi_subject_search, search_service
from medatlas.search.type.hybrid import Contribution, HybridHit
from medatlas.search.type.search import DocumentRef, PassageHit, PassageResults
from medatlas.search.type.semantic import Coverage

DB = cast(Database, object())  # never used: every search below is a fake
SUBJECTS = [uuid4()]
EMBEDDER = FakeEmbedder()


def _hit(version_id: UUID, path: str = "p1", start: int = 0, end: int = 5) -> PassageHit:
    return PassageHit(
        chunk_id=uuid4(),
        score=1.0,
        text="x" * (end - start),
        highlights=(),
        matched_terms=(),
        segment_id=uuid4(),
        segment_path=path,
        segment_ordinal=0,
        start_offset=start,
        end_offset=end,
        document=DocumentRef(
            document_id=uuid4(),
            version_id=version_id,
            version_number=1,
            file_name="n.txt",
            document_type="note",
            document_date=None,
        ),
    )


def test_semantic_and_hybrid_search_are_asked_in_the_words_form_only() -> None:
    asked = retrieval_eval._asked(("keyword", "semantic", "hybrid"), MODES)
    assert asked == [
        ("keyword", "phrase"),
        ("keyword", "words"),
        ("semantic", "words"),
        ("hybrid", "words"),
    ]


def test_by_default_only_keyword_search_is_asked_in_both_forms_as_in_m11() -> None:
    assert retrieval_eval._asked(("keyword",), MODES) == [
        ("keyword", "phrase"),
        ("keyword", "words"),
    ]


def test_semantic_and_hybrid_search_need_an_embedder() -> None:
    with pytest.raises(RetrievalEvalError):
        retrieval_eval._require_complete_embeddings(DB, SUBJECTS, None, 0)
    with pytest.raises(RetrievalEvalError):
        retrieval_eval._passages(DB, SUBJECTS, "fever", "semantic", None)
    with pytest.raises(RetrievalEvalError):
        retrieval_eval._passages(DB, SUBJECTS, "fever", "hybrid", None)


@pytest.mark.parametrize(
    ("embedded", "not_embedded", "passages", "accepted"),
    [
        (0, 0, 0, False),  # nothing embedded
        (3, 1, 4, False),  # one passage not embedded
        (0, 4, 4, False),
        (4, 0, 4, True),
        (4, 0, 5, False),  # all embedded, but not the passages the report counts
        (4, 0, 3, False),
    ],
)
def test_the_run_is_refused_unless_the_passages_counted_are_all_embedded(
    monkeypatch: pytest.MonkeyPatch,
    embedded: int,
    not_embedded: int,
    passages: int,
    accepted: bool,
) -> None:
    monkeypatch.setattr(
        multi_subject_search,
        "coverage_of",
        lambda _db, _subjects, _embedder: Coverage(embedded=embedded, not_embedded=not_embedded),
    )
    if accepted:
        assert retrieval_eval._require_complete_embeddings(DB, SUBJECTS, EMBEDDER, passages) == 4
    else:
        with pytest.raises(RetrievalEvalError, match=r"not all embedded|not the passages"):
            retrieval_eval._require_complete_embeddings(DB, SUBJECTS, EMBEDDER, passages)


def test_each_method_is_dispatched_to_its_own_search_at_the_depth_of_the_harness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    version = uuid4()
    keyword, meaning, fused = _hit(version), _hit(version), _hit(version)
    calls: list[tuple[str, Any]] = []

    def search_passages(_db: Any, subjects: Any, text: str, *, limit: int) -> PassageResults:
        calls.append(("keyword", (subjects, text, limit)))
        return PassageResults(items=[keyword], total=1)

    def by_meaning(
        _db: Any, subjects: Any, text: str, *, limit: int, embedder: Any
    ) -> PassageResults:
        calls.append(("semantic", (subjects, text, limit, embedder)))
        return PassageResults(items=[meaning], total=1)

    def hybrid(
        _db: Any, subjects: Any, text: str, *, limit: int, embedder: Any
    ) -> multi_subject_search.HybridPassages:
        calls.append(("hybrid", (subjects, text, limit, embedder)))
        item = HybridHit(passage=fused, score=0.1, contributions=(Contribution("keyword", 1, 0.5),))
        return multi_subject_search.HybridPassages(items=[item], total=1)

    monkeypatch.setattr(search_service, "search_passages", search_passages)
    monkeypatch.setattr(multi_subject_search, "search_subjects_by_meaning", by_meaning)
    monkeypatch.setattr(multi_subject_search, "search_subjects_hybrid", hybrid)
    depth = retrieval_eval.DEPTH
    assert retrieval_eval._passages(DB, SUBJECTS, "q", "keyword", None) == [keyword]
    assert retrieval_eval._passages(DB, SUBJECTS, "q", "semantic", EMBEDDER) == [meaning]
    assert retrieval_eval._passages(DB, SUBJECTS, "q", "hybrid", EMBEDDER) == [fused]
    assert calls == [
        ("keyword", (SUBJECTS, "q", depth)),
        ("semantic", (SUBJECTS, "q", depth, EMBEDDER)),
        ("hybrid", (SUBJECTS, "q", depth, EMBEDDER)),
    ]


def _evaluated(
    monkeypatch: pytest.MonkeyPatch, methods: Any, embedder: Any, *, check: bool = False
) -> RetrievalReport:
    version = uuid4()
    query = LabelledQuery(
        kind="conditions", words="edema", relevant={Place("note-a", "p1"): ((0, 5),)}
    )
    relevant, other = _hit(version, "p1", 0, 5), _hit(version, "p9", 0, 5)
    answers = {"keyword": [relevant], "semantic": [], "hybrid": [other, relevant]}
    monkeypatch.setattr(retrieval_eval, "documents_by_key", lambda *_a: {version: "note-a"})
    monkeypatch.setattr(retrieval_eval, "labelled_queries", lambda _documents: [query])
    monkeypatch.setattr(retrieval_eval, "_passage_count", lambda *_a: 140)
    if not check:  # the check itself is tested below, with the coverage faked
        monkeypatch.setattr(retrieval_eval, "_require_complete_embeddings", lambda *_a: 140)
    monkeypatch.setattr(
        retrieval_eval, "_passages", lambda _db, _subjects, _text, method, _e: answers[method]
    )
    golden = cast(GoldenFile, SimpleNamespace(documents=[], name="synthetic-x", version=1))
    return retrieval_eval.evaluate(DB, SUBJECTS, golden, methods=methods, embedder=embedder)


def test_the_default_report_is_keyword_search_alone_as_it_was(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = _evaluated(monkeypatch, ("keyword",), None)
    assert [(m.method, m.mode) for m in report.modes] == [
        ("keyword", "phrase"),
        ("keyword", "words"),
    ]
    assert report.embedded_passages is None
    assert report.embedder_model is None
    lines = retrieval_eval.format_report(report)
    assert lines[0] == "retrieval baseline: synthetic-x v1 (1 documents, 140 passages, 1 queries)"
    assert lines[1] == "mode phrase"
    assert lines[4] == "mode words"  # after the line of `all` and one of the kind
    assert "exact-keyword baseline" in lines[-1]
    assert not any("embedded" in line for line in lines)


def test_every_method_is_scored_on_its_own_answers_and_the_report_says_which(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = _evaluated(monkeypatch, ("keyword", "semantic", "hybrid"), EMBEDDER)
    by_method = {m.method: m for m in report.modes if m.mode == "words"}
    assert by_method["keyword"].overall.mrr == 1.0  # the relevant passage came first
    assert by_method["semantic"].overall.mrr == 0.0
    assert by_method["semantic"].overall.no_hit == 1  # nothing relevant in what it returned
    assert by_method["hybrid"].overall.mrr == 0.5  # an irrelevant passage came first
    assert report.embedded_passages == 140
    assert report.embedder_model == EMBEDDER.model
    lines = retrieval_eval.format_report(report)
    assert "embedded: 140 of 140 passages" in lines
    assert "mode words, semantic" in lines
    assert "mode words, hybrid" in lines
    assert "mode words" in lines  # keyword's line is unchanged
    assert "test-only embedder" in lines[-1]
    assert "exact-keyword baseline" not in lines[-1]


def test_a_report_of_one_method_has_no_embedding_line() -> None:
    metrics = Metrics(queries=1, recall={1: 1.0, 5: 1.0, 10: 1.0}, mrr=1.0, no_hit=0)
    report = RetrievalReport(
        dataset="d",
        version=1,
        documents=1,
        passages=2,
        queries=1,
        modes=(ModeReport(mode="words", overall=metrics, by_kind={}),),
    )
    assert report.modes[0].method == "keyword"
    assert not any("embedded" in line for line in retrieval_eval.format_report(report))


def _coverage_of(monkeypatch: pytest.MonkeyPatch, embedded: int, not_embedded: int) -> None:
    monkeypatch.setattr(
        multi_subject_search,
        "coverage_of",
        lambda _db, _subjects, _embedder: Coverage(embedded=embedded, not_embedded=not_embedded),
    )


def test_the_report_counts_the_passages_that_the_embeddings_cover(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _coverage_of(monkeypatch, embedded=140, not_embedded=0)
    report = _evaluated(monkeypatch, ("keyword", "semantic"), EMBEDDER, check=True)
    assert report.passages == 140
    assert report.embedded_passages == 140


def test_a_run_whose_embeddings_cover_other_passages_than_the_report_counts_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The scan reads the latest chunk run of each version, the count reads every chunk: if the two
    populations differ the methods would be asked about passages the report does not count."""
    _coverage_of(monkeypatch, embedded=139, not_embedded=0)
    with pytest.raises(RetrievalEvalError, match="not the passages"):
        _evaluated(monkeypatch, ("hybrid",), EMBEDDER, check=True)


def test_keyword_search_alone_asks_neither_for_the_coverage_nor_for_an_embedder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def coverage(*_args: Any) -> Coverage:
        raise AssertionError("the coverage is read for semantic and hybrid search only")

    monkeypatch.setattr(multi_subject_search, "coverage_of", coverage)
    report = _evaluated(monkeypatch, ("keyword",), None, check=True)
    assert report.embedded_passages is None
    assert report.embedder_model is None


@pytest.mark.parametrize(
    "methods",
    [("semantic",), ("hybrid",), ("keyword", "semantic"), ("keyword", "semantic", "hybrid")],
)
def test_a_method_that_searches_by_meaning_is_never_answered_by_another_method(
    monkeypatch: pytest.MonkeyPatch, methods: tuple[Method, ...]
) -> None:
    """Without an embedder the run is refused before any query: nothing falls back to keyword."""
    asked: list[str] = []

    def passages(*_args: Any) -> list[PassageHit]:
        asked.append("a query was asked")
        return []

    monkeypatch.setattr(retrieval_eval, "documents_by_key", lambda *_a: {})
    monkeypatch.setattr(retrieval_eval, "_passage_count", lambda *_a: 0)
    monkeypatch.setattr(retrieval_eval, "_passages", passages)
    golden = cast(GoldenFile, SimpleNamespace(documents=[], name="synthetic-x", version=1))
    with pytest.raises(RetrievalEvalError, match="need an embedder"):
        retrieval_eval.evaluate(DB, SUBJECTS, golden, methods=methods, embedder=None)
    assert asked == []
