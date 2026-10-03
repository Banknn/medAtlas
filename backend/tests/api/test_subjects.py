from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.api.helpers import API, create_subject


def test_a_subject_is_created_synthetic_with_defaults(app_client: TestClient) -> None:
    body = create_subject(app_client, "  SYN-0001  ")
    assert body["display_label"] == "SYN-0001"  # surrounding whitespace is trimmed
    assert body["is_synthetic"] is True
    assert body["purpose"] == "research"
    assert body["recorded_sex"] is None
    assert body["birth_date"] is None
    assert body["synthetic_batch_id"] is None
    assert body["created_at"].endswith("Z")


def test_a_client_cannot_create_a_non_synthetic_subject(app_client: TestClient) -> None:
    response = app_client.post(
        f"{API}/subjects", json={"display_label": "SYN-0002", "is_synthetic": False}
    )
    assert response.status_code == 201
    assert response.json()["is_synthetic"] is True  # there is no way to ask for anything else


@pytest.mark.parametrize(
    "birth_date",
    [
        {"value": "1984", "precision": "year"},
        {"value": "1984-03", "precision": "month"},
        {"value": "1984-03-15", "precision": "day"},
    ],
)
def test_recorded_demographics_keep_their_precision(
    app_client: TestClient, birth_date: dict[str, str]
) -> None:
    created = create_subject(app_client, recorded_sex="female", birth_date=birth_date)
    assert created["recorded_sex"] == "female"
    assert created["birth_date"] == birth_date  # a year stays a year; it is never "January 1st"
    fetched = app_client.get(f"{API}/subjects/{created['id']}").json()
    assert fetched["birth_date"] == birth_date


@pytest.mark.parametrize(
    "birth_date",
    [
        {"value": "1984-02-30", "precision": "day"},  # not a real date
        {"value": "1984-03", "precision": "year"},  # more detail than the precision says
        {"value": "1984", "precision": "month"},  # less detail than the precision says
        {"value": f"{datetime.now(UTC).year + 1}", "precision": "year"},  # in the future
    ],
)
def test_an_invalid_birth_date_is_refused(
    app_client: TestClient, birth_date: dict[str, str]
) -> None:
    response = app_client.post(
        f"{API}/subjects", json={"display_label": "SYN-0003", "birth_date": birth_date}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_birth_date"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"display_label": ""},
        {"display_label": "   "},
        {"display_label": "x" * 121},
        {"display_label": "SYN", "recorded_sex": "invented"},
        {"display_label": "SYN", "birth_date": {"value": "1984", "precision": "decade"}},
    ],
)
def test_invalid_subject_requests_are_validation_errors(
    app_client: TestClient, body: dict[str, object]
) -> None:
    response = app_client.post(f"{API}/subjects", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_validation_errors_never_echo_what_was_submitted(app_client: TestClient) -> None:
    response = app_client.post(
        f"{API}/subjects", json={"display_label": "SYN", "recorded_sex": "SENTINEL-SEX-VALUE"}
    )
    assert response.status_code == 422
    assert "SENTINEL-SEX-VALUE" not in response.text


def test_an_unknown_subject_is_not_found(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/subjects/{uuid4()}")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "subject_not_found"


def test_a_malformed_subject_id_is_a_validation_error(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/subjects/not-a-uuid")
    assert response.status_code == 422


def test_listing_subjects_when_there_are_none_gives_an_empty_page(app_client: TestClient) -> None:
    assert app_client.get(f"{API}/subjects").json() == {"items": [], "next_cursor": None}


def test_subjects_are_listed_newest_first_and_can_be_paged(app_client: TestClient) -> None:
    labels = [f"SYN-{index:02d}" for index in range(5)]
    for label in labels:
        create_subject(app_client, label)

    seen: list[str] = []
    cursor: str | None = None
    for _ in range(10):  # bounded, so a paging bug fails the test instead of hanging it
        params: dict[str, str | int] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = app_client.get(f"{API}/subjects", params=params).json()
        seen.extend(item["display_label"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == list(reversed(labels))


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"cursor": "garbage"}])
def test_bad_paging_parameters_are_client_errors(
    app_client: TestClient, params: dict[str, str | int]
) -> None:
    assert app_client.get(f"{API}/subjects", params=params).status_code == 422
