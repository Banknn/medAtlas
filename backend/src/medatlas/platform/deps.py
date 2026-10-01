"""FastAPI dependency helpers: how controllers reach shared infrastructure."""

from fastapi import Request

from medatlas.platform.db import Database


def get_database(request: Request) -> Database:
    db: Database = request.app.state.db
    return db
