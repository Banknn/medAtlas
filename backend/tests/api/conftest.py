"""API test fixtures: a real app on a real database, plus test-only routes for error behavior."""

from collections.abc import Iterator

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from medatlas.app import create_app
from medatlas.platform.config import Settings
from medatlas.platform.errors import AppError


class _Payload(BaseModel):
    age: int


def _test_routes() -> APIRouter:
    router = APIRouter(prefix="/_test")

    @router.post("/echo")
    def echo(payload: _Payload) -> dict[str, int]:
        return {"age": payload.age}

    @router.get("/app-error")
    def app_error() -> None:
        raise AppError("demo_conflict", "Demo conflict", status_code=409)

    @router.get("/boom")
    def boom() -> None:
        raise RuntimeError("SENTINEL-EXCEPTION-MESSAGE")

    return router


def make_client(settings: Settings) -> Iterator[TestClient]:
    app: FastAPI = create_app(settings)
    app.include_router(_test_routes())
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    yield from make_client(settings)


@pytest.fixture
def app_client(writable_settings: Settings) -> Iterator[TestClient]:
    """A client on its own migrated database and storage directory, for tests that write."""
    yield from make_client(writable_settings)


@pytest.fixture
def unmigrated_client(empty_database_url: str) -> Iterator[TestClient]:
    yield from make_client(Settings(database_url=empty_database_url, environment="test"))


@pytest.fixture
def unreachable_client() -> Iterator[TestClient]:
    unreachable = Settings(
        database_url="postgresql://medatlas:medatlas@127.0.0.1:1/none",
        environment="test",
        db_connect_timeout_seconds=1,
    )
    yield from make_client(unreachable)
