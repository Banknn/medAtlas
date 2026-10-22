"""SQL for ai_invocation and ai_invocation_payload. Persistence only.

The payload holds the sensitive text of a call. Nothing here copies it anywhere else.
"""

from datetime import timedelta
from typing import Any
from uuid import UUID

from medatlas.ai.type.invocation import (
    Invocation,
    InvocationPayload,
    NewInvocation,
    PayloadState,
    ProposalRejection,
)
from medatlas.platform.db import Connection

_COLUMNS = (
    "id, prompt_version_id, processing_run_id, provider, model, temperature, max_output_tokens, "
    "attempt, retry_of_invocation_id, input_ids, input_hash, output_hash, output_chars, "
    "input_tokens, output_tokens, latency_ms, outcome, reason_codes::text[] AS reason_codes, "
    "payload_state, created_at"
)
# `reason_codes` is an array of a domain type, which the driver would hand back as one string.


def _to_invocation(row: dict[str, Any]) -> Invocation:
    return Invocation(
        id=row["id"],
        prompt_version_id=row["prompt_version_id"],
        processing_run_id=row["processing_run_id"],
        provider=row["provider"],
        model=row["model"],
        temperature=row["temperature"],
        max_output_tokens=row["max_output_tokens"],
        attempt=row["attempt"],
        retry_of_invocation_id=row["retry_of_invocation_id"],
        input_ids=tuple(row["input_ids"]),
        input_hash=row["input_hash"],
        output_hash=row["output_hash"],
        output_chars=row["output_chars"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        latency_ms=row["latency_ms"],
        outcome=row["outcome"],
        reason_codes=tuple(row["reason_codes"]),
        payload_state=row["payload_state"],
        created_at=row["created_at"],
    )


def insert(conn: Connection, new: NewInvocation, payload_state: PayloadState) -> Invocation:
    row = conn.execute(
        f"""
        INSERT INTO ai_invocation
            (prompt_version_id, processing_run_id, provider, model, temperature, max_output_tokens,
             attempt, retry_of_invocation_id, input_ids, input_hash, output_hash, output_chars,
             input_tokens, output_tokens, latency_ms, outcome, reason_codes, payload_state)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::uuid[], %s, %s, %s, %s, %s, %s, %s,
                %s::text[], %s)
        RETURNING {_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (
            new.prompt_version_id,
            new.processing_run_id,
            new.provider,
            new.model,
            new.temperature,
            new.max_output_tokens,
            new.attempt,
            new.retry_of_invocation_id,
            list(new.input_ids),
            new.input_hash,
            new.output_hash,
            new.output_chars,
            new.input_tokens,
            new.output_tokens,
            new.latency_ms,
            new.outcome,
            list(new.reason_codes),
            payload_state,
        ),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_invocation(row)


def insert_rejections(
    conn: Connection, invocation_id: UUID, rejections: tuple[ProposalRejection, ...]
) -> None:
    """Store which proposals of a `domain_invalid` reply were rejected, and why (codes only)."""
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO ai_invocation_rejection (invocation_id, proposal_index, layer, reason_code)
            VALUES (%s, %s, %s, %s)
            """,
            [(invocation_id, r.proposal_index, r.layer, r.reason_code) for r in rejections],
        )


def list_rejections(conn: Connection, invocation_id: UUID) -> list[ProposalRejection]:
    rows = conn.execute(
        "SELECT proposal_index, layer, reason_code::text AS reason_code "
        "FROM ai_invocation_rejection WHERE invocation_id = %s ORDER BY proposal_index",
        (invocation_id,),
    ).fetchall()
    return [
        ProposalRejection(
            proposal_index=row["proposal_index"], layer=row["layer"], reason_code=row["reason_code"]
        )
        for row in rows
    ]


def insert_payload(
    conn: Connection,
    invocation_id: UUID,
    *,
    raw_output: str | None,
    captured_input: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO ai_invocation_payload (invocation_id, raw_output, captured_input)
        VALUES (%s, %s, %s)
        """,
        (invocation_id, raw_output, captured_input),
    )


def get(conn: Connection, invocation_id: UUID) -> Invocation | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_invocation WHERE id = %s",  # noqa: S608  (constant column list, no user input)
        (invocation_id,),
    ).fetchone()
    return _to_invocation(row) if row else None


def list_for_run(conn: Connection, run_id: UUID) -> list[Invocation]:
    """Every call recorded for a run, in the order they were made (retries included)."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM ai_invocation WHERE processing_run_id = %s "  # noqa: S608  (constant column list, no user input)
        "ORDER BY created_at, id",
        (run_id,),
    ).fetchall()
    return [_to_invocation(row) for row in rows]


def get_payload(conn: Connection, invocation_id: UUID) -> InvocationPayload | None:
    row = conn.execute(
        """
        SELECT invocation_id, raw_output, captured_input, purged_at
        FROM ai_invocation_payload WHERE invocation_id = %s
        """,
        (invocation_id,),
    ).fetchone()
    if row is None:
        return None
    return InvocationPayload(
        invocation_id=row["invocation_id"],
        raw_output=row["raw_output"],
        captured_input=row["captured_input"],
        purged_at=row["purged_at"],
    )


def purge_payloads_older_than(conn: Connection, older_than: timedelta) -> int:
    """Clear the text of every kept payload whose call is older than `older_than`.

    The payload row stays, with `purged_at` set, and so does the invocation, which only has its
    `payload_state` changed. Returns how many payloads were purged.
    """
    purged = conn.execute(
        """
        UPDATE ai_invocation_payload AS p
        SET raw_output = NULL, captured_input = NULL, purged_at = clock_timestamp()
        FROM ai_invocation AS i
        WHERE p.invocation_id = i.id
          AND p.purged_at IS NULL
          AND i.created_at < clock_timestamp() - %s
        RETURNING p.invocation_id
        """,
        (older_than,),
    ).fetchall()
    ids = [row["invocation_id"] for row in purged]
    conn.execute(
        "UPDATE ai_invocation SET payload_state = 'purged' WHERE id = ANY(%s::uuid[])",
        (ids,),
    )
    return len(ids)
