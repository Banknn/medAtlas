"""Application assembly: build the FastAPI app and wire every module's controller."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from medatlas import __version__
from medatlas.health.controller import health_controller
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.platform.errors import install_error_handlers
from medatlas.platform.logging import configure_logging
from medatlas.platform.request_context import RequestContextMiddleware

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    db = Database(
        settings.database_url,
        max_size=settings.db_pool_max_size,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        db.open()
        try:
            yield
        finally:
            db.close()

    app = FastAPI(
        title="MedAtlas API",
        version=__version__,
        description="Research platform for medical-document data. Not for clinical use.",
        openapi_url="/api/openapi.json",
        docs_url=None,  # the committed openapi/openapi.json is the inspectable contract
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = db
    install_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health_controller.router, prefix=API_PREFIX)
    return app
