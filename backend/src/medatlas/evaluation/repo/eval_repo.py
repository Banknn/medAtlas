"""SQL for the evaluation tables. Persistence only."""

from typing import Any
from uuid import UUID

from medatlas.evaluation.type.evaluation import CaseOutcome, EvalCase, EvalDataset, EvalRun
from medatlas.platform.db import Connection

_DATASET_COLUMNS = "id, name, version, description, content_hash, is_synthetic, created_at"
_RUN_COLUMNS = "id, dataset_id, prompt_version_id, provider, started_at, finished_at"


def _to_dataset(row: dict[str, Any]) -> EvalDataset:
    return EvalDataset(
        id=row["id"],
        name=row["name"],
        version=row["version"],
        description=row["description"],
        content_hash=row["content_hash"],
        is_synthetic=row["is_synthetic"],
        created_at=row["created_at"],
    )


def _to_run(row: dict[str, Any]) -> EvalRun:
    return EvalRun(
        id=row["id"],
        dataset_id=row["dataset_id"],
        prompt_version_id=row["prompt_version_id"],
        provider=row["provider"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def get_dataset(conn: Connection, name: str, version: int) -> EvalDataset | None:
    row = conn.execute(
        f"SELECT {_DATASET_COLUMNS} FROM eval_dataset WHERE name = %s AND version = %s",  # noqa: S608  (constant column list, no user input)
        (name, version),
    ).fetchone()
    return _to_dataset(row) if row else None


def insert_dataset(
    conn: Connection, *, name: str, version: int, description: str, content_hash: str
) -> EvalDataset:
    row = conn.execute(
        f"""
        INSERT INTO eval_dataset (name, version, description, content_hash, is_synthetic)
        VALUES (%s, %s, %s, %s, true)
        RETURNING {_DATASET_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (name, version, description, content_hash),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_dataset(row)


def insert_case(conn: Connection, *, dataset_id: UUID, case_key: str, input_text: str) -> None:
    conn.execute(
        "INSERT INTO eval_case (dataset_id, case_key, input_text) VALUES (%s, %s, %s)",
        (dataset_id, case_key, input_text),
    )


def list_cases(conn: Connection, dataset_id: UUID) -> list[EvalCase]:
    """The cases of a dataset in a fixed order (by key), so every run visits them the same way."""
    rows = conn.execute(
        "SELECT id, dataset_id, case_key, input_text FROM eval_case "
        "WHERE dataset_id = %s ORDER BY case_key",
        (dataset_id,),
    ).fetchall()
    return [
        EvalCase(
            id=row["id"],
            dataset_id=row["dataset_id"],
            case_key=row["case_key"],
            input_text=row["input_text"],
        )
        for row in rows
    ]


def insert_run(
    conn: Connection, *, dataset_id: UUID, prompt_version_id: UUID, provider: str
) -> EvalRun:
    row = conn.execute(
        f"""
        INSERT INTO eval_run (dataset_id, prompt_version_id, provider)
        VALUES (%s, %s, %s)
        RETURNING {_RUN_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (dataset_id, prompt_version_id, provider),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_run(row)


def finish_run(conn: Connection, run_id: UUID) -> EvalRun:
    row = conn.execute(
        f"""
        UPDATE eval_run SET finished_at = clock_timestamp()
        WHERE id = %s AND finished_at IS NULL
        RETURNING {_RUN_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (run_id,),
    ).fetchone()
    assert row is not None  # noqa: S101  (a run is finished once, by the code that started it)
    return _to_run(row)


def get_run(conn: Connection, run_id: UUID) -> EvalRun | None:
    row = conn.execute(
        f"SELECT {_RUN_COLUMNS} FROM eval_run WHERE id = %s",  # noqa: S608  (constant column list, no user input)
        (run_id,),
    ).fetchone()
    return _to_run(row) if row else None


def insert_result(
    conn: Connection,
    *,
    run: EvalRun,
    eval_case_id: UUID,
    ai_invocation_id: UUID,
    outcome: str,
    attempts: int,
) -> None:
    conn.execute(
        """
        INSERT INTO eval_result
            (eval_run_id, eval_case_id, dataset_id, prompt_version_id, ai_invocation_id,
             outcome, attempts)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            run.id,
            eval_case_id,
            run.dataset_id,
            run.prompt_version_id,
            ai_invocation_id,
            outcome,
            attempts,
        ),
    )


def list_case_outcomes(conn: Connection, run_id: UUID) -> list[CaseOutcome]:
    """What happened to each case of a run, in the order cases are visited (by key)."""
    rows = conn.execute(
        """
        SELECT c.case_key, r.outcome, r.attempts, r.ai_invocation_id
        FROM eval_result AS r
        JOIN eval_case AS c ON c.id = r.eval_case_id
        WHERE r.eval_run_id = %s
        ORDER BY c.case_key
        """,
        (run_id,),
    ).fetchall()
    return [
        CaseOutcome(
            case_key=row["case_key"],
            outcome=row["outcome"],
            attempts=row["attempts"],
            ai_invocation_id=row["ai_invocation_id"],
        )
        for row in rows
    ]
