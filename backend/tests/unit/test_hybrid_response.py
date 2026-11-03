"""The shapes of the three answers of a search and of the contract (ADR-0025 D9; S5 D-04, D-08).

No database. The answers are built from domain objects and sent through a throwaway route that has
the real `SearchResponse` as its response model, so what FastAPI serialises is what is asserted: the
keyword answer is what M11 gave, the semantic answer adds three fields to `passages`, and the hybrid
answer's hits all carry `contributions`, and carry `highlights` and `matched_terms` only when
the keyword method placed them (omitted, never empty lists, for a passage that only the semantic
method placed).
"""

from typing import Any, Literal
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from medatlas.ai.client.fake_embedder import MODEL, PROVIDER_NAME, FakeEmbedder
from medatlas.app import create_app
from medatlas.platform.config import Settings
from medatlas.search.controller.search_controller import hybrid_search_response
from medatlas.search.type.hybrid import Contribution, HybridHit, HybridResults
from medatlas.search.type.search import (
    DocumentRef,
    EmbeddedCoverageResponse,
    EmbedderResponse,
    FactResults,
    FactResultsResponse,
    Highlight,
    PassageHit,
    PassageHitResponse,
    PassageResultsResponse,
    SearchDocumentResponse,
    SearchResponse,
    SemanticPassageResultsResponse,
)
from medatlas.search.type.semantic import Coverage


def uid(n: int) -> UUID:
    return UUID(int=n)


def document() -> DocumentRef:
    return DocumentRef(
        document_id=uid(900),
        version_id=uid(901),
        version_number=1,
        file_name="note.txt",
        document_type="note",
        document_date=None,
    )


def passage(
    n: int, *, highlights: tuple[Highlight, ...] = (), terms: tuple[str, ...] = ()
) -> PassageHit:
    return PassageHit(
        chunk_id=uid(n),
        score=0.0,
        text=f"Passage {n} about chest pain.",
        highlights=highlights,
        matched_terms=terms,
        segment_id=uid(700 + n),
        segment_path=f"p{n}",
        segment_ordinal=n,
        start_offset=0,
        end_offset=20,
        document=document(),
    )


def hybrid_results() -> HybridResults:
    return HybridResults(
        items=[
            # placed by both methods: carries words
            HybridHit(
                passage=passage(1, highlights=(Highlight(start=0, end=7),), terms=("passage",)),
                score=float(1 / 61 + 1 / 62),
                contributions=(
                    Contribution("keyword", 1, 0.42),
                    Contribution("semantic", 2, 0.912345),
                ),
            ),
            # placed only by the keyword method: carries words, one contribution
            HybridHit(
                passage=passage(2, highlights=(Highlight(start=8, end=9),), terms=("2",)),
                score=1 / 62,
                contributions=(Contribution("keyword", 2, 0.30),),
            ),
            # placed only by the semantic method: no words at all
            HybridHit(
                passage=passage(3),
                score=1 / 63,
                contributions=(Contribution("semantic", 3, 0.5),),
            ),
        ],
        total=5,
        facts=FactResults(items=[], total=0),
        coverage=Coverage(embedded=7, not_embedded=1),
    )


def serialised(response: SearchResponse) -> dict[str, Any]:
    """What FastAPI sends for this response object, through the real response model."""
    app = FastAPI()

    @app.get("/x", response_model=SearchResponse)
    def route() -> SearchResponse:
        return response

    body: dict[str, Any] = TestClient(app).get("/x").json()
    return body


def hit_response(method: Literal["keyword", "semantic"]) -> PassageHitResponse:
    return PassageHitResponse(
        chunk_id=uid(1),
        method=method,
        score=0.42,
        text="Passage 1.",
        highlights=[],
        matched_terms=[],
        segment_id=uid(701),
        segment_path="p1",
        segment_ordinal=1,
        start_offset=0,
        end_offset=10,
        document=SearchDocumentResponse(
            document_id=uid(900),
            version_id=uid(901),
            version_number=1,
            file_name="note.txt",
            document_type="note",
            document_date=None,
        ),
    )


def keyword_response() -> SearchResponse:
    return SearchResponse(
        subject_id=uid(5),
        passages=PassageResultsResponse(items=[hit_response("keyword")], total=1, truncated=False),
        facts=FactResultsResponse(items=[], total=0, truncated=False),
    )


# --- the three answers keep their own shapes ----------------------------------------


def test_the_keyword_answer_is_what_m11_gave_and_has_no_field_of_the_other_modes() -> None:
    body = serialised(keyword_response())
    assert set(body["passages"]) == {"items", "total", "truncated"}
    (hit,) = body["passages"]["items"]
    assert hit["method"] == "keyword"
    assert "contributions" not in hit


def test_the_semantic_answer_has_three_more_fields_and_its_hits_are_unchanged() -> None:
    semantic = SearchResponse(
        subject_id=uid(5),
        passages=SemanticPassageResultsResponse(
            items=[hit_response("semantic")],
            total=1,
            truncated=False,
            coverage=EmbeddedCoverageResponse(embedded=1, not_embedded=0),
            embedder=EmbedderResponse(provider=PROVIDER_NAME, model=MODEL),
            test_only=True,
        ),
        facts=FactResultsResponse(items=[], total=0, truncated=False),
    )
    body = serialised(semantic)
    assert set(body["passages"]) == {
        "items",
        "total",
        "truncated",
        "coverage",
        "embedder",
        "test_only",
    }
    (hit,) = body["passages"]["items"]
    assert hit["method"] == "semantic"
    assert hit["highlights"] == []  # semantic mode's own hits keep their empty lists (S4)
    assert hit["matched_terms"] == []
    assert "contributions" not in hit


def test_the_hybrid_answer_has_the_fields_of_the_semantic_answer() -> None:
    response = hybrid_search_response(uid(5), hybrid_results(), FakeEmbedder())
    passages = serialised(response)["passages"]
    assert set(passages) == {"items", "total", "truncated", "coverage", "embedder", "test_only"}
    assert passages["coverage"] == {"embedded": 7, "not_embedded": 1}
    assert passages["embedder"] == {"provider": PROVIDER_NAME, "model": MODEL}
    assert passages["test_only"] is True


def test_the_total_is_the_fusions_and_truncated_says_the_list_was_cut() -> None:
    passages = serialised(hybrid_search_response(uid(5), hybrid_results(), FakeEmbedder()))[
        "passages"
    ]
    assert passages["total"] == 5
    assert len(passages["items"]) == 3
    assert passages["truncated"] is True


# --- every hybrid hit has contributions; the words are there only if the keyword method placed it -


def hybrid_hits() -> list[dict[str, Any]]:
    response = hybrid_search_response(uid(5), hybrid_results(), FakeEmbedder())
    hits: list[dict[str, Any]] = serialised(response)["passages"]["items"]
    return hits


def test_every_hybrid_hit_says_hybrid_and_has_contributions() -> None:
    hits = hybrid_hits()
    assert [hit["method"] for hit in hits] == ["hybrid"] * 3
    assert all(hit["contributions"] for hit in hits)
    assert [len(hit["contributions"]) for hit in hits] == [2, 1, 1]


def test_contributions_are_method_rank_and_score_with_the_keyword_method_first() -> None:
    first, second, third = hybrid_hits()
    assert first["contributions"] == [
        {"method": "keyword", "rank": 1, "score": 0.42},
        {"method": "semantic", "rank": 2, "score": 0.912345},
    ]
    assert second["contributions"] == [{"method": "keyword", "rank": 2, "score": 0.30}]
    assert third["contributions"] == [{"method": "semantic", "rank": 3, "score": 0.5}]


def test_a_hit_the_keyword_method_placed_carries_its_words() -> None:
    first, second, _ = hybrid_hits()
    assert first["highlights"] == [{"start": 0, "end": 7}]
    assert first["matched_terms"] == ["passage"]
    assert second["highlights"] == [{"start": 8, "end": 9}]
    assert second["matched_terms"] == ["2"]


def test_a_hit_only_the_semantic_method_placed_has_no_highlights_and_no_matched_terms() -> None:
    _, _, third = hybrid_hits()
    assert "highlights" not in third  # omitted, not an empty list
    assert "matched_terms" not in third
    assert set(third) == {
        "chunk_id",
        "method",
        "score",
        "text",
        "segment_id",
        "segment_path",
        "segment_ordinal",
        "start_offset",
        "end_offset",
        "document",
        "contributions",
    }


def test_a_keyword_hit_that_matched_no_words_still_carries_its_empty_lists() -> None:
    # The keyword method placed it, so the fields are part of the hit even if no range was found.
    results = hybrid_results()
    results.items[1] = HybridHit(
        passage=passage(2),
        score=1 / 62,
        contributions=(Contribution("keyword", 2, 0.30),),
    )
    hits = serialised(hybrid_search_response(uid(5), results, FakeEmbedder()))["passages"]["items"]
    assert hits[1]["highlights"] == []
    assert hits[1]["matched_terms"] == []


def test_the_hybrid_score_is_the_fused_score_as_given() -> None:
    first = hybrid_hits()[0]
    assert first["score"] == float(1 / 61 + 1 / 62)


# --- the contract ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def spec() -> dict[str, Any]:
    app = create_app(Settings(database_url="postgresql://unused@localhost/unused"))
    schema: dict[str, Any] = app.openapi()
    return schema


def test_the_mode_parameter_names_the_three_modes(spec: dict[str, Any]) -> None:
    operation = spec["paths"]["/api/v1/subjects/{subject_id}/search"]["get"]
    (mode,) = [p for p in operation["parameters"] if p["name"] == "mode"]
    assert mode["schema"]["enum"] == ["keyword", "semantic", "hybrid"]
    assert mode["schema"]["default"] == "keyword"


def test_a_fact_is_always_keyword_and_a_keyword_or_semantic_hit_never_says_hybrid(
    spec: dict[str, Any],
) -> None:
    schemas = spec["components"]["schemas"]
    assert schemas["FactHitResponse"]["properties"]["method"] == {
        "const": "keyword",
        "title": "Method",
        "type": "string",
    }
    assert schemas["PassageHitResponse"]["properties"]["method"]["enum"] == ["keyword", "semantic"]
    assert schemas["HybridPassageHitResponse"]["properties"]["method"]["const"] == "hybrid"
    only_semantic = schemas["HybridSemanticOnlyPassageHitResponse"]
    assert only_semantic["properties"]["method"]["const"] == "hybrid"


def test_the_passages_are_one_of_three_variants(spec: dict[str, Any]) -> None:
    anyof = spec["components"]["schemas"]["SearchResponse"]["properties"]["passages"]["anyOf"]
    assert [part["$ref"].rsplit("/", 1)[1] for part in anyof] == [
        "PassageResultsResponse",
        "SemanticPassageResultsResponse",
        "HybridPassageResultsResponse",
    ]


def test_the_semantic_only_hybrid_hit_has_no_word_fields_in_the_contract(
    spec: dict[str, Any],
) -> None:
    schemas = spec["components"]["schemas"]
    without = schemas["HybridSemanticOnlyPassageHitResponse"]
    with_words = schemas["HybridPassageHitResponse"]
    assert "highlights" not in without["properties"]
    assert "matched_terms" not in without["properties"]
    assert {"highlights", "matched_terms"} <= set(with_words["required"])
    for hit in (without, with_words):
        assert "contributions" in hit["required"]  # every hybrid hit has them
    items = schemas["HybridPassageResultsResponse"]["properties"]["items"]["items"]["anyOf"]
    assert [part["$ref"].rsplit("/", 1)[1] for part in items] == [
        "HybridPassageHitResponse",
        "HybridSemanticOnlyPassageHitResponse",
    ]


def test_a_contribution_is_a_method_a_rank_and_a_score(spec: dict[str, Any]) -> None:
    contribution = spec["components"]["schemas"]["ContributionResponse"]
    assert set(contribution["properties"]) == {"method", "rank", "score"}
    assert set(contribution["required"]) == {"method", "rank", "score"}
    assert contribution["properties"]["method"]["enum"] == ["keyword", "semantic"]


def test_the_hybrid_passages_carry_the_coverage_the_embedder_and_test_only(
    spec: dict[str, Any],
) -> None:
    hybrid = spec["components"]["schemas"]["HybridPassageResultsResponse"]
    assert set(hybrid["required"]) == {
        "items",
        "total",
        "truncated",
        "coverage",
        "embedder",
        "test_only",
    }
