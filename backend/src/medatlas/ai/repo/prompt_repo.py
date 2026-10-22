"""SQL for the prompt_version table. Persistence only."""

from typing import Any
from uuid import UUID

from medatlas.ai.type.prompt import PromptVersion
from medatlas.platform.db import Connection

_COLUMNS = "id, name, version, content_hash, template, output_schema, created_at"


def _to_prompt_version(row: dict[str, Any]) -> PromptVersion:
    return PromptVersion(
        id=row["id"],
        name=row["name"],
        version=row["version"],
        content_hash=row["content_hash"],
        template=row["template"],
        output_schema=row["output_schema"],
        created_at=row["created_at"],
    )


def get(conn: Connection, name: str, version: int) -> PromptVersion | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM prompt_version WHERE name = %s AND version = %s",  # noqa: S608  (constant column list, no user input)
        (name, version),
    ).fetchone()
    return _to_prompt_version(row) if row else None


def get_by_id(conn: Connection, prompt_version_id: UUID) -> PromptVersion | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM prompt_version WHERE id = %s",  # noqa: S608  (constant column list, no user input)
        (prompt_version_id,),
    ).fetchone()
    return _to_prompt_version(row) if row else None


def insert_if_absent(
    conn: Connection,
    *,
    name: str,
    version: int,
    content_hash: str,
    template: str,
    output_schema: str,
) -> None:
    """Store a prompt version unless that name and version already exist (two workers may race)."""
    conn.execute(
        """
        INSERT INTO prompt_version (name, version, content_hash, template, output_schema)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (name, version) DO NOTHING
        """,
        (name, version, content_hash, template, output_schema),
    )
