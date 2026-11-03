"""Application assembly: build the FastAPI app and wire every module's controller."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from medatlas import __version__
from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.controller import document_controller
from medatlas.extraction.controller import extraction_controller, normalization_controller
from medatlas.fact.controller import fact_controller
from medatlas.health.controller import health_controller
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.platform.errors import install_error_handlers
from medatlas.platform.logging import configure_logging
from medatlas.platform.request_context import RequestContextMiddleware
from medatlas.processing.controller import processing_controller
from medatlas.provenance.controller import integrity_controller, provenance_controller
from medatlas.search.controller import search_controller
from medatlas.subject.controller import subject_controller
from medatlas.synthetic.controller import synthetic_controller
from medatlas.terminology.controller import terminology_controller
from medatlas.timeline.controller import timeline_controller
from medatlas.verification.controller import mapping_controller, verification_controller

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
    app.state.blob_store = BlobStore(settings.storage_dir)  # touches no files until first use
    # The only embedder is the deterministic, test-only fake (ADR-0025 D2, D5): no setting picks it.
    app.state.embedder = FakeEmbedder()
    install_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health_controller.router, prefix=API_PREFIX)
    app.include_router(subject_controller.router, prefix=API_PREFIX)
    app.include_router(synthetic_controller.router, prefix=API_PREFIX)
    app.include_router(search_controller.router, prefix=API_PREFIX)
    app.include_router(document_controller.router, prefix=API_PREFIX)
    app.include_router(extraction_controller.router, prefix=API_PREFIX)
    app.include_router(normalization_controller.router, prefix=API_PREFIX)
    app.include_router(fact_controller.router, prefix=API_PREFIX)
    app.include_router(timeline_controller.router, prefix=API_PREFIX)
    app.include_router(provenance_controller.router, prefix=API_PREFIX)
    app.include_router(integrity_controller.router, prefix=API_PREFIX)
    app.include_router(verification_controller.router, prefix=API_PREFIX)
    app.include_router(terminology_controller.router, prefix=API_PREFIX)
    app.include_router(mapping_controller.router, prefix=API_PREFIX)
    app.include_router(processing_controller.router, prefix=API_PREFIX)
    return app
