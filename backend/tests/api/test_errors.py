from fastapi.testclient import TestClient


def test_unknown_route_returns_problem_details(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "not_found"
    assert body["request_id"] == response.headers["x-request-id"]


def test_wrong_method_returns_problem_details(client: TestClient) -> None:
    response = client.post("/api/v1/health")
    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


def test_application_errors_use_their_code_and_status(client: TestClient) -> None:
    response = client.get("/_test/app-error")
    assert response.status_code == 409
    assert response.json()["code"] == "demo_conflict"


def test_validation_errors_report_where_but_never_the_value(client: TestClient) -> None:
    response = client.post("/_test/echo", json={"age": "SENTINEL-INPUT-VALUE"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["errors"] == [{"location": ["body", "age"], "code": "int_parsing"}]
    assert "SENTINEL-INPUT-VALUE" not in response.text


def test_unexpected_errors_are_opaque_to_the_caller(client: TestClient) -> None:
    response = client.get("/_test/boom")
    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert "SENTINEL-EXCEPTION-MESSAGE" not in response.text
