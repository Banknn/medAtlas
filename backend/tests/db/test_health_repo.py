import psycopg
from psycopg.rows import dict_row

from medatlas.health.repo import health_repo
from medatlas.platform import migrations


def test_ping_returns_true_on_a_live_connection(migrated_database_url: str) -> None:
    with psycopg.connect(migrated_database_url, row_factory=dict_row) as conn:
        assert health_repo.ping(conn) is True


def test_applied_migration_ids_is_empty_before_any_migration(empty_database_url: str) -> None:
    with psycopg.connect(empty_database_url, row_factory=dict_row) as conn:
        assert health_repo.applied_migration_ids(conn) == []


def test_applied_migration_ids_lists_applied_migrations(migrated_database_url: str) -> None:
    with psycopg.connect(migrated_database_url, row_factory=dict_row) as conn:
        assert health_repo.applied_migration_ids(conn) == migrations.available_ids()
