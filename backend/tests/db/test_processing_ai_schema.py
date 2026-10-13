"""What the database requires of a run that calls a model (migration 0010, ADR-0013 amendment).

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.ai_helpers import new_prompt
from tests.db.helpers import _QUEUED_AT, new_document, new_extract_run, new_run, new_version


@pytest.fixture
def parsed(conn: Connection) -> tuple[UUID, UUID, UUID]:
    """A version with a succeeded parse, and a prompt version: (version, parse run, prompt)."""
    version = new_version(conn, new_document(conn))
    return version, new_run(conn, version, status="succeeded"), new_prompt(conn)


# --- what an extract run is ---------------------------------------------------------------------


def test_an_extract_run_works_on_a_parse_with_a_prompt_provider_and_model(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    assert new_extract_run(conn, version, parse, prompt)


def test_extract_is_a_known_stage_and_others_are_not(conn: Connection) -> None:
    version = new_version(conn, new_document(conn))
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, stage="chunk")


def test_an_extract_run_needs_its_parse_prompt_provider_and_model(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    for missing in ("parent_run_id", "prompt_version_id", "provider", "model"):
        columns: dict[str, Any] = {
            "stage": "extract",
            "component_name": "extract_conditions",
            "parent_run_id": parse,
            "prompt_version_id": prompt,
            "provider": "replay",
            "model": "recorded-model-1",
            missing: None,
        }
        with pytest.raises(errors.CheckViolation):
            new_run(conn, version, **columns)


def test_a_parse_run_names_none_of_them(conn: Connection, parsed: tuple[UUID, UUID, UUID]) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, component_version="2", parent_run_id=parse)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, component_version="3", prompt_version_id=prompt)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, component_version="4", provider="replay")


@pytest.mark.parametrize("provider", ["", "Replay", "has space", "9x"])
def test_a_provider_is_a_short_lowercase_name(
    conn: Connection, parsed: tuple[UUID, UUID, UUID], provider: str
) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(conn, version, parse, prompt, provider=provider)


@pytest.mark.parametrize("model", ["", " ", "m m", "model\n", "-model", "m" * 101])
def test_a_model_is_an_identifier(
    conn: Connection, parsed: tuple[UUID, UUID, UUID], model: str
) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(conn, version, parse, prompt, model=model)


def test_the_input_must_be_a_parse_run(conn: Connection, parsed: tuple[UUID, UUID, UUID]) -> None:
    version, parse, prompt = parsed
    another_extract = new_extract_run(conn, version, parse, prompt)
    with pytest.raises(errors.ForeignKeyViolation):
        new_extract_run(conn, version, another_extract, prompt, component_version="2")


def test_the_input_must_be_a_run_of_the_same_version(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, _, prompt = parsed
    other_version = new_version(conn, new_document(conn), content=b"another document")
    foreign_parse = new_run(conn, other_version, status="succeeded")
    with pytest.raises(errors.ForeignKeyViolation):
        new_extract_run(conn, version, foreign_parse, prompt)
    with pytest.raises(errors.ForeignKeyViolation):
        new_extract_run(conn, version, uuid4(), prompt)


def test_the_prompt_version_must_exist(conn: Connection, parsed: tuple[UUID, UUID, UUID]) -> None:
    version, parse, _ = parsed
    with pytest.raises(errors.ForeignKeyViolation):
        new_extract_run(conn, version, parse, uuid4())


# --- the same work is not queued twice ----------------------------------------------------------


def test_the_same_extraction_is_not_queued_or_stored_twice(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    new_extract_run(conn, version, parse, prompt)
    with pytest.raises(errors.UniqueViolation):
        new_extract_run(conn, version, parse, prompt)
    with pytest.raises(errors.UniqueViolation):
        new_extract_run(conn, version, parse, prompt, status="succeeded")


def test_a_different_model_a_different_parse_or_a_different_provider_is_different_work(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    new_extract_run(conn, version, parse, prompt)
    assert new_extract_run(conn, version, parse, prompt, model="another-model-1")
    assert new_extract_run(conn, version, parse, prompt, provider="anthropic")
    second_parse = new_run(conn, version, status="succeeded", component_version="2")
    assert new_extract_run(conn, version, second_parse, prompt)


def test_a_failed_extraction_does_not_block_asking_again(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    new_extract_run(conn, version, parse, prompt, status="failed")
    assert new_extract_run(conn, version, parse, prompt)


def test_two_parses_of_one_version_are_still_one_piece_of_work(conn: Connection) -> None:
    """No parent, provider, or model on a parse still counts as the same, as it did before 0010."""
    version = new_version(conn, new_document(conn))
    new_run(conn, version)
    with pytest.raises(errors.UniqueViolation):
        new_run(conn, version)


# --- the error codes a model-backed stage can fail with -----------------------------------------


@pytest.mark.parametrize(
    "code",
    ["provider_unavailable", "no_recorded_response", "model_refused", "model_output_invalid"],
)
def test_a_model_backed_stage_can_fail_with_its_own_codes(
    conn: Connection, parsed: tuple[UUID, UUID, UUID], code: str
) -> None:
    version, parse, prompt = parsed
    assert new_extract_run(conn, version, parse, prompt, status="failed", error_code=code)


def test_other_codes_are_still_refused(conn: Connection, parsed: tuple[UUID, UUID, UUID]) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(conn, version, parse, prompt, status="failed", error_code="on_fire")


# --- the validation summary ---------------------------------------------------------------------


def _summarise(
    conn: Connection, run: UUID, accepted: int, corroborated: int, rejected: int
) -> None:
    conn.execute(
        "UPDATE processing_run SET proposals_accepted = %s, proposals_corroborated = %s, "
        "proposals_rejected = %s WHERE id = %s",
        (accepted, corroborated, rejected, run),
    )


def test_a_succeeded_run_can_carry_a_summary(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    assert new_extract_run(
        conn,
        version,
        parse,
        prompt,
        status="succeeded",
        proposals_accepted=5,
        proposals_corroborated=2,
        proposals_rejected=1,
    )


def test_a_summary_is_complete_or_absent(conn: Connection, parsed: tuple[UUID, UUID, UUID]) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(conn, version, parse, prompt, status="succeeded", proposals_accepted=1)
    with pytest.raises(errors.CheckViolation):
        new_extract_run(
            conn,
            version,
            parse,
            prompt,
            status="succeeded",
            proposals_accepted=1,
            proposals_corroborated=0,
        )


def test_only_a_succeeded_run_has_a_summary(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    for status in ("queued", "running", "failed"):
        with pytest.raises(errors.CheckViolation):
            new_extract_run(
                conn,
                version,
                parse,
                prompt,
                status=status,
                proposals_accepted=1,
                proposals_corroborated=0,
                proposals_rejected=0,
            )


def test_corroborated_is_part_of_accepted_and_counts_are_not_negative(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(
            conn,
            version,
            parse,
            prompt,
            status="succeeded",
            proposals_accepted=1,
            proposals_corroborated=2,
            proposals_rejected=0,
        )
    with pytest.raises(errors.CheckViolation):
        new_extract_run(
            conn,
            version,
            parse,
            prompt,
            status="succeeded",
            proposals_accepted=0,
            proposals_corroborated=0,
            proposals_rejected=-1,
        )


def test_a_running_run_cannot_be_given_a_summary(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    run = new_extract_run(conn, version, parse, prompt, status="running")
    with pytest.raises(errors.CheckViolation):
        _summarise(conn, run, 1, 0, 0)


# --- the heartbeat ------------------------------------------------------------------------------


def test_a_running_run_can_say_it_is_alive_again_and_again(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    run = new_extract_run(conn, version, parse, prompt, status="running")
    later = _QUEUED_AT + timedelta(minutes=5)
    for moment in (later, later + timedelta(minutes=1)):
        conn.execute("UPDATE processing_run SET heartbeat_at = %s WHERE id = %s", (moment, run))
    row = conn.execute("SELECT heartbeat_at FROM processing_run WHERE id = %s", (run,)).fetchone()
    assert row is not None
    assert row["heartbeat_at"] == later + timedelta(minutes=1)


def test_a_heartbeat_never_goes_backwards_or_disappears(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    later = _QUEUED_AT + timedelta(minutes=5)
    run = new_extract_run(conn, version, parse, prompt, status="running", heartbeat_at=later)
    for value in (later - timedelta(seconds=1), None):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute("UPDATE processing_run SET heartbeat_at = %s WHERE id = %s", (value, run))


def test_a_heartbeat_cannot_be_before_the_run_started(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(
            conn, version, parse, prompt, status="running", heartbeat_at=_QUEUED_AT
        )  # started a minute later


def test_a_queued_run_has_no_heartbeat(conn: Connection, parsed: tuple[UUID, UUID, UUID]) -> None:
    version, parse, prompt = parsed
    with pytest.raises(errors.CheckViolation):
        new_extract_run(
            conn, version, parse, prompt, heartbeat_at=_QUEUED_AT + timedelta(minutes=9)
        )


def test_a_finished_run_cannot_change_even_its_heartbeat(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    run = new_extract_run(conn, version, parse, prompt, status="succeeded")
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("UPDATE processing_run SET heartbeat_at = now() WHERE id = %s", (run,))


# --- what never changes -------------------------------------------------------------------------


def test_what_a_run_was_queued_for_never_changes(
    conn: Connection, parsed: tuple[UUID, UUID, UUID]
) -> None:
    version, parse, prompt = parsed
    run = new_extract_run(conn, version, parse, prompt, status="running")
    other_parse = new_run(conn, version, status="succeeded", component_version="9")
    for change, value in (
        ("model", "another-model-1"),
        ("provider", "anthropic"),
        ("parent_run_id", other_parse),
        ("prompt_version_id", new_prompt(conn, name="another_prompt")),
    ):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute(
                f"UPDATE processing_run SET {change} = %s WHERE id = %s",  # noqa: S608  (constant column)
                (value, run),
            )
