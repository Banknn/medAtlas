"""Search by both methods over HTTP (ADR-0025 D7 to D9; the Owner's S5 decisions D-01 to D-08).

What must hold: `mode=hybrid` is answered in hybrid mode (it is no longer the interim 500), also
when one of the two lists is empty; every hit says `hybrid` and has `contributions`, keyword first,
each with its method's own rank and own score; a hit the keyword method placed carries `highlights`
and `matched_terms`, and a hit only meaning placed has **neither key at all**; `passages.total`
counts distinct passages; the facts list is the keyword list and a fact hit is always `keyword`;
the refusals keep their order and their codes and nothing is answered in another mode; keyword and
semantic answers are what they were; and a phrase and a text are never written to a log.
"""

import logging
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from medatlas.ai.type.embedding import Embeddings
from medatlas.ai.type.provider import ProviderFailure
from medatlas.platform.logging import JsonFormatter
from tests.api.helpers import API, search
from tests.api.test_semantic_search import Stub, _prepared, _unembedded_chunk_of
from tests.db.helpers import new_embed_run, new_embedding

MODEL = "fake-char-pattern@1"
HIT_KEYS = {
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


def _both(client: TestClient, subject_id: str, q: str, **params: Any) -> dict[str, Any]:
    response = search(client, subject_id, q, mode="hybrid", **params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- the answer ---------------------------------------------------------------------------------


def test_the_hybrid_mode_is_answered_and_is_not_the_interim_error(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    response = search(app_client, subject, "hypertension", mode="hybrid")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json()["subject_id"] == subject


def test_the_passages_carry_the_coverage_the_embedder_and_test_only_like_semantic_mode(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    passages = _both(app_client, subject, "hypertension")["passages"]
    assert set(passages) == {"items", "total", "truncated", "coverage", "embedder", "test_only"}
    assert passages["embedder"] == {"provider": "fake-embedding", "model": MODEL}
    assert passages["test_only"] is True
    assert passages["coverage"]["not_embedded"] == 0
    assert passages["coverage"]["embedded"] > 1


def test_every_hit_says_hybrid_has_contributions_and_orders_by_the_combined_score(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    items = _both(app_client, subject, "hypertension")["passages"]["items"]
    assert len(items) > 1
    assert {hit["method"] for hit in items} == {"hybrid"}
    assert all(hit["contributions"] for hit in items)
    scores = [hit["score"] for hit in items]
    assert scores == sorted(scores, reverse=True)
    for hit in items:
        methods = [c["method"] for c in hit["contributions"]]
        assert methods in (["keyword"], ["semantic"], ["keyword", "semantic"])
        assert all(set(c) == {"method", "rank", "score"} for c in hit["contributions"])
        assert all(c["rank"] >= 1 for c in hit["contributions"])


def test_a_hit_the_keyword_method_placed_has_its_words_and_one_only_meaning_placed_has_neither_key(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    items = _both(app_client, subject, "hypertension")["passages"]["items"]
    by_keyword = [h for h in items if any(c["method"] == "keyword" for c in h["contributions"])]
    by_meaning = [h for h in items if all(c["method"] == "semantic" for c in h["contributions"])]
    assert by_keyword
    assert by_meaning
    for hit in by_keyword:
        assert set(hit) == HIT_KEYS | {"highlights", "matched_terms"}
        assert hit["matched_terms"] == ["hypertension"]
        start, end = hit["highlights"][0]["start"], hit["highlights"][0]["end"]
        assert hit["text"][start:end].lower() == "hypertension"
    for hit in by_meaning:
        assert set(hit) == HIT_KEYS  # omitted: not empty lists, not null
        assert "highlights" not in hit
        assert "matched_terms" not in hit


def test_the_keyword_placed_hit_is_also_placed_by_meaning_and_comes_first(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    first = _both(app_client, subject, "hypertension")["passages"]["items"][0]
    assert [c["method"] for c in first["contributions"]] == ["keyword", "semantic"]
    assert first["contributions"][0]["rank"] == 1


def test_a_contribution_has_the_score_its_own_mode_gives(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    keyword = search(app_client, subject, "hypertension").json()["passages"]["items"]
    meaning = search(app_client, subject, "hypertension", mode="semantic").json()["passages"][
        "items"
    ]
    own = {("keyword", h["chunk_id"]): h["score"] for h in keyword}
    own |= {("semantic", h["chunk_id"]): h["score"] for h in meaning}
    for hit in _both(app_client, subject, "hypertension")["passages"]["items"]:
        for contribution in hit["contributions"]:
            assert contribution["score"] == own[(contribution["method"], hit["chunk_id"])]


def test_total_counts_distinct_passages_and_truncated_says_the_list_was_cut(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    whole = _both(app_client, subject, "hypertension")["passages"]
    assert whole["total"] == len(whole["items"]) == whole["coverage"]["embedded"]
    assert whole["truncated"] is False
    cut = _both(app_client, subject, "hypertension", limit=1)["passages"]
    assert len(cut["items"]) == 1
    assert cut["total"] == whole["total"]
    assert cut["truncated"] is True
    assert cut["items"][0] == whole["items"][0]


def test_the_facts_are_the_keyword_facts_and_a_fact_hit_is_always_keyword(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    keyword = search(app_client, subject, "hypertension").json()["facts"]
    both = _both(app_client, subject, "hypertension")["facts"]
    assert keyword["total"] >= 1
    assert both == keyword
    assert {hit["method"] for hit in both["items"]} == {"keyword"}


# --- one list empty is still a hybrid answer (D-07) -----------------------------------------------


def test_with_nothing_embedded_the_answer_is_the_keyword_list_in_hybrid_form(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, embed=False, extract=False)
    passages = _both(app_client, subject, "hypertension")["passages"]
    assert passages["coverage"]["embedded"] == 0
    assert passages["coverage"]["not_embedded"] > 0
    assert passages["items"]
    for hit in passages["items"]:
        assert hit["method"] == "hybrid"
        assert [c["method"] for c in hit["contributions"]] == ["keyword"]
        assert "highlights" in hit
    assert passages["total"] == len(passages["items"])


def test_with_no_match_the_answer_is_the_semantic_list_in_hybrid_form(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, extract=False)
    passages = _both(app_client, subject, "zzzzzz")["passages"]
    assert passages["items"]
    for hit in passages["items"]:
        assert [c["method"] for c in hit["contributions"]] == ["semantic"]
        assert "highlights" not in hit
        assert "matched_terms" not in hit
    assert passages["total"] == passages["coverage"]["embedded"]


def test_with_neither_a_match_nor_an_embedding_the_answer_is_empty_and_says_what_is_missing(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, embed=False, extract=False)
    passages = _both(app_client, subject, "zzzzzz")["passages"]
    assert (passages["items"], passages["total"], passages["truncated"]) == ([], 0, False)
    assert passages["coverage"]["embedded"] == 0
    assert passages["coverage"]["not_embedded"] > 0


# --- the other modes are what they were -----------------------------------------------------------


def test_keyword_and_semantic_answers_carry_no_field_of_the_hybrid_answer(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    keyword = search(app_client, subject, "hypertension").json()
    assert set(keyword["passages"]) == {"items", "total", "truncated"}
    assert all("contributions" not in hit for hit in keyword["passages"]["items"])
    assert {hit["method"] for hit in keyword["passages"]["items"]} == {"keyword"}
    meaning = search(app_client, subject, "hypertension", mode="semantic").json()
    assert {hit["method"] for hit in meaning["passages"]["items"]} == {"semantic"}
    for hit in meaning["passages"]["items"]:
        assert "contributions" not in hit
        assert hit["highlights"] == []  # semantic mode keeps its empty lists (S4)
        assert hit["matched_terms"] == []
    assert search(app_client, subject, "hypertension", mode="keyword").json() == keyword


# --- refusals, in the order of D9, and no silent fallback ---------------------------------------


@pytest.mark.parametrize("phrase", ['"chest pain"', "fever or cough", "-fever", "--fever"])
def test_an_operator_is_refused_and_the_embedder_is_not_asked(
    app_client: TestClient, phrase: str
) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    stub = Stub(lambda request: ProviderFailure("unavailable"))
    app.state.embedder = stub
    response = search(app_client, subject, phrase, mode="hybrid")
    assert (response.status_code, response.json()["code"]) == (422, "operators_not_supported")
    assert stub.calls == 0


def test_the_operator_check_precedes_the_subject_and_the_range_check_precedes_the_operator(
    app_client: TestClient,
) -> None:
    unknown = "00000000-0000-0000-0000-000000000000"
    refused = search(app_client, unknown, '"fever"', mode="hybrid")
    assert (refused.status_code, refused.json()["code"]) == (422, "operators_not_supported")
    missing = search(app_client, unknown, "fever", mode="hybrid")
    assert (missing.status_code, missing.json()["code"]) == (404, "subject_not_found")
    inverted = search(
        app_client, unknown, '"fever"', mode="hybrid", date_from="2024-05-01", date_to="2024-01-01"
    )
    assert (inverted.status_code, inverted.json()["code"]) == (422, "invalid_date_range")


@pytest.mark.parametrize("phrase", ["   ", "!!!"])
def test_a_phrase_with_no_word_is_refused_before_the_embedder(
    app_client: TestClient, phrase: str
) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    stub = Stub(lambda request: ProviderFailure("unavailable"))
    app.state.embedder = stub
    response = search(app_client, subject, phrase, mode="hybrid")
    assert response.status_code == 422
    assert response.json()["code"] in {"invalid_query", "validation_error"}
    assert stub.calls == 0


def test_a_phrase_whose_vector_is_all_zero_is_not_embeddable_and_keyword_does_not_answer(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, extract=False)
    response = search(app_client, subject, "l6", mode="hybrid")
    assert (response.status_code, response.json()["code"]) == (422, "phrase_not_embeddable")
    assert "passages" not in response.json()
    assert "l6" not in response.text


def test_an_embedder_that_cannot_answer_is_503_and_nothing_is_answered_by_keyword(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    app.state.embedder = Stub(lambda request: ProviderFailure("unavailable"))
    response = search(app_client, subject, "hypertension", mode="hybrid")
    assert (response.status_code, response.json()["code"]) == (503, "embedder_unavailable")
    assert "passages" not in response.json()
    assert "hypertension" not in response.text


def test_a_vector_outside_the_norm_band_is_503_not_422(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    app.state.embedder = Stub(
        lambda request: Embeddings(
            vectors=tuple((1e101,) + (0.0,) * 255 for _ in request.texts),
            model=MODEL,
            dimension=256,
        )
    )
    response = search(app_client, subject, "hypertension", mode="hybrid")
    assert (response.status_code, response.json()["code"]) == (503, "embedder_unavailable")


def test_the_limit_has_the_same_bounds_in_every_mode(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    for limit in (0, 101):
        assert search(app_client, subject, "pain", mode="hybrid", limit=limit).status_code == 422


@pytest.mark.parametrize(
    "vector",
    [[1e-200] + [0.0] * 255, [1.0, 2.0, 3.0]],
    ids=["norm below the band", "another length"],
)
def test_a_stored_vector_that_cannot_be_compared_is_the_generic_500_in_this_mode_too(
    app_client: TestClient, vector: list[float]
) -> None:
    _, subject = _prepared(app_client, extract=False)
    version_id, chunk_run_id, chunk_id = _unembedded_chunk_of(app_client, subject)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    with app.state.db.transaction() as conn:
        embed_run = new_embed_run(conn, version_id, chunk_run_id, status="succeeded")  # type: ignore[arg-type]
        new_embedding(conn, embed_run, chunk_id, chunk_run_id, vector=vector)  # type: ignore[arg-type]
    response = search(app_client, subject, "hypertension", mode="hybrid")
    assert response.status_code == 500
    body = response.json()
    assert (body["code"], body["title"]) == ("internal_error", "Internal server error")
    for leaked in ("1e-200", chunk_id, "norm", "dimension", "vector"):
        assert leaked not in response.text
    assert search(app_client, subject, "hypertension").status_code == 200  # keyword reads no vector


def test_an_unknown_subject_is_not_found(app_client: TestClient) -> None:
    response = search(app_client, "00000000-0000-0000-0000-000000000000", "pain", mode="hybrid")
    assert (response.status_code, response.json()["code"]) == (404, "subject_not_found")


# --- what is written to a log ---------------------------------------------------------------------


def test_the_phrase_and_the_text_are_never_written_to_a_log(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    sentinel = "ZQXJSENTINELWORD"
    note = f"Synthetic note.\n\nThe {sentinel} appears here in the text.".encode()
    with caplog.at_level(logging.DEBUG):
        _, subject = _prepared(app_client, note=note, extract=False)
        body = _both(app_client, subject, sentinel.lower())
        refused = search(app_client, subject, f'"{sentinel}"', mode="hybrid")
        app: FastAPI = app_client.app  # type: ignore[assignment]
        app.state.embedder = Stub(lambda request: ProviderFailure("unavailable"))
        unavailable = search(app_client, subject, sentinel.lower(), mode="hybrid")
    logged = "\n".join(
        JsonFormatter().format(r) for r in caplog.records if r.name.startswith("medatlas")
    )
    assert body["passages"]["total"] > 0
    assert (refused.status_code, unavailable.status_code) == (422, 503)
    assert sentinel not in logged
    assert sentinel.lower() not in logged
    assert sentinel in str(body)  # the one place it is meant to be


def test_the_contract_lists_the_hybrid_mode_and_its_variant(app_client: TestClient) -> None:
    app: FastAPI = app_client.app  # type: ignore[assignment]
    spec = app.openapi()
    operation = spec["paths"][f"{API}/subjects/{{subject_id}}/search"]["get"]
    (mode,) = [p for p in operation["parameters"] if p["name"] == "mode"]
    assert mode["schema"]["enum"] == ["keyword", "semantic", "hybrid"]
