"""Command line entry point: ``python -m medatlas {migrate|serve|worker|seed}``."""

import argparse
import signal
import sys
import threading
from types import FrameType

import uvicorn

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import parse_service
from medatlas.platform import migrations
from medatlas.platform.actor import get_actor
from medatlas.platform.config import ConfigError, Settings
from medatlas.platform.db import Database
from medatlas.platform.logging import configure_logging
from medatlas.processing.service import worker_service
from medatlas.synthetic.service import fixture_service


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medatlas")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="apply pending database migrations")
    commands.add_parser("seed", help="load the hand-authored synthetic fixtures (development)")
    commands.add_parser("worker", help="run the worker that executes queued processing runs")
    serve = commands.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--reload", action="store_true", help="restart on code changes (development)"
    )
    args = parser.parse_args(argv)

    try:
        settings = Settings.from_env()
    except ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "migrate":
        applied = migrations.apply_pending(settings.database_url)
        print(f"applied {len(applied)} migration(s): {', '.join(applied) or 'none pending'}")
        return 0

    if args.command == "seed":
        return _seed(settings)

    if args.command == "worker":
        return _worker(settings)

    uvicorn.run(
        "medatlas.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_config=None,  # logging is configured by medatlas.platform.logging
        access_log=False,
    )
    return 0


def _worker(settings: Settings) -> int:
    """Run queued processing runs until interrupted (Ctrl-C or SIGTERM).

    This is the one place that knows which module does the work of which stage: the worker itself
    is generic (docs/adr/0013-processing-runs-and-the-worker.md). A run in progress is finished
    before the worker stops.
    """
    configure_logging(settings.log_level)
    db = Database(
        settings.database_url,
        max_size=settings.db_pool_max_size,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )
    handlers = {"parse": parse_service.stage_handler(BlobStore(settings.storage_dir))}
    stop = threading.Event()

    def request_stop(_signal: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    db.open()
    try:
        worker_service.run_forever(db, handlers, stop)
    finally:
        db.close()
    return 0


def _seed(settings: Settings) -> int:
    db = Database(
        settings.database_url,
        max_size=settings.db_pool_max_size,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )
    db.open()
    try:
        result = fixture_service.load_fixture_set(
            db,
            BlobStore(settings.storage_dir),
            get_actor(),
            max_bytes=settings.max_upload_bytes,
        )
    finally:
        db.close()
    if result.loaded:
        print(
            f"loaded fixture set {result.batch.label!r}: "
            f"{result.subjects} subject(s), {result.documents} document(s)"
        )
    else:
        print(f"fixture set {result.batch.label!r} is already loaded; nothing changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
