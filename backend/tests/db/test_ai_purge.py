"""Purging the stored text of AI calls (DATA-MODEL 3.15, rule 4).

A purge clears raw output and captured input and leaves everything else about the call exactly as it
was. It must never invalidate anything that points at the call.
"""

import threading
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import invocation_service, structured_output
from medatlas.ai.type.invocation import Invocation
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from tests.ai_support import ECHO, completion, key
from tests.db.ai_helpers import (
    new_case,
    new_dataset,
    new_eval_run,
    new_invocation,
    new_payload,
    new_prompt,
    new_result,
)


def make_call(db: Database, topic: str, *, capture: bool = True) -> Invocation:
    provider = FakeProvider({key(topic): [completion()]})
    result = structured_output.generate(db, provider, ECHO, {"topic": topic}, capture_input=capture)
    return result.final


def payload_row(db: Database, invocation: Invocation) -> dict[str, object] | None:
    with db.transaction() as conn:
        return conn.execute(
            "SELECT raw_output, captured_input, purged_at FROM ai_invocation_payload "
            "WHERE invocation_id = %s",
            (invocation.id,),
        ).fetchone()


def test_a_purge_clears_the_text_and_marks_the_payload_and_the_call(db: Database) -> None:
    call = make_call(db, "pears")
    before = payload_row(db, call)
    assert before is not None
    assert before["raw_output"]
    assert before["captured_input"]

    purged = invocation_service.purge_payloads(db, older_than=timedelta(0))

    assert purged == 1
    after = payload_row(db, call)
    assert after is not None
    assert after["raw_output"] is None
    assert after["captured_input"] is None
    assert after["purged_at"] is not None
    assert invocation_service.get_invocation(db, call.id).payload_state == "purged"


def test_a_purge_leaves_every_other_fact_about_the_call_untouched(db: Database) -> None:
    call = make_call(db, "pears")
    invocation_service.purge_payloads(db, older_than=timedelta(0))
    after = invocation_service.get_invocation(db, call.id)
    assert after == replace(call, payload_state="purged")
    assert after.output_hash == call.output_hash  # the hash still proves what the model said
    assert after.output_chars == call.output_chars
    assert after.input_hash == call.input_hash
    assert after.outcome == "ok"


def test_purging_again_changes_nothing(db: Database) -> None:
    make_call(db, "pears")
    assert invocation_service.purge_payloads(db, older_than=timedelta(0)) == 1
    assert invocation_service.purge_payloads(db, older_than=timedelta(0)) == 0


def test_only_calls_older_than_the_window_are_purged(db: Database) -> None:
    with db.transaction() as conn:
        prompt = new_prompt(conn)
        old = new_invocation(
            conn, prompt, payload_state="retained", created_at="2026-01-01T00:00:00Z"
        )
        new_payload(conn, old, raw_output="old text")
        recent = new_invocation(conn, prompt, payload_state="retained")
        new_payload(conn, recent, raw_output="recent text")

    assert invocation_service.purge_payloads(db, older_than=timedelta(days=30)) == 1

    with db.transaction() as conn:
        rows = {
            row["invocation_id"]: row["raw_output"]
            for row in conn.execute(
                "SELECT invocation_id, raw_output FROM ai_invocation_payload"
            ).fetchall()
        }
    assert rows == {old: None, recent: "recent text"}


def test_calls_that_kept_nothing_are_not_touched(db: Database) -> None:
    with db.transaction() as conn:
        none = new_invocation(conn, new_prompt(conn), payload_state="none")
    assert invocation_service.purge_payloads(db, older_than=timedelta(0)) == 0
    assert invocation_service.get_invocation(db, none).payload_state == "none"


def test_something_that_points_at_a_call_stays_valid_after_a_purge(db: Database) -> None:
    call = make_call(db, "pears")
    with db.transaction() as conn:
        dataset = new_dataset(conn)
        case = new_case(conn, dataset)
        run = new_eval_run(conn, dataset, call.prompt_version_id)
        result = new_result(
            conn,
            run_id=run,
            case_id=case,
            dataset_id=dataset,
            prompt_id=call.prompt_version_id,
            invocation_id=call.id,
        )

    invocation_service.purge_payloads(db, older_than=timedelta(0))

    with db.transaction() as conn:
        row = conn.execute(
            "SELECT r.outcome, i.outcome AS call_outcome FROM eval_result AS r "
            "JOIN ai_invocation AS i ON i.id = r.ai_invocation_id WHERE r.id = %s",
            (result,),
        ).fetchone()
    assert row == {"outcome": "ok", "call_outcome": "ok"}


def test_two_purges_at_once_purge_each_payload_once(db: Database) -> None:
    for index in range(12):
        make_call(db, f"topic {index}")
    counts: list[int] = []
    errors: list[BaseException] = []
    barrier = threading.Barrier(2)

    def purge() -> None:
        try:
            barrier.wait()
            counts.append(invocation_service.purge_payloads(db, older_than=timedelta(0)))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=purge) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert sum(counts) == 12
    with db.transaction() as conn:
        remaining = conn.execute(
            "SELECT count(*) AS n FROM ai_invocation_payload WHERE purged_at IS NULL"
        ).fetchone()
    assert remaining == {"n": 0}


def test_a_missing_invocation_is_reported_as_not_found(db: Database) -> None:
    with pytest.raises(AppError) as error:
        invocation_service.get_invocation(db, uuid4())
    assert error.value.code == "invocation_not_found"
    assert invocation_service.get_payload(db, uuid4()) is None
