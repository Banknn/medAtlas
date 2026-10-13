"""SQL helpers for the ai and evaluation tables. They insert valid rows; tests break one rule."""

from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection

HASH_A = "a" * 64
HASH_B = "b" * 64


def _insert(conn: Connection, table: str, values: dict[str, Any]) -> UUID:
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant names, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    new_id: UUID = row["id"]
    return new_id


def new_prompt(
    conn: Connection, name: str = "test_prompt", version: int = 1, **columns: Any
) -> UUID:
    values: dict[str, Any] = {
        "name": name,
        "version": version,
        "content_hash": HASH_A,
        "template": "Say $thing.",
        "output_schema": '{"type":"object"}',
        **columns,
    }
    return _insert(conn, "prompt_version", values)


def new_invocation(conn: Connection, prompt_id: UUID, **columns: Any) -> UUID:
    """A successful first-attempt call with no payload, unless the columns say otherwise."""
    values: dict[str, Any] = {
        "prompt_version_id": prompt_id,
        "provider": "fake",
        "model": "test-model-1",
        "attempt": 1,
        "input_hash": HASH_A,
        "output_hash": HASH_B,
        "output_chars": 12,
        "latency_ms": 5,
        "outcome": "ok",
        "reason_codes": [],
        "payload_state": "none",
        **columns,
    }
    return _insert(conn, "ai_invocation", values)


def new_payload(conn: Connection, invocation_id: UUID, **columns: Any) -> None:
    values: dict[str, Any] = {"invocation_id": invocation_id, "raw_output": "{}", **columns}
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    conn.execute(
        f"INSERT INTO ai_invocation_payload ({names}) VALUES ({marks})",  # noqa: S608  (constant names, no user input)
        list(values.values()),
    )


def new_dataset(conn: Connection, name: str = "test-set", version: int = 1, **columns: Any) -> UUID:
    values: dict[str, Any] = {
        "name": name,
        "version": version,
        "description": "A synthetic test dataset.",
        "content_hash": HASH_A,
        "is_synthetic": True,
        **columns,
    }
    return _insert(conn, "eval_dataset", values)


def new_case(conn: Connection, dataset_id: UUID, key: str = "case-1", **columns: Any) -> UUID:
    values: dict[str, Any] = {
        "dataset_id": dataset_id,
        "case_key": key,
        "input_text": "A synthetic input.",
        **columns,
    }
    return _insert(conn, "eval_case", values)


def new_eval_run(
    conn: Connection, dataset_id: UUID, prompt_id: UUID, provider: str = "fake", **columns: Any
) -> UUID:
    values: dict[str, Any] = {
        "dataset_id": dataset_id,
        "prompt_version_id": prompt_id,
        "provider": provider,
        **columns,
    }
    return _insert(conn, "eval_run", values)


def new_result(
    conn: Connection,
    *,
    run_id: UUID,
    case_id: UUID,
    dataset_id: UUID,
    prompt_id: UUID,
    invocation_id: UUID,
    outcome: str = "ok",
    attempts: int = 1,
    **columns: Any,
) -> UUID:
    values: dict[str, Any] = {
        "eval_run_id": run_id,
        "eval_case_id": case_id,
        "dataset_id": dataset_id,
        "prompt_version_id": prompt_id,
        "ai_invocation_id": invocation_id,
        "outcome": outcome,
        "attempts": attempts,
        **columns,
    }
    return _insert(conn, "eval_result", values)


def new_rejection(conn: Connection, invocation_id: UUID, **columns: Any) -> None:
    values: dict[str, Any] = {
        "invocation_id": invocation_id,
        "proposal_index": 0,
        "layer": "evidence",
        "reason_code": "quote_not_found",
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    conn.execute(
        f"INSERT INTO ai_invocation_rejection ({names}) VALUES ({marks})",  # noqa: S608  (constant names, no user input)
        list(values.values()),
    )
