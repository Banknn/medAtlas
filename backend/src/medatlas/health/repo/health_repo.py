"""SQL for the health module. Persistence only: no decisions about what the results mean."""

from medatlas.platform.db import Connection


def ping(conn: Connection) -> bool:
    row = conn.execute("SELECT 1 AS ok").fetchone()
    return row is not None and row["ok"] == 1


def applied_migration_ids(conn: Connection) -> list[str]:
    """Ids recorded in yoyo's ledger table. Empty if no migration has ever been applied."""
    present = conn.execute(
        "SELECT to_regclass('_yoyo_migration') IS NOT NULL AS present"
    ).fetchone()
    if present is None or not present["present"]:
        return []
    rows = conn.execute("SELECT migration_id FROM _yoyo_migration ORDER BY migration_id").fetchall()
    return [row["migration_id"] for row in rows]
