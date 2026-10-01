from fastapi.testclient import TestClient


def test_health_is_ok_when_database_is_reachable_and_migrated(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert {check["name"]: check["status"] for check in body["checks"]} == {
        "database": "ok",
        "migrations": "ok",
    }
    assert body["checked_at"].endswith("Z")
    assert body["version"]


def test_health_is_unavailable_when_migrations_are_pending(unmigrated_client: TestClient) -> None:
    response = unmigrated_client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert {check["name"]: check["status"] for check in body["checks"]} == {
        "database": "ok",
        "migrations": "failed",
    }


def test_health_is_unavailable_when_database_is_unreachable(unreachable_client: TestClient) -> None:
    response = unreachable_client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert {check["name"]: check["status"] for check in body["checks"]} == {
        "database": "failed",
        "migrations": "failed",
    }
    # No connection details or driver messages leak into the response.
    assert "127.0.0.1" not in response.text
    assert "medatlas:" not in response.text


def test_response_carries_a_generated_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert len(response.headers["x-request-id"]) == 32


def test_safe_caller_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "trace-123.abc"})
    assert response.headers["x-request-id"] == "trace-123.abc"


def test_unsafe_caller_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert response.headers["x-request-id"] != "bad id\nwith newline"
    assert len(response.headers["x-request-id"]) == 32
