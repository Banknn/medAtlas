"""The synthetic batch endpoints, and the `purpose` of the lists, over HTTP (ADR-0023)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from medatlas.extraction.service import extract_stage
from medatlas.extraction.service.oracle_model import KeyOracle
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GenerationParameters
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    run_worker,
    start_extract,
    start_parse,
    upload_version,
)

BODY = {"seed": 21, "subjects": 2, "documents_per_subject": 3, "noise_level": 1}


def make_batch(client: TestClient, purpose: str = "evaluation", **overrides: Any) -> dict[str, Any]:
    response = client.post(
        f"{API}/synthetic/batches", json={**BODY, "purpose": purpose, **overrides}
    )
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def test_a_batch_is_made_with_its_subjects_and_documents(app_client: TestClient) -> None:
    batch = make_batch(app_client)
    assert batch["source"] == "generated"
    assert batch["purpose"] == "evaluation"
    assert batch["label"] == "generated-template-v1-seed21-2x3-noise1-evaluation"
    assert (batch["generator"], batch["generator_version"], batch["seed"]) == ("template", 1, 21)
    assert (batch["subject_count"], batch["documents_per_subject"], batch["noise_level"]) == (
        2,
        3,
        1,
    )
    assert (batch["subjects"], batch["documents"], batch["complete"]) == (2, 6, True)
    assert len(batch["dataset_hash"]) == 64


def test_asking_again_changes_nothing_and_says_so(app_client: TestClient) -> None:
    first = make_batch(app_client)
    again = app_client.post(f"{API}/synthetic/batches", json={**BODY, "purpose": "evaluation"})
    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    assert (again.json()["subjects"], again.json()["documents"]) == (2, 6)
    listed = app_client.get(f"{API}/synthetic/batches").json()["items"]
    assert [item["id"] for item in listed] == [first["id"]]


def test_the_same_numbers_with_the_other_purpose_are_another_batch(app_client: TestClient) -> None:
    evaluation = make_batch(app_client, "evaluation")
    research = make_batch(app_client, "research")
    assert evaluation["id"] != research["id"]
    assert (
        evaluation["dataset_hash"] == research["dataset_hash"]
    )  # the same set, made for another use


def test_batches_are_listed_newest_first_and_each_can_be_fetched(app_client: TestClient) -> None:
    first = make_batch(app_client, seed=1)
    second = make_batch(app_client, seed=2)
    page = app_client.get(f"{API}/synthetic/batches").json()
    assert [item["id"] for item in page["items"]] == [second["id"], first["id"]]
    assert page["next_cursor"] is None
    fetched = app_client.get(f"{API}/synthetic/batches/{first['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == first


def test_an_unknown_batch_is_a_404(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/synthetic/batches/00000000-0000-0000-0000-000000000001")
    assert response.status_code == 404
    assert response.json()["code"] == "batch_not_found"


@pytest.mark.parametrize(
    "bad",
    [
        {"subjects": 0},
        {"subjects": 26},
        {"documents_per_subject": 0},
        {"documents_per_subject": 9},
        {"noise_level": 4},
        {"noise_level": -1},
        {"seed": -1},
        {"seed": 2**63},
        {"purpose": "production"},
        {"purpose": None},
    ],
)
def test_a_request_outside_the_limits_is_refused(
    app_client: TestClient, bad: dict[str, Any]
) -> None:
    response = app_client.post(
        f"{API}/synthetic/batches", json={**BODY, "purpose": "research", **bad}
    )
    assert response.status_code == 422
    assert app_client.get(f"{API}/synthetic/batches").json()["items"] == []


def test_every_field_is_needed(app_client: TestClient) -> None:
    for missing in (*BODY, "purpose"):
        body = {**BODY, "purpose": "research"}
        del body[missing]
        assert app_client.post(f"{API}/synthetic/batches", json=body).status_code == 422


def test_a_response_carries_numbers_and_codes_and_no_word_of_a_document(
    app_client: TestClient,
) -> None:
    batch = make_batch(app_client, noise_level=3)
    generated = generate(GenerationParameters(21, 2, 3, 3, "evaluation"))
    texts = [d.golden.text for d in generated.documents]
    everything = app_client.get(f"{API}/synthetic/batches").text + str(batch)
    for text in texts:
        for line in text.split("\n"):
            if len(line) > 25:
                assert line not in everything


# --- the lists keep evaluation subjects out unless asked --------------------------------------


def test_the_subjects_list_leaves_out_evaluation_subjects_unless_asked(
    app_client: TestClient,
) -> None:
    create_subject(app_client, "SYN-RESEARCH")
    batch = make_batch(app_client)

    default = app_client.get(f"{API}/subjects").json()["items"]
    assert [s["display_label"] for s in default] == ["SYN-RESEARCH"]
    evaluation = app_client.get(f"{API}/subjects", params={"purpose": "evaluation"}).json()["items"]
    assert len(evaluation) == 2
    assert all(s["purpose"] == "evaluation" for s in evaluation)
    assert all(s["synthetic_batch_id"] == batch["id"] for s in evaluation)
    assert len(app_client.get(f"{API}/subjects", params={"purpose": "all"}).json()["items"]) == 3
    by_batch = app_client.get(f"{API}/subjects", params={"synthetic_batch_id": batch["id"]})
    assert len(by_batch.json()["items"]) == 2
    one = app_client.get(f"{API}/subjects/{evaluation[0]['id']}")
    assert one.status_code == 200
    assert one.json()["purpose"] == "evaluation"


def test_the_documents_list_leaves_out_the_documents_of_evaluation_subjects_unless_asked(
    app_client: TestClient,
) -> None:
    make_batch(app_client)
    assert app_client.get(f"{API}/documents").json()["items"] == []
    evaluation = app_client.get(f"{API}/documents", params={"purpose": "evaluation"}).json()
    assert len(evaluation["items"]) == 6
    subject_id = evaluation["items"][0]["subject_id"]
    named = app_client.get(f"{API}/documents", params={"subject_id": subject_id}).json()["items"]
    assert named
    assert all(d["subject_id"] == subject_id for d in named)


def test_the_review_lists_leave_out_evaluation_subjects_unless_asked(
    app_client: TestClient,
) -> None:
    make_batch(app_client)
    generated = generate(GenerationParameters(21, 2, 3, 1, "evaluation"))
    documents = app_client.get(f"{API}/documents", params={"purpose": "evaluation"}).json()["items"]
    for document in documents:
        assert start_parse(app_client, document).status_code == 202
    run_worker(app_client)
    stage = extract_stage.make_stage(
        KeyOracle(generated.dataset, name="replay"), model="recorded-model-1"
    )
    for document in documents:
        assert start_extract(app_client, document).status_code == 202
    run_worker(app_client, extract=stage)

    assert app_client.get(f"{API}/review/facts").json()["items"] == []
    shown = app_client.get(f"{API}/review/facts", params={"purpose": "evaluation", "limit": 100})
    assert shown.json()["items"]
    one = shown.json()["items"][0]["fact"]["id"]
    assert app_client.get(f"{API}/review/facts/{one}").status_code == 200
    assert app_client.get(f"{API}/facts/{one}/provenance").status_code == 200
    everything = app_client.get(f"{API}/review/facts", params={"purpose": "all", "limit": 100})
    assert len(everything.json()["items"]) == len(shown.json()["items"])
    assert app_client.get(f"{API}/review/mappings").json()["items"] == []


def test_a_purpose_that_is_not_known_is_a_422(app_client: TestClient) -> None:
    for path in ("subjects", "documents", "review/facts", "review/mappings"):
        assert app_client.get(f"{API}/{path}", params={"purpose": "production"}).status_code == 422


def test_a_document_cannot_be_uploaded_to_an_evaluation_subject(app_client: TestClient) -> None:
    make_batch(app_client)
    subject = app_client.get(f"{API}/subjects", params={"purpose": "evaluation"}).json()["items"][0]
    response = app_client.post(
        f"{API}/documents",
        files={"file": ("x.txt", b"SYNTHETIC. A note.", "text/plain")},
        data={"subject_id": subject["id"]},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "evaluation_subject"


def test_the_integrity_report_reads_evaluation_data_too(app_client: TestClient) -> None:
    make_batch(app_client)
    response = app_client.get(f"{API}/integrity")
    assert response.status_code == 200
    checks = {c["code"]: c for c in response.json()["checks"]}
    assert response.json()["status"] == "passed"
    assert checks["quote.span_text"]["examined"] == 0  # nothing extracted yet, nothing to examine


# --- a document of an evaluation subject never gets another version ---------------------------


def test_adding_a_version_to_a_document_of_an_evaluation_subject_is_a_409(
    app_client: TestClient,
) -> None:
    make_batch(app_client)
    document = app_client.get(f"{API}/documents", params={"purpose": "evaluation"}).json()["items"][
        0
    ]
    for content in (
        b"SYNTHETIC. A later text.",
        b"SYNTHETIC. A later text.\n",
    ):  # twice: nothing is stored
        response = upload_version(app_client, document["id"], content)
        assert response.status_code == 409
        assert response.json()["code"] == "evaluation_document_immutable"
        assert response.headers["content-type"].startswith("application/problem+json")
    versions = app_client.get(f"{API}/documents/{document['id']}/versions").json()["items"]
    assert len(versions) == 1
    assert versions[0]["id"] == document["latest_version"]["id"]
    assert versions[0]["content_hash"] == document["latest_version"]["content_hash"]


def test_a_refusal_does_not_depend_on_the_bytes_even_the_same_bytes_are_refused(
    app_client: TestClient,
) -> None:
    make_batch(app_client)
    document = app_client.get(f"{API}/documents", params={"purpose": "evaluation"}).json()["items"][
        0
    ]
    version = document["latest_version"]
    original = app_client.get(
        f"{API}/documents/{document['id']}/versions/{version['id']}/content"
    ).content
    response = upload_version(
        app_client, document["id"], original, filename=version["original_filename"]
    )
    assert response.status_code == 409
    assert response.json()["code"] == "evaluation_document_immutable"


def test_a_document_of_an_ordinary_subject_still_gets_versions(app_client: TestClient) -> None:
    make_batch(app_client)  # an evaluation batch exists beside the ordinary subject
    subject = create_subject(app_client, "SYN-0001")
    document = created_document(app_client, b"SYNTHETIC. First.")
    assert assign(app_client, document["id"], subject["id"]).status_code == 201
    created = upload_version(app_client, document["id"], b"SYNTHETIC. Second.")
    assert created.status_code == 201
    assert created.json()["version_number"] == 2
    again = upload_version(app_client, document["id"], b"SYNTHETIC. Second.")
    assert again.status_code == 200
    unassigned = created_document(app_client, b"SYNTHETIC. Loose.", filename="loose.txt")
    assert upload_version(app_client, unassigned["id"], b"SYNTHETIC. More.").status_code == 201


def test_the_refusal_is_declared_in_the_contract(app_client: TestClient) -> None:
    spec = app_client.get("/api/openapi.json").json()
    version_post = spec["paths"]["/api/v1/documents/{document_id}/versions"]["post"]
    assert "409" in version_post["responses"]
    assert "evaluation_document_immutable" in version_post["description"]
    assert "409" in spec["paths"]["/api/v1/documents"]["post"]["responses"]
