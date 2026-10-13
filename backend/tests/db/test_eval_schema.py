"""The database itself must keep evaluation results consistent with the runs and calls behind them.

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.ai_helpers import (
    new_case,
    new_dataset,
    new_eval_run,
    new_invocation,
    new_prompt,
    new_result,
)


@dataclass
class Scene:
    """A dataset with one case, a prompt, a run, and one successful call, ready for a result."""

    conn: Connection
    dataset: UUID
    case: UUID
    prompt: UUID
    run: UUID
    invocation: UUID

    def result(self, **overrides: object) -> UUID:
        arguments: dict[str, object] = {
            "run_id": self.run,
            "case_id": self.case,
            "dataset_id": self.dataset,
            "prompt_id": self.prompt,
            "invocation_id": self.invocation,
            **overrides,
        }
        return new_result(self.conn, **arguments)  # type: ignore[arg-type]


@pytest.fixture
def scene(conn: Connection) -> Scene:
    dataset = new_dataset(conn)
    prompt = new_prompt(conn)
    return Scene(
        conn=conn,
        dataset=dataset,
        case=new_case(conn, dataset),
        prompt=prompt,
        run=new_eval_run(conn, dataset, prompt),
        invocation=new_invocation(conn, prompt),
    )


# --- datasets and cases -------------------------------------------------------------------------


def test_a_dataset_is_always_synthetic(conn: Connection) -> None:
    assert new_dataset(conn)
    with pytest.raises(errors.CheckViolation):
        new_dataset(conn, name="other-set", is_synthetic=False)


@pytest.mark.parametrize("name", ["", "Set", "1set", "a set", "s" * 65])
def test_a_dataset_name_is_a_short_lowercase_identifier(conn: Connection, name: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_dataset(conn, name=name)


def test_a_dataset_needs_a_description_a_version_and_a_sha256_hash(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_dataset(conn, description="  ")
    with pytest.raises(errors.CheckViolation):
        new_dataset(conn, description="d" * 501)
    with pytest.raises(errors.CheckViolation):
        new_dataset(conn, version=0)
    with pytest.raises(errors.CheckViolation):
        new_dataset(conn, content_hash="nope")


def test_a_dataset_name_has_one_dataset_per_version(conn: Connection) -> None:
    new_dataset(conn, version=1)
    with pytest.raises(errors.UniqueViolation):
        new_dataset(conn, version=1)
    assert new_dataset(conn, version=2)


def test_datasets_and_cases_never_change_and_are_never_deleted(conn: Connection) -> None:
    dataset = new_dataset(conn)
    case = new_case(conn, dataset)
    for statement in (
        "UPDATE eval_dataset SET description = 'changed' WHERE id = %s",
        "DELETE FROM eval_dataset WHERE id = %s",
    ):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute(statement, (dataset,))
    for statement in (
        "UPDATE eval_case SET input_text = 'changed' WHERE id = %s",
        "DELETE FROM eval_case WHERE id = %s",
    ):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute(statement, (case,))


@pytest.mark.parametrize("key", ["", "Case", "-case", "a case", "k" * 65])
def test_a_case_key_is_a_short_lowercase_identifier(conn: Connection, key: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_case(conn, new_dataset(conn), key=key)


def test_a_case_has_some_input_but_not_a_huge_one(conn: Connection) -> None:
    dataset = new_dataset(conn)
    with pytest.raises(errors.CheckViolation):
        new_case(conn, dataset, input_text="   ")
    with pytest.raises(errors.CheckViolation):
        new_case(conn, dataset, key="long", input_text="x" * 10_001)


def test_a_case_key_is_unique_within_its_dataset_only(conn: Connection) -> None:
    first, second = new_dataset(conn, name="set-one"), new_dataset(conn, name="set-two")
    new_case(conn, first, key="same")
    with pytest.raises(errors.UniqueViolation):
        new_case(conn, first, key="same")
    assert new_case(conn, second, key="same")


def test_a_case_belongs_to_a_dataset_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_case(conn, uuid4())


# --- runs ---------------------------------------------------------------------------------------


def test_a_run_names_its_dataset_prompt_and_provider(conn: Connection) -> None:
    dataset, prompt = new_dataset(conn), new_prompt(conn)
    assert new_eval_run(conn, dataset, prompt)
    with pytest.raises(errors.ForeignKeyViolation):
        new_eval_run(conn, uuid4(), prompt)
    with pytest.raises(errors.ForeignKeyViolation):
        new_eval_run(conn, dataset, uuid4())
    with pytest.raises(errors.CheckViolation):
        new_eval_run(conn, dataset, prompt, provider="Not A Name")


def test_a_run_is_finished_once_and_nothing_else_about_it_changes(scene: Scene) -> None:
    conn = scene.conn
    row = conn.execute("SELECT finished_at FROM eval_run WHERE id = %s", (scene.run,)).fetchone()
    assert row is not None
    assert row["finished_at"] is None

    for change in ("provider = 'other'", "started_at = now()", "finished_at = NULL"):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute(
                f"UPDATE eval_run SET {change} WHERE id = %s",  # noqa: S608  (constant text)
                (scene.run,),
            )
    conn.execute("UPDATE eval_run SET finished_at = clock_timestamp() WHERE id = %s", (scene.run,))
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("UPDATE eval_run SET finished_at = now() WHERE id = %s", (scene.run,))
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM eval_run WHERE id = %s", (scene.run,))


def test_a_run_cannot_finish_before_it_started(scene: Scene) -> None:
    with pytest.raises(errors.CheckViolation):
        scene.conn.execute(
            "UPDATE eval_run SET finished_at = started_at - interval '1 second' WHERE id = %s",
            (scene.run,),
        )


# --- results ------------------------------------------------------------------------------------


def test_a_result_can_be_recorded(scene: Scene) -> None:
    assert scene.result()


def test_a_run_has_one_result_per_case_and_a_call_belongs_to_one_result(scene: Scene) -> None:
    scene.result()
    with pytest.raises(errors.UniqueViolation):
        scene.result(invocation_id=new_invocation(scene.conn, scene.prompt))
    other_case = new_case(scene.conn, scene.dataset, key="case-2")
    with pytest.raises(errors.UniqueViolation):
        scene.result(case_id=other_case)  # the same call, a different case


def test_a_result_cannot_be_for_a_case_of_another_dataset(scene: Scene) -> None:
    other_dataset = new_dataset(scene.conn, name="other-set")
    foreign_case = new_case(scene.conn, other_dataset)
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(case_id=foreign_case)


def test_a_result_cannot_claim_a_dataset_other_than_its_runs(scene: Scene) -> None:
    other_dataset = new_dataset(scene.conn, name="other-set")
    case = new_case(scene.conn, other_dataset)
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(case_id=case, dataset_id=other_dataset)


def test_a_result_needs_a_call_that_used_the_prompt_the_run_was_testing(scene: Scene) -> None:
    other_prompt = new_prompt(scene.conn, name="other_prompt")
    stranger = new_invocation(scene.conn, other_prompt)
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(invocation_id=stranger)


def test_a_result_must_agree_with_the_call_about_its_outcome(scene: Scene) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(outcome="schema_invalid")  # the call was ok


def test_a_result_must_agree_with_the_call_about_how_many_attempts_it_took(scene: Scene) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(attempts=2)  # the call was the first attempt
    with pytest.raises(errors.CheckViolation):
        scene.result(attempts=0)


def test_a_result_for_a_retried_case_points_at_the_last_call(scene: Scene) -> None:
    conn = scene.conn
    failed = new_invocation(
        conn, scene.prompt, outcome="unparseable", reason_codes=["json_invalid"]
    )
    last = new_invocation(
        conn,
        scene.prompt,
        attempt=2,
        retry_of_invocation_id=failed,
        outcome="schema_invalid",
        reason_codes=["missing"],
    )
    assert scene.result(invocation_id=last, outcome="schema_invalid", attempts=2)


def test_a_result_names_a_run_a_case_and_a_call_that_exist(scene: Scene) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(run_id=uuid4())
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(case_id=uuid4())
    with pytest.raises(errors.ForeignKeyViolation):
        scene.result(invocation_id=uuid4())


def test_results_are_never_edited_or_deleted(scene: Scene) -> None:
    result = scene.result()
    with pytest.raises(errors.IntegrityConstraintViolation):
        scene.conn.execute("UPDATE eval_result SET attempts = 1 WHERE id = %s", (result,))
    with pytest.raises(errors.IntegrityConstraintViolation):
        scene.conn.execute("DELETE FROM eval_result WHERE id = %s", (result,))
