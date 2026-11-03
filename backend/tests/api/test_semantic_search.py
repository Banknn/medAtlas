"""Search by meaning over HTTP (ADR-0025 D9; planning records 6.27 and 6.28).

What must hold: `mode=semantic` answers in that mode or is refused, and keyword mode is what M11
gave (the fields of semantic mode are not emitted in it); a hit says it was found by `semantic`,
marks no words, and carries a similarity; the response says how many passages are embedded and how
many are not, which embedder compared them, and that it is test-only; the facts list is the keyword
list in every mode and a fact hit is always `keyword`; a value that is not a mode gets the usual
validation error (`hybrid` is a mode since S5 and is tested with its own service); the refusals have
their own stable codes and never repeat the phrase; a stored vector that cannot be compared is the
generic 500 and shows nothing of the vector; and the phrase and the text are never written
to a log.
"""

import logging
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from medatlas.ai.client.fake_embedder import MODEL, PROVIDER_NAME
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.ai.type.provider import ProviderFailure
from medatlas.extraction.service import extract_stage
from medatlas.platform.logging import JsonFormatter
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    run_worker,
    search,
    start_chunk,
    start_embed,
    start_extract,
    start_parse,
)
from tests.api.test_search import ANSWER, NOTE, RECORDED_MODEL
from tests.db.helpers import new_embed_run, new_embedding
from tests.extraction_support import always


class Stub:
    """An embedder that answers as the test scripts, and counts its calls."""

    name = PROVIDER_NAME
    model = MODEL
    test_only = True

    def __init__(self, reply: Any) -> None:
        self.calls = 0
        self._reply = reply

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        self.calls += 1
        result: Embeddings | ProviderFailure = self._reply(request)
        return result


def _prepared(
    client: TestClient,
    label: str = "SYN-0001",
    note: bytes = NOTE.encode(),
    embed: bool = True,
    extract: bool = True,
) -> tuple[dict[str, Any], str]:
    """A subject with one document: assigned, parsed, extracted, chunked, and embedded."""
    subject = create_subject(client, label)
    document = created_document(client, note, "note.txt", document_type="note")
    assert assign(client, document["id"], subject["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    if extract:
        assert start_extract(client, document).status_code == 202
        stage = extract_stage.make_stage(always(ANSWER, name="replay"), model=RECORDED_MODEL)
        assert run_worker(client, stage) == 1
    assert start_chunk(client, document).status_code == 202
    assert run_worker(client) == 1
    if embed:
        assert start_embed(client, document).status_code == 202
        assert run_worker(client) == 1
    return document, subject["id"]


def _meaning(client: TestClient, subject_id: str, q: str, **params: Any) -> dict[str, Any]:
    response = search(client, subject_id, q, mode="semantic", **params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- the answer ---------------------------------------------------------------------------------


def test_a_search_by_meaning_ranks_the_passages_and_says_who_compared_them(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    body = _meaning(app_client, subject, "hypertension today")
    passages = body["passages"]
    assert set(passages) == {"items", "total", "truncated", "coverage", "embedder", "test_only"}
    assert passages["embedder"] == {"provider": PROVIDER_NAME, "model": MODEL}
    assert passages["test_only"] is True
    embedded = passages["coverage"]["embedded"]
    assert embedded > 0
    assert passages["coverage"] == {"embedded": embedded, "not_embedded": 0}
    assert passages["total"] == embedded
    assert passages["truncated"] is False
    scores = [hit["score"] for hit in passages["items"]]
    assert scores == sorted(scores, reverse=True)
    for hit in passages["items"]:
        assert hit["method"] == "semantic"
        assert hit["highlights"] == []
        assert hit["matched_terms"] == []
        assert -1.0 <= hit["score"] <= 1.0


def test_a_hit_maps_back_to_the_segment_it_was_cut_from(app_client: TestClient) -> None:
    document, subject = _prepared(app_client)
    hit = _meaning(app_client, subject, "glucose")["passages"]["items"][0]
    from_segment = app_client.get(
        f"{API}/documents/{document['id']}/versions/{document['latest_version']['id']}/segments"
    ).json()["items"]
    segment = next(s for s in from_segment if s["id"] == hit["segment_id"])
    assert segment["text"][hit["start_offset"] : hit["end_offset"]] == hit["text"]
    assert hit["document"]["version_id"] == document["latest_version"]["id"]


def test_the_list_is_cut_at_the_limit_and_says_so(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    passages = _meaning(app_client, subject, "glucose", limit=1)["passages"]
    assert len(passages["items"]) == 1
    assert passages["total"] > 1
    assert passages["truncated"] is True


def test_a_response_is_never_cached(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    response = search(app_client, subject, "glucose", mode="semantic")
    assert response.headers["cache-control"] == "private, no-store"


def test_passages_that_are_not_embedded_are_counted_and_not_returned(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, embed=False, extract=False)
    passages = _meaning(app_client, subject, "glucose")["passages"]
    assert passages["items"] == []
    assert passages["total"] == 0
    assert passages["coverage"]["embedded"] == 0
    assert passages["coverage"]["not_embedded"] > 0


# --- keyword mode is what M11 gave --------------------------------------------------------------


def test_keyword_mode_does_not_emit_the_fields_of_semantic_mode(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    by_default = search(app_client, subject, "glucose").json()
    explicit = search(app_client, subject, "glucose", mode="keyword").json()
    assert by_default == explicit
    assert set(by_default["passages"]) == {"items", "total", "truncated"}
    assert by_default["passages"]["items"]
    assert {hit["method"] for hit in by_default["passages"]["items"]} == {"keyword"}


def test_the_facts_list_is_the_keyword_list_in_every_mode(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    keyword = search(app_client, subject, "hypertension").json()["facts"]
    semantic = _meaning(app_client, subject, "hypertension")["facts"]
    assert keyword["total"] >= 1
    assert semantic == keyword
    assert {hit["method"] for hit in semantic["items"]} == {"keyword"}


# --- modes that are not available ----------------------------------------------------------------


@pytest.mark.parametrize("mode", ["Hybrid", "Semantic", "meaning", ""])
def test_a_mode_that_is_not_available_is_a_validation_error(
    app_client: TestClient, mode: str
) -> None:
    _, subject = _prepared(app_client, extract=False)
    response = search(app_client, subject, "glucose", mode=mode)
    assert (response.status_code, response.json()["code"]) == (422, "validation_error")


# --- the refusals, in the order of D9 --------------------------------------------------------


@pytest.mark.parametrize("phrase", ['"chest pain"', "fever or cough", "-fever", "--fever"])
def test_an_operator_is_refused_and_the_embedder_is_not_asked(
    app_client: TestClient, phrase: str
) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    stub = Stub(lambda request: ProviderFailure("unavailable"))
    app.state.embedder = stub
    response = search(app_client, subject, phrase, mode="semantic")
    assert (response.status_code, response.json()["code"]) == (422, "operators_not_supported")
    assert stub.calls == 0


def test_the_operator_check_precedes_the_subject(app_client: TestClient) -> None:
    unknown = "00000000-0000-0000-0000-000000000000"
    refused = search(app_client, unknown, '"fever"', mode="semantic")
    assert (refused.status_code, refused.json()["code"]) == (422, "operators_not_supported")
    missing = search(app_client, unknown, "fever", mode="semantic")
    assert (missing.status_code, missing.json()["code"]) == (404, "subject_not_found")


def test_a_range_that_ends_before_it_starts_is_refused_first(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    response = search(
        app_client,
        subject,
        '"fever"',
        mode="semantic",
        date_from="2024-05-01",
        date_to="2024-01-01",
    )
    assert (response.status_code, response.json()["code"]) == (422, "invalid_date_range")


@pytest.mark.parametrize("phrase", ["   ", "!!!"])
def test_a_phrase_with_no_word_is_refused_before_the_embedder(
    app_client: TestClient, phrase: str
) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    stub = Stub(lambda request: ProviderFailure("unavailable"))
    app.state.embedder = stub
    response = search(app_client, subject, phrase, mode="semantic")
    assert (response.status_code, response.json()["code"]) in {
        (422, "invalid_query"),
        (422, "validation_error"),
    }
    assert stub.calls == 0


def test_the_limit_has_the_same_bounds_in_every_mode(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    for limit in (0, 101):
        assert (
            search(app_client, subject, "glucose", mode="semantic", limit=limit).status_code == 422
        )


def test_an_unknown_subject_is_not_found(app_client: TestClient) -> None:
    response = search(app_client, "00000000-0000-0000-0000-000000000000", "pain", mode="semantic")
    assert (response.status_code, response.json()["code"]) == (404, "subject_not_found")


def test_a_phrase_whose_vector_is_all_zero_is_not_embeddable(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    # two characters that cancel in every bucket of the fake: a refusal of the phrase, not an outage
    response = search(app_client, subject, "l6", mode="semantic")
    assert (response.status_code, response.json()["code"]) == (422, "phrase_not_embeddable")
    assert "l6" not in response.text


def test_an_embedder_that_cannot_answer_is_503(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    app.state.embedder = Stub(lambda request: ProviderFailure("unavailable"))
    response = search(app_client, subject, "glucose", mode="semantic")
    assert (response.status_code, response.json()["code"]) == (503, "embedder_unavailable")
    assert "glucose" not in response.text


def test_an_embedder_whose_vector_is_outside_the_norm_band_is_503_not_422(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, extract=False)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    app.state.embedder = Stub(
        lambda request: Embeddings(
            vectors=tuple((1e101,) + (0.0,) * 255 for _ in request.texts),
            model=MODEL,
            dimension=256,
        )
    )
    response = search(app_client, subject, "glucose", mode="semantic")
    assert (response.status_code, response.json()["code"]) == (503, "embedder_unavailable")


def _unembedded_chunk_of(client: TestClient, subject_id: str) -> tuple[str, str, str]:
    """A second document of the subject, parsed and chunked and not embedded: the version, the
    chunk run, and one chunk of it."""
    document = created_document(client, b"Second note.\n\nNothing else.", "second.txt")
    assert assign(client, document["id"], subject_id).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    assert start_chunk(client, document).status_code == 202
    assert run_worker(client) == 1
    app: FastAPI = client.app  # type: ignore[assignment]
    version_id = document["latest_version"]["id"]
    with app.state.db.transaction() as conn:
        run = conn.execute(
            "SELECT id FROM processing_run WHERE document_version_id = %s AND stage = 'chunk'",
            (version_id,),
        ).fetchone()
        chunk = conn.execute(
            "SELECT id FROM text_chunk WHERE document_version_id = %s LIMIT 1", (version_id,)
        ).fetchone()
    assert run is not None
    assert chunk is not None
    return version_id, str(run["id"]), str(chunk["id"])


@pytest.mark.parametrize(
    "vector",
    [[1e-200] + [0.0] * 255, [1.0, 2.0, 3.0]],
    ids=["norm below the band", "another length"],
)
def test_a_stored_vector_that_cannot_be_compared_is_the_generic_500(
    app_client: TestClient, vector: list[float]
) -> None:
    _, subject = _prepared(app_client, extract=False)
    version_id, chunk_run_id, chunk_id = _unembedded_chunk_of(app_client, subject)
    app: FastAPI = app_client.app  # type: ignore[assignment]
    with app.state.db.transaction() as conn:
        embed_run = new_embed_run(conn, version_id, chunk_run_id, status="succeeded")  # type: ignore[arg-type]
        new_embedding(conn, embed_run, chunk_id, chunk_run_id, vector=vector)  # type: ignore[arg-type]
    response = search(app_client, subject, "glucose", mode="semantic")
    assert response.status_code == 500
    body = response.json()
    assert (body["code"], body["title"]) == ("internal_error", "Internal server error")
    assert "detail" not in body or body["detail"] is None
    for leaked in ("1e-200", chunk_id, "norm", "dimension", "vector"):
        assert leaked not in response.text
    # keyword mode, which reads no vector, is not affected by the bad row
    assert search(app_client, subject, "glucose").status_code == 200


# --- what is written to a log ---------------------------------------------------------------------


def test_the_phrase_and_the_text_are_never_written_to_a_log(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    sentinel = "ZQXJSENTINELWORD"
    note = f"Synthetic note.\n\nThe {sentinel} appears here in the text.".encode()
    with caplog.at_level(logging.DEBUG):
        _, subject = _prepared(app_client, note=note, extract=False)
        body = _meaning(app_client, subject, sentinel.lower())
        refused = search(app_client, subject, f'"{sentinel}"', mode="semantic")
        app: FastAPI = app_client.app  # type: ignore[assignment]
        app.state.embedder = Stub(lambda request: ProviderFailure("unavailable"))
        unavailable = search(app_client, subject, sentinel.lower(), mode="semantic")
        app.state.embedder = Stub(
            lambda request: Embeddings(
                vectors=tuple((1e101,) + (0.0,) * 255 for _ in request.texts),
                model=MODEL,
                dimension=256,
            )
        )
        outside_the_band = search(app_client, subject, sentinel.lower(), mode="semantic")
    logged = "\n".join(
        JsonFormatter().format(r) for r in caplog.records if r.name.startswith("medatlas")
    )
    assert body["passages"]["total"] > 0
    assert (refused.status_code, unavailable.status_code, outside_the_band.status_code) == (
        422,
        503,
        503,
    )
    assert sentinel not in logged
    assert sentinel.lower() not in logged
    assert "1e+101" not in logged
    assert sentinel in str(body)  # the one place it is meant to be


# --- the contract ---------------------------------------------------------------------------------


def test_the_contract_names_the_modes_and_keeps_the_fact_method_as_it_was(
    client: TestClient,
) -> None:
    app: FastAPI = client.app  # type: ignore[assignment]
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    # a fact is always found by `keyword`: the type is exactly what M11 published (ADR-0025 A-4)
    assert schemas["FactHitResponse"]["properties"]["method"] == {
        "const": "keyword",
        "title": "Method",
        "type": "string",
    }
    assert schemas["PassageHitResponse"]["properties"]["method"]["enum"] == ["keyword", "semantic"]
    operation = spec["paths"]["/api/v1/subjects/{subject_id}/search"]["get"]
    (mode,) = [p for p in operation["parameters"] if p["name"] == "mode"]
    assert mode["schema"]["enum"] == ["keyword", "semantic", "hybrid"]
    assert mode["schema"]["default"] == "keyword"
    assert mode.get("required", False) is False
    refs = [part["$ref"] for part in schemas["SearchResponse"]["properties"]["passages"]["anyOf"]]
    assert refs == [
        "#/components/schemas/PassageResultsResponse",
        "#/components/schemas/SemanticPassageResultsResponse",
        "#/components/schemas/HybridPassageResultsResponse",
    ]
    assert set(schemas["SemanticPassageResultsResponse"]["required"]) == {
        "items",
        "total",
        "truncated",
        "coverage",
        "embedder",
        "test_only",
    }
    assert {"404", "422", "503"} <= set(operation["responses"])
