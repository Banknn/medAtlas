"""Running a dataset through the smoke task and scoring structured-output validity.

For each case the runner asks the provider through the same structured-output helper any module
uses, records which call decided the case, and finishes the run. It scores whether the *form* of the
answers was right (valid JSON, matching the schema), not whether their content was correct: there is
no answer key in M4 (docs/EVALUATION.md).

A run that stops part-way (the process dies) is left without a finish time, so an incomplete run is
visible as one. Re-running is safe: every run is a new `eval_run`.
"""

import logging
from uuid import UUID

from medatlas.ai.service import prompt_service, structured_output
from medatlas.ai.type.provider import Provider
from medatlas.evaluation.repo import eval_repo
from medatlas.evaluation.service.smoke_task import SMOKE_PROMPT
from medatlas.evaluation.type.evaluation import EvalDataset, EvalSummary
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError

logger = logging.getLogger("medatlas.evaluation")


def _rate(count: int, total: int) -> float | None:
    return None if total == 0 else count / total


def run_dataset(
    db: Database,
    provider: Provider,
    dataset: EvalDataset,
    *,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
    capture_input: bool = False,
) -> EvalSummary:
    """Run every case of `dataset` once with the smoke prompt, and return the run's scores."""
    prompt_version = prompt_service.register_prompt(db, SMOKE_PROMPT)
    with db.transaction() as conn:
        cases = eval_repo.list_cases(conn, dataset.id)
        run = eval_repo.insert_run(
            conn,
            dataset_id=dataset.id,
            prompt_version_id=prompt_version.id,
            provider=provider.name,
        )
    logger.info(
        "evaluation run started",
        extra={"fields": {"eval_run_id": str(run.id), "cases": len(cases)}},
    )

    for case in cases:
        result = structured_output.generate(
            db,
            provider,
            SMOKE_PROMPT,
            {"note": case.input_text},
            input_ids=(case.id,),
            max_attempts=max_attempts,
            capture_input=capture_input,
        )
        final = result.final
        with db.transaction() as conn:
            eval_repo.insert_result(
                conn,
                run=run,
                eval_case_id=case.id,
                ai_invocation_id=final.id,
                outcome=final.outcome,
                attempts=final.attempt,
            )

    with db.transaction() as conn:
        eval_repo.finish_run(conn, run.id)
    summary = summarize(db, run.id)
    logger.info(
        "evaluation run finished",
        extra={
            "fields": {
                "eval_run_id": str(run.id),
                "cases": summary.total,
                "outcomes": dict(summary.outcome_counts),
            }
        },
    )
    return summary


def summarize(db: Database, run_id: UUID) -> EvalSummary:
    """The scores of a run, computed from its stored results."""
    with db.transaction() as conn:
        run = eval_repo.get_run(conn, run_id)
        if run is None:
            raise AppError("eval_run_not_found", "Evaluation run not found", status_code=404)
        cases = eval_repo.list_case_outcomes(conn, run_id)
    counts: dict[str, int] = {}
    for case in cases:
        counts[case.outcome] = counts.get(case.outcome, 0) + 1
    total = len(cases)
    return EvalSummary(
        run=run,
        total=total,
        outcome_counts=counts,
        retried=sum(1 for case in cases if case.attempts > 1),
        parse_rate=_rate(counts.get("ok", 0) + counts.get("schema_invalid", 0), total),
        schema_valid_rate=_rate(counts.get("ok", 0), total),
        cases=tuple(cases),
    )
