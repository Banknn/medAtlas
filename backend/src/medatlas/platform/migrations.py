"""Database migrations: plain SQL files in backend/migrations, applied in order by yoyo.

See docs/adr/0008-sql-migrations-with-yoyo.md. Migrations are forward-only: no rollback files.
"""

from pathlib import Path

from yoyo import get_backend, read_migrations

MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"


def _yoyo_url(database_url: str) -> str:
    """yoyo selects the psycopg (v3) driver from the URL scheme."""
    for prefix in ("postgresql://", "postgres://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url[len(prefix) :]
    return database_url


def available_ids(migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """Migration ids found on disk, in the order they are applied."""
    return [migration.id for migration in read_migrations(str(migrations_dir))]


def apply_pending(database_url: str, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply every pending migration, each in its own transaction. Returns the ids applied.

    Safe to run repeatedly and concurrently: yoyo takes a database lock and applies nothing twice.
    """
    backend = get_backend(_yoyo_url(database_url))
    try:
        migrations = read_migrations(str(migrations_dir))
        with backend.lock():
            pending = backend.to_apply(migrations)
            backend.apply_migrations(pending)
        return [migration.id for migration in pending]
    finally:
        backend.connection.close()  # yoyo keeps its own connection open otherwise
