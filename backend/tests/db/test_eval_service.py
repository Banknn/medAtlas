"""The evaluation runner: loading a dataset, running the smoke task over recorded answers, scoring.

These run the checked-in toy dataset and recordings, so they also guard those files: every case must
have its recordings, and no recording may be left unused.
"""

import dataclasses
import json
from pathlib import Path
from uuid import uuid4

import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.client.replay_provider import ReplayProvider
from medatlas.ai.service import prompt_service
from medatlas.evaluation.repo import eval_repo
from medatlas.evaluation.service import dataset_service, eval_service
from medatlas.evaluation.service.smoke_task import DATASET_FILE, RECORDINGS_FILE, SMOKE_PROMPT
from medatlas.evaluation.type.evaluation import (
    DatasetChangedError,
    DatasetFileError,
    EvalDataset,
    EvalSummary,
)
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError

# What each case of the toy dataset must come to, and in how many calls.
EXPECTED = {
    "cut-off-output": ("unparseable", 2),
    "invented-field": ("ok", 2),
    "model-declines": ("refused", 1),
    "nothing-listed": ("ok", 1),
    "prose-around-json": ("ok", 2),
    "several-items": ("ok", 1),
    "single-item": ("ok", 1),
    "wrong-type": ("schema_invalid", 2),
}


@pytest.fixture
def dataset(db: Database) -> EvalDataset:
    return dataset_service.load_dataset(db, dataset_service.read_dataset_file(DATASET_FILE))


def count(db: Database, table: str) -> int:
    with db.transaction() as conn:
        row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608  (constant table name)
    assert row is not None
    n: int = row["n"]
    return n


# --- datasets -----------------------------------------------------------------------------------


def test_the_checked_in_dataset_is_loaded_with_all_its_cases(db: Database) -> None:
    fixture = dataset_service.read_dataset_file(DATASET_FILE)
    dataset = dataset_service.load_dataset(db, fixture)
    assert (dataset.name, dataset.version, dataset.is_synthetic) == (
        "toy-structured-output",
        1,
        True,
    )
    with db.transaction() as conn:
        keys = [
            row["case_key"]
            for row in conn.execute(
                "SELECT case_key FROM eval_case WHERE dataset_id = %s ORDER BY case_key",
                (dataset.id,),
            ).fetchall()
        ]
    assert keys == sorted(EXPECTED)


def test_loading_the_same_dataset_again_changes_nothing(db: Database) -> None:
    fixture = dataset_service.read_dataset_file(DATASET_FILE)
    first = dataset_service.load_dataset(db, fixture)
    second = dataset_service.load_dataset(db, fixture)
    assert second == first
    assert count(db, "eval_dataset") == 1
    assert count(db, "eval_case") == len(EXPECTED)


def test_the_order_of_cases_in_the_file_does_not_change_the_dataset(db: Database) -> None:
    fixture = dataset_service.read_dataset_file(DATASET_FILE)
    reordered = fixture.model_copy(update={"cases": list(reversed(fixture.cases))})
    assert dataset_service.content_hash(reordered) == dataset_service.content_hash(fixture)
    first = dataset_service.load_dataset(db, fixture)
    assert dataset_service.load_dataset(db, reordered) == first


def test_changed_content_under_the_same_version_is_refused(db: Database) -> None:
    fixture = dataset_service.read_dataset_file(DATASET_FILE)
    dataset_service.load_dataset(db, fixture)
    cases = [*fixture.cases]
    cases[0] = cases[0].model_copy(update={"input": cases[0].input + " (edited)"})
    edited = fixture.model_copy(update={"cases": cases})
    with pytest.raises(DatasetChangedError, match="without a new version"):
        dataset_service.load_dataset(db, edited)
    assert count(db, "eval_dataset") == 1


def test_changed_content_with_a_new_version_is_a_new_dataset(db: Database) -> None:
    fixture = dataset_service.read_dataset_file(DATASET_FILE)
    first = dataset_service.load_dataset(db, fixture)
    cases = [*fixture.cases]
    cases[0] = cases[0].model_copy(update={"input": cases[0].input + " (edited)"})
    second = dataset_service.load_dataset(
        db, fixture.model_copy(update={"version": 2, "cases": cases})
    )
    assert second.id != first.id
    assert count(db, "eval_dataset") == 2


def test_two_cases_with_one_key_are_refused(db: Database) -> None:
    fixture = dataset_service.read_dataset_file(DATASET_FILE)
    duplicated = fixture.model_copy(update={"cases": [fixture.cases[0], fixture.cases[0]]})
    with pytest.raises(DatasetFileError):
        dataset_service.load_dataset(db, duplicated)
    assert count(db, "eval_dataset") == 0


def _dataset_text(**changes: object) -> str:
    base = json.loads(DATASET_FILE.read_text(encoding="utf-8"))
    base.update(changes)
    return json.dumps(base)


@pytest.mark.parametrize(
    "changes",
    [
        {"synthetic": False},
        {"name": "Not A Name"},
        {"version": 0},
        {"description": ""},
        {"cases": []},
        {"cases": [{"key": "Bad Key", "input": "x"}]},
        {"cases": [{"key": "k", "input": ""}]},
        {"cases": [{"key": "k", "input": "x", "expected": "y"}]},
        {"surprise": 1},
    ],
)
def test_a_malformed_dataset_file_is_refused(tmp_path: Path, changes: dict[str, object]) -> None:
    path = tmp_path / "dataset.json"
    path.write_text(_dataset_text(**changes), encoding="utf-8")
    with pytest.raises(DatasetFileError):
        dataset_service.read_dataset_file(path)


def test_a_dataset_file_that_is_missing_or_not_json_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DatasetFileError):
        dataset_service.read_dataset_file(tmp_path / "absent.json")
    path = tmp_path / "bad.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(DatasetFileError):
        dataset_service.read_dataset_file(path)


def test_a_dataset_file_must_declare_itself_synthetic() -> None:
    assert dataset_service.read_dataset_file(DATASET_FILE).synthetic is True


# --- running ------------------------------------------------------------------------------------


def run_replay(
    db: Database, dataset: EvalDataset, **options: object
) -> tuple[EvalSummary, ReplayProvider]:
    provider = ReplayProvider.from_file(RECORDINGS_FILE)
    summary = eval_service.run_dataset(db, provider, dataset, **options)  # type: ignore[arg-type]
    return summary, provider


def test_every_case_ends_the_way_its_recordings_say(db: Database, dataset: EvalDataset) -> None:
    summary, _ = run_replay(db, dataset)
    assert {c.case_key: (c.outcome, c.attempts) for c in summary.cases} == EXPECTED


def test_the_scores_are_counted_from_the_final_outcomes(db: Database, dataset: EvalDataset) -> None:
    summary, _ = run_replay(db, dataset)
    assert summary.total == 8
    assert dict(summary.outcome_counts) == {
        "ok": 5,
        "schema_invalid": 1,
        "refused": 1,
        "unparseable": 1,
    }
    assert summary.retried == 4
    assert summary.parse_rate == pytest.approx(6 / 8)  # valid JSON: ok + schema_invalid
    assert summary.schema_valid_rate == pytest.approx(5 / 8)


def test_the_run_is_recorded_and_finished(db: Database, dataset: EvalDataset) -> None:
    summary, _ = run_replay(db, dataset)
    run = summary.run
    assert run.dataset_id == dataset.id
    assert run.provider == "replay"
    assert run.finished_at is not None
    assert run.finished_at >= run.started_at
    assert count(db, "eval_result") == 8
    assert count(db, "prompt_version") == 1


def test_results_point_at_the_call_that_decided_each_case(
    db: Database, dataset: EvalDataset
) -> None:
    summary, _ = run_replay(db, dataset)
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT c.case_key, r.outcome, r.attempts, i.outcome AS call_outcome,
                   i.attempt, i.prompt_version_id, i.input_ids, c.id AS case_id,
                   run.prompt_version_id AS run_prompt
            FROM eval_result AS r
            JOIN eval_case AS c ON c.id = r.eval_case_id
            JOIN ai_invocation AS i ON i.id = r.ai_invocation_id
            JOIN eval_run AS run ON run.id = r.eval_run_id
            WHERE r.eval_run_id = %s
            """,
            (summary.run.id,),
        ).fetchall()
    assert len(rows) == 8
    for row in rows:
        assert (row["outcome"], row["attempts"]) == (row["call_outcome"], row["attempt"])
        assert row["prompt_version_id"] == row["run_prompt"]
        assert row["input_ids"] == [row["case_id"]]  # the call names the case it was made for


def test_every_recording_is_used_and_every_case_has_one(db: Database, dataset: EvalDataset) -> None:
    """A stale recording, or a case with none, would show up here."""
    summary, provider = run_replay(db, dataset)
    assert provider.unused_recordings == 0
    assert "provider_error" not in summary.outcome_counts


def test_running_the_same_dataset_twice_gives_the_same_results(
    db: Database, dataset: EvalDataset
) -> None:
    first, _ = run_replay(db, dataset)
    second, _ = run_replay(db, dataset)
    assert first.run.id != second.run.id
    assert [(c.case_key, c.outcome, c.attempts) for c in first.cases] == [
        (c.case_key, c.outcome, c.attempts) for c in second.cases
    ]
    assert dataclasses.replace(first, run=second.run, cases=second.cases) == second

    def hashes(run_id: object) -> list[tuple[str, str | None, tuple[str, ...]]]:
        with db.transaction() as conn:
            rows = conn.execute(
                "SELECT i.input_hash, i.output_hash, i.reason_codes::text[] AS codes "
                "FROM ai_invocation AS i JOIN eval_result AS r ON r.ai_invocation_id = i.id "
                "JOIN eval_case AS c ON c.id = r.eval_case_id "
                "WHERE r.eval_run_id = %s ORDER BY c.case_key",
                (run_id,),
            ).fetchall()
        return [(r["input_hash"], r["output_hash"], tuple(r["codes"])) for r in rows]

    assert hashes(first.run.id) == hashes(second.run.id)


def test_a_single_attempt_makes_the_retried_cases_fail_as_they_first_did(
    db: Database, dataset: EvalDataset
) -> None:
    summary, _ = run_replay(db, dataset, max_attempts=1)
    assert summary.retried == 0
    assert dict(summary.outcome_counts) == {
        "ok": 3,
        "unparseable": 2,
        "schema_invalid": 2,
        "refused": 1,
    }


def test_with_capture_on_each_call_keeps_its_rendered_input(
    db: Database, dataset: EvalDataset
) -> None:
    run_replay(db, dataset, capture_input=True)
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT count(*) FILTER (WHERE captured_input IS NOT NULL) AS captured, count(*) AS n "
            "FROM ai_invocation_payload"
        ).fetchone()
    assert row is not None
    assert row["captured"] == row["n"] > 0


def test_without_capture_no_rendered_input_is_kept(db: Database, dataset: EvalDataset) -> None:
    run_replay(db, dataset)
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT count(*) AS n FROM ai_invocation_payload WHERE captured_input IS NOT NULL"
        ).fetchone()
    assert row == {"n": 0}


def test_cases_with_no_recorded_answer_are_scored_as_provider_errors(
    db: Database, dataset: EvalDataset
) -> None:
    summary = eval_service.run_dataset(db, FakeProvider({}), dataset)
    assert dict(summary.outcome_counts) == {"provider_error": 8}
    assert summary.parse_rate == 0.0
    assert summary.schema_valid_rate == 0.0
    assert summary.retried == 0  # a provider that cannot answer is not asked again


def test_a_run_that_is_cut_short_is_left_unfinished_and_visible(
    db: Database, dataset: EvalDataset
) -> None:
    class Crash(BaseException):
        pass

    class DiesOnTheThirdCall(ReplayProvider):
        def __init__(self) -> None:
            super().__init__([])
            self.calls = 0

        def generate_structured(self, request):  # type: ignore[no-untyped-def]
            self.calls += 1
            if self.calls == 3:
                raise Crash
            return super().generate_structured(request)

    with pytest.raises(Crash):
        eval_service.run_dataset(db, DiesOnTheThirdCall(), dataset)

    with db.transaction() as conn:
        run = conn.execute("SELECT id, finished_at FROM eval_run").fetchone()
    assert run is not None
    assert run["finished_at"] is None
    assert count(db, "eval_result") == 2
    summary = eval_service.summarize(db, run["id"])
    assert summary.run.finished_at is None
    assert summary.total == 2


def test_the_summary_of_a_run_with_no_results_has_no_rates(
    db: Database, dataset: EvalDataset
) -> None:
    prompt = prompt_service.register_prompt(db, SMOKE_PROMPT)
    with db.transaction() as conn:
        run = eval_repo.insert_run(
            conn, dataset_id=dataset.id, prompt_version_id=prompt.id, provider="fake"
        )
    summary = eval_service.summarize(db, run.id)
    assert (summary.total, summary.parse_rate, summary.schema_valid_rate) == (0, None, None)
    assert summary.cases == ()


def test_the_summary_of_an_unknown_run_is_not_found(db: Database) -> None:
    with pytest.raises(AppError) as error:
        eval_service.summarize(db, uuid4())
    assert error.value.code == "eval_run_not_found"
