"""Command line entry point: ``python -m medatlas {migrate|serve|seed}``."""

import argparse
import sys

import uvicorn

from medatlas.document.client.blob_store import BlobStore
from medatlas.platform import migrations
from medatlas.platform.actor import get_actor
from medatlas.platform.config import ConfigError, Settings
from medatlas.platform.db import Database
from medatlas.synthetic.service import fixture_service


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medatlas")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="apply pending database migrations")
    commands.add_parser("seed", help="load the hand-authored synthetic fixtures (development)")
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
