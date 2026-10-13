"""The database itself must keep the record of AI calls honest (DATA-MODEL 3.15, ADR-0014).

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from uuid import UUID, uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.ai_helpers import HASH_A, HASH_B, new_invocation, new_payload, new_prompt

# --- prompt versions ----------------------------------------------------------------------------


def test_a_prompt_version_can_be_recorded(conn: Connection) -> None:
    assert new_prompt(conn)


@pytest.mark.parametrize("name", ["", "Echo", "1echo", "echo-test", "echo test", "e" * 51])
def test_a_prompt_name_is_a_lowercase_identifier(conn: Connection, name: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, name=name)


def test_a_prompt_needs_a_positive_version_a_template_and_a_sha256_hash(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, version=0)
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, template="")
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, content_hash="abc")
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, content_hash="A" * 64)


def test_the_output_schema_must_be_a_json_object(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, output_schema="[]")
    with pytest.raises(errors.CheckViolation):
        new_prompt(conn, output_schema='"text"')
    with pytest.raises(errors.InvalidTextRepresentation):
        new_prompt(conn, output_schema="{not json")


def test_a_name_has_one_prompt_per_version_number(conn: Connection) -> None:
    new_prompt(conn, version=1)
    with pytest.raises(errors.UniqueViolation):
        new_prompt(conn, version=1)
    assert new_prompt(conn, version=2)
    assert new_prompt(conn, name="another_prompt", version=1)


def test_a_prompt_version_never_changes_and_is_never_deleted(conn: Connection) -> None:
    prompt = new_prompt(conn)
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("UPDATE prompt_version SET template = 'changed' WHERE id = %s", (prompt,))
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM prompt_version WHERE id = %s", (prompt,))
    row = conn.execute("SELECT template FROM prompt_version WHERE id = %s", (prompt,)).fetchone()
    assert row is not None
    assert row["template"] == "Say $thing."


# --- invocations --------------------------------------------------------------------------------


def test_an_invocation_can_be_recorded(conn: Connection) -> None:
    assert new_invocation(conn, new_prompt(conn))


def test_an_invocation_names_a_prompt_version_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_invocation(conn, uuid4())


@pytest.mark.parametrize("provider", ["", "Fake", "1fake", "fake provider", "f" * 51])
def test_a_provider_is_a_short_lowercase_name(conn: Connection, provider: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, new_prompt(conn), provider=provider)


@pytest.mark.parametrize("model", ["", " ", "m m", "model\n", "-model", "m" * 101, "model;drop"])
def test_a_model_is_an_identifier_and_not_free_text(conn: Connection, model: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, new_prompt(conn), model=model)


@pytest.mark.parametrize("model", ["claude-opus-5-5", "gpt-4o-2024-08-06", "models/some-model:v1"])
def test_ordinary_model_identifiers_are_accepted(conn: Connection, model: str) -> None:
    assert new_invocation(conn, new_prompt(conn), model=model)


def test_numbers_must_be_in_range(conn: Connection) -> None:
    prompt = new_prompt(conn)
    for column, value in (
        ("latency_ms", -1),
        ("input_tokens", -1),
        ("output_tokens", -1),
        ("max_output_tokens", 0),
        ("temperature", -0.1),
        ("attempt", 0),
    ):
        with pytest.raises(errors.CheckViolation):
            new_invocation(conn, prompt, **{column: value})


def test_hashes_are_lowercase_sha256_hex(conn: Connection) -> None:
    prompt = new_prompt(conn)
    for column in ("input_hash", "output_hash"):
        for bad in ("short", "G" * 64, "A" * 64, HASH_A + "0"):
            with pytest.raises(errors.CheckViolation):
                new_invocation(conn, prompt, **{column: bad})


def test_the_outcome_is_one_of_the_known_values(conn: Connection) -> None:
    prompt = new_prompt(conn)
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, outcome="domain_invalid", reason_codes=["x"])
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, outcome="mystery", reason_codes=["x"])


def test_a_successful_call_has_no_reason_codes_and_a_failed_one_has_some(conn: Connection) -> None:
    prompt = new_prompt(conn)
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, outcome="ok", reason_codes=["json_invalid"])
    for outcome in (
        "unparseable",
        "schema_invalid",
        "refused",
        "output_too_large",
        "provider_error",
    ):
        with pytest.raises(errors.CheckViolation):
            new_invocation(conn, prompt, outcome=outcome, reason_codes=[])
        assert new_invocation(conn, prompt, outcome=outcome, reason_codes=["a_code"])


@pytest.mark.parametrize(
    "codes",
    [
        ["Has Capitals"],
        ["has space"],
        ["with,comma"],
        ["1starts_with_digit"],
        ["quote'"],
        ["a" * 65],
        [""],
        ["a_code", "bad code"],
        ["line\nbreak"],
        ["a_code", None],
        [f"x{i}" for i in range(33)],
    ],
)
def test_reason_codes_are_short_codes_so_no_text_can_be_stored_in_them(
    conn: Connection, codes: list[str | None]
) -> None:
    with pytest.raises((errors.CheckViolation, errors.NotNullViolation)):
        new_invocation(conn, new_prompt(conn), outcome="schema_invalid", reason_codes=codes)


def test_several_reason_codes_are_allowed(conn: Connection) -> None:
    codes = ["missing", "extra_forbidden", "int_type", "dotted.code"]
    assert new_invocation(conn, new_prompt(conn), outcome="schema_invalid", reason_codes=codes)


def test_a_parsed_answer_records_a_hash_and_a_size_and_they_come_together(conn: Connection) -> None:
    prompt = new_prompt(conn)
    for outcome in ("ok", "unparseable", "schema_invalid"):
        codes = [] if outcome == "ok" else ["a_code"]
        with pytest.raises(errors.CheckViolation):
            new_invocation(
                conn,
                prompt,
                outcome=outcome,
                reason_codes=codes,
                output_hash=None,
                output_chars=None,
            )
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, output_hash=HASH_B, output_chars=None)
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, output_hash=None, output_chars=3)
    assert new_invocation(
        conn,
        prompt,
        outcome="provider_error",
        reason_codes=["unavailable"],
        output_hash=None,
        output_chars=None,
    )


def test_the_payload_state_is_one_of_the_known_values(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, new_prompt(conn), payload_state="deleted")


# --- retries ------------------------------------------------------------------------------------


def _failed_first_attempt(conn: Connection) -> tuple[UUID, UUID]:
    prompt = new_prompt(conn)
    first = new_invocation(conn, prompt, outcome="unparseable", reason_codes=["json_invalid"])
    return prompt, first


def test_a_retry_names_the_attempt_before_it(conn: Connection) -> None:
    prompt, first = _failed_first_attempt(conn)
    assert new_invocation(conn, prompt, attempt=2, retry_of_invocation_id=first)


def test_the_first_attempt_has_no_predecessor_and_later_ones_do(conn: Connection) -> None:
    prompt, first = _failed_first_attempt(conn)
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, attempt=1, retry_of_invocation_id=first)
    with pytest.raises(errors.CheckViolation):
        new_invocation(conn, prompt, attempt=2)


def test_a_retry_must_use_the_same_prompt_version(conn: Connection) -> None:
    _, first = _failed_first_attempt(conn)
    other_prompt = new_prompt(conn, name="other_prompt")
    with pytest.raises(errors.ForeignKeyViolation):
        new_invocation(conn, other_prompt, attempt=2, retry_of_invocation_id=first)


def test_a_retry_must_name_an_invocation_that_exists(conn: Connection) -> None:
    prompt = new_prompt(conn)
    with pytest.raises(errors.ForeignKeyViolation):
        new_invocation(conn, prompt, attempt=2, retry_of_invocation_id=uuid4())


def test_an_invocation_is_retried_at_most_once(conn: Connection) -> None:
    prompt, first = _failed_first_attempt(conn)
    second = new_invocation(
        conn,
        prompt,
        attempt=2,
        retry_of_invocation_id=first,
        outcome="schema_invalid",
        reason_codes=["missing"],
    )
    with pytest.raises(errors.UniqueViolation):
        new_invocation(conn, prompt, attempt=2, retry_of_invocation_id=first)
    assert new_invocation(conn, prompt, attempt=3, retry_of_invocation_id=second)


# --- immutability -------------------------------------------------------------------------------


def test_an_invocation_never_changes_apart_from_its_payload_flag(conn: Connection) -> None:
    invocation = new_invocation(conn, new_prompt(conn), payload_state="retained")
    for assignment in (
        "outcome = 'refused', reason_codes = ARRAY['x']",
        "latency_ms = 1",
        "model = 'other-model'",
        "input_hash = repeat('c', 64)",
        "attempt = 2",
    ):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute(
                f"UPDATE ai_invocation SET {assignment} WHERE id = %s",  # noqa: S608  (constant text)
                (invocation,),
            )
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM ai_invocation WHERE id = %s", (invocation,))


def test_the_payload_flag_can_only_move_from_retained_to_purged(conn: Connection) -> None:
    prompt = new_prompt(conn)
    kept = new_invocation(conn, prompt, payload_state="retained")
    conn.execute("UPDATE ai_invocation SET payload_state = 'purged' WHERE id = %s", (kept,))
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("UPDATE ai_invocation SET payload_state = 'retained' WHERE id = %s", (kept,))
    nothing = new_invocation(conn, prompt, payload_state="none")
    for state in ("retained", "purged"):
        with pytest.raises(errors.IntegrityConstraintViolation):
            conn.execute(
                "UPDATE ai_invocation SET payload_state = %s WHERE id = %s", (state, nothing)
            )


# --- payloads -----------------------------------------------------------------------------------


def test_a_payload_holds_output_input_or_both(conn: Connection) -> None:
    prompt = new_prompt(conn)
    new_payload(conn, new_invocation(conn, prompt), raw_output="{}")
    new_payload(conn, new_invocation(conn, prompt), raw_output=None, captured_input="the input")
    new_payload(conn, new_invocation(conn, prompt), raw_output="", captured_input="the input")


def test_a_kept_payload_must_hold_some_text(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_payload(conn, new_invocation(conn, new_prompt(conn)), raw_output=None)


def test_a_payload_belongs_to_one_invocation_that_exists(conn: Connection) -> None:
    invocation = new_invocation(conn, new_prompt(conn))
    new_payload(conn, invocation)
    with pytest.raises(errors.UniqueViolation):
        new_payload(conn, invocation)
    with pytest.raises(errors.ForeignKeyViolation):
        new_payload(conn, uuid4())


def test_a_purged_payload_holds_no_text(conn: Connection) -> None:
    prompt = new_prompt(conn)
    with pytest.raises(errors.CheckViolation):
        new_payload(
            conn, new_invocation(conn, prompt), raw_output="text", purged_at="2026-10-13T00:00Z"
        )
    with pytest.raises(errors.CheckViolation):
        new_payload(
            conn,
            new_invocation(conn, prompt),
            raw_output=None,
            captured_input="text",
            purged_at="2026-10-13T00:00Z",
        )
    new_payload(conn, new_invocation(conn, prompt), raw_output=None, purged_at="2026-10-13T00:00Z")


def test_a_payload_is_only_ever_purged_once_and_never_deleted(conn: Connection) -> None:
    invocation = new_invocation(conn, new_prompt(conn), payload_state="retained")
    new_payload(conn, invocation, raw_output="secret model text", captured_input="secret input")

    for change in (
        "raw_output = 'edited'",
        "captured_input = NULL",
        "raw_output = NULL, captured_input = NULL",  # clears text without saying it was purged
    ):
        with pytest.raises((errors.IntegrityConstraintViolation, errors.CheckViolation)):
            conn.execute(
                f"UPDATE ai_invocation_payload SET {change} WHERE invocation_id = %s",  # noqa: S608  (constant text)
                (invocation,),
            )
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM ai_invocation_payload WHERE invocation_id = %s", (invocation,))

    conn.execute(
        "UPDATE ai_invocation_payload SET raw_output = NULL, captured_input = NULL, "
        "purged_at = now() WHERE invocation_id = %s",
        (invocation,),
    )
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(
            "UPDATE ai_invocation_payload SET purged_at = now() WHERE invocation_id = %s",
            (invocation,),
        )
    row = conn.execute(
        "SELECT raw_output, captured_input FROM ai_invocation_payload WHERE invocation_id = %s",
        (invocation,),
    ).fetchone()
    assert row == {"raw_output": None, "captured_input": None}


def test_no_other_table_points_at_a_payload(conn: Connection) -> None:
    """Purging must never invalidate trusted data, so nothing may depend on a payload row."""
    rows = conn.execute(
        """
        SELECT conrelid::regclass::text AS referencing_table
        FROM pg_constraint
        WHERE contype = 'f' AND confrelid = 'ai_invocation_payload'::regclass
        """
    ).fetchall()
    assert rows == []
