"""The retrieval evaluation's pure parts: queries made from a key, and scoring (ADR-0024, D6)."""

import pytest

from medatlas.evaluation.service.retrieval_eval import (
    format_report,
    labelled_queries,
    mode_report,
    score_query,
)
from medatlas.evaluation.type.retrieval import (
    CUTOFFS,
    LabelledQuery,
    Metrics,
    Place,
    RetrievalReport,
)
from medatlas.extraction.type.golden import (
    ExpectedCondition,
    ExpectedMedication,
    ExpectedTime,
    GoldenDocument,
)

ALL_KINDS = ["conditions", "observations", "medications", "procedures", "events"]


def _doc(
    key: str,
    text: str,
    *,
    conditions: tuple[tuple[str, str], ...] = (),
    medications: tuple[tuple[str, str], ...] = (),
) -> GoldenDocument:
    return GoldenDocument.model_validate(
        {
            "key": key,
            "purpose": "test",
            "media_type": "text/plain",
            "text": text,
            "annotated": ALL_KINDS,
            "expected": [
                ExpectedCondition(
                    quote=quote,
                    condition=words,
                    polarity="affirmed",
                    experiencer="subject",
                    modality="actual",
                    certainty="stated",
                ).model_dump()
                for quote, words in conditions
            ],
            "expected_medications": [
                ExpectedMedication(
                    quote=quote, substance=words, time=ExpectedTime(basis="not_stated")
                ).model_dump()
                for quote, words in medications
            ],
        }
    )


A = _doc(
    "doc-a",
    "Patient has hypertension.\n\nTakes metformin 500 mg daily.",
    conditions=(("Patient has hypertension", "hypertension"),),
    medications=(("metformin 500 mg daily", "metformin"),),
)
B = _doc(
    "doc-b",
    "Known HYPERTENSION  noted.\n\nNo other issues.",
    conditions=(("Known HYPERTENSION  noted", "HYPERTENSION"),),
)


def test_a_query_is_the_words_the_key_gives_a_statement() -> None:
    queries = labelled_queries([B, A])
    assert [(q.kind, q.words) for q in queries] == [
        ("conditions", "hypertension"),
        ("medications", "metformin"),
    ]


def test_words_that_differ_only_in_case_or_spacing_are_the_same_query_with_every_place() -> None:
    (condition, medication) = labelled_queries([A, B])
    assert set(condition.relevant) == {Place("doc-a", "p1"), Place("doc-b", "p1")}
    assert set(medication.relevant) == {Place("doc-a", "p2")}


def test_a_place_keeps_the_character_range_of_the_quote() -> None:
    (condition, _) = labelled_queries([A])
    ((start, end),) = condition.relevant[Place("doc-a", "p1")]
    assert A.text.split("\n\n")[0][start:end] == "Patient has hypertension"


def test_the_phrase_to_search_is_quoted_or_plain_and_never_carries_a_quote_of_its_own() -> None:
    query = LabelledQuery(kind="conditions", words='say "hi"  there', relevant={})
    assert query.text("phrase") == '"say hi there"'
    assert query.text("words") == "say hi there"


def _query(places: dict[Place, tuple[tuple[int, int], ...]]) -> LabelledQuery:
    return LabelledQuery(kind="conditions", words="x", relevant=places)


P1, P2, P3 = (Place("d", f"p{n}") for n in (1, 2, 3))
WHOLE = ((0, 100),)


def test_a_query_is_scored_by_the_rank_of_its_first_relevant_passage() -> None:
    query = _query({P1: WHOLE, P2: WHOLE})
    score = score_query(query, [(P3, 0, 10), (P1, 0, 10), (P2, 0, 10)])
    assert score.first_rank == 2
    assert score.found_at == {1: 0, 5: 2, 10: 2}


def test_a_query_that_finds_nothing_relevant_has_no_rank() -> None:
    score = score_query(_query({P1: WHOLE}), [(P2, 0, 10), (P3, 0, 10)])
    assert score.first_rank is None
    assert score.found_at == {1: 0, 5: 0, 10: 0}


def test_a_passage_counts_only_if_it_overlaps_a_range_the_key_gave() -> None:
    query = _query({P1: ((50, 60),)})
    assert score_query(query, [(P1, 0, 50)]).first_rank is None  # ends where the quote starts
    assert score_query(query, [(P1, 59, 80)]).first_rank == 1
    assert score_query(query, [(P1, 55, 56)]).first_rank == 1


def test_a_place_found_twice_counts_once() -> None:
    query = _query({P1: ((0, 5), (20, 30))})
    score = score_query(query, [(P1, 0, 10), (P1, 15, 40)])
    assert score.found_at[10] == 1


def test_recall_divides_by_the_smaller_of_the_cutoff_and_the_places() -> None:
    many = _query({Place("d", f"p{n}"): WHOLE for n in range(30)})
    scores = [score_query(many, [(Place("d", f"p{n}"), 0, 1) for n in range(10)])]
    report = mode_report("phrase", scores)
    assert report.overall.recall == {1: 1.0, 5: 1.0, 10: 1.0}  # 10 results of 30 places: full marks
    few = _query({P1: WHOLE, P2: WHOLE})
    report = mode_report("phrase", [score_query(few, [(P1, 0, 1)])])
    assert report.overall.recall == {1: 1.0, 5: 0.5, 10: 0.5}


def test_the_report_averages_over_queries_and_counts_those_that_found_nothing() -> None:
    first = score_query(_query({P1: WHOLE}), [(P1, 0, 1)])
    second = score_query(_query({P2: WHOLE}), [(P3, 0, 1), (P2, 0, 1)])
    third = score_query(_query({P3: WHOLE}), [])
    overall = mode_report("words", [first, second, third]).overall
    assert overall.queries == 3
    assert overall.no_hit == 1
    assert overall.mrr == pytest.approx((1 + 0.5 + 0) / 3)
    assert overall.recall[1] == pytest.approx(1 / 3)
    assert overall.recall[10] == pytest.approx(2 / 3)


def test_the_report_is_split_by_kind() -> None:
    cond = score_query(_query({P1: WHOLE}), [(P1, 0, 1)])
    med = score_query(
        LabelledQuery(kind="medications", words="m", relevant={P2: WHOLE}), [(P3, 0, 1)]
    )
    report = mode_report("phrase", [cond, med])
    assert set(report.by_kind) == {"conditions", "medications"}
    assert report.by_kind["conditions"].mrr == 1.0
    assert report.by_kind["medications"].no_hit == 1


def test_the_printed_report_has_counts_and_rates_and_no_words_from_a_query() -> None:
    metrics = Metrics(queries=2, recall=dict.fromkeys(CUTOFFS, 0.5), mrr=0.25, no_hit=1)
    report = RetrievalReport(
        dataset="synthetic-seed1-6x4-noise0",
        version=1,
        documents=24,
        passages=140,
        queries=2,
        modes=(mode_report("phrase", []),),
    )
    lines = format_report(report)
    assert lines[0].startswith("retrieval baseline: synthetic-seed1-6x4-noise0 v1 (24 documents")
    assert lines[-1].startswith("note: the queries are the answer key's own words")
    assert metrics.no_hit == 1
