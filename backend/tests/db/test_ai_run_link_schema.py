"""What the database requires of a call made for a run, and of a reply with rejected proposals.

Migration 0011. Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from uuid import UUID, uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.ai_helpers import new_invocation, new_prompt, new_rejection
from tests.db.helpers import new_document, new_extract_run, new_run, new_version


@pytest.fixture
def stage(conn: Connection) -> tuple[UUID, UUID]:
    """An extract run and the prompt version it uses: (run, prompt)."""
    version = new_version(conn, new_document(conn))
    prompt = new_prompt(conn)
    parse = new_run(conn, version, status="succeeded")
    return new_extract_run(conn, version, parse, prompt, status="running"), prompt


# --- the run link -------------------------------------------------------------------------------


def test_a_call_can_be_made_for_a_run_that_uses_its_prompt_and_provider(
    conn: Connection, stage: tuple[UUID, UUID]
) -> None:
    run, prompt = stage
    invocation = new_invocation(conn, prompt, processing_run_id=run, provider="replay")
    row = conn.execute(
        "SELECT processing_run_id FROM ai_invocation WHERE id = %s", (invocation,)
    ).fetchone()
    assert row == {"processing_run_id": run}


def test_a_call_made_outside_a_run_has_none(conn: Connection) -> None:
    assert new_invocation(conn, new_prompt(conn))  # the evaluation smoke task


def test_a_call_must_name_a_run_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):  # the provider check or the key
        new_invocation(conn, new_prompt(conn), processing_run_id=uuid4(), provider="replay")


def test_a_run_uses_one_prompt_version_so_a_call_with_another_is_refused(
    conn: Connection, stage: tuple[UUID, UUID]
) -> None:
    run, _ = stage
    other_prompt = new_prompt(conn, name="another_prompt")
    with pytest.raises(errors.ForeignKeyViolation):
        new_invocation(conn, other_prompt, processing_run_id=run, provider="replay")


def test_a_run_uses_one_provider_so_a_call_with_another_is_refused(
    conn: Connection, stage: tuple[UUID, UUID]
) -> None:
    run, prompt = stage
    with pytest.raises(errors.IntegrityConstraintViolation, match="provider of the run"):
        new_invocation(conn, prompt, processing_run_id=run, provider="anthropic")


def test_a_run_that_names_no_prompt_cannot_have_calls(conn: Connection) -> None:
    version = new_version(conn, new_document(conn))
    parse = new_run(conn, version, status="succeeded")
    with pytest.raises(errors.IntegrityConstraintViolation):  # no prompt, no provider to match
        new_invocation(conn, new_prompt(conn), processing_run_id=parse, provider="fake")


def test_a_call_cannot_be_moved_to_another_run(conn: Connection, stage: tuple[UUID, UUID]) -> None:
    run, prompt = stage
    invocation = new_invocation(conn, prompt, processing_run_id=run, provider="replay")
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(
            "UPDATE ai_invocation SET processing_run_id = NULL WHERE id = %s", (invocation,)
        )


# --- domain_invalid and its rejections ----------------------------------------------------------


def _domain_invalid(conn: Connection, prompt: UUID, *rejections: dict[str, object]) -> UUID:
    """Write a domain_invalid call with its rejections in one transaction."""
    with conn.transaction():
        invocation = new_invocation(
            conn, prompt, outcome="domain_invalid", reason_codes=["quote_not_found"]
        )
        for index, rejection in enumerate(rejections):
            new_rejection(conn, invocation, proposal_index=index, **rejection)
    return invocation


def test_a_domain_invalid_call_lists_the_proposals_it_rejected(conn: Connection) -> None:
    prompt = new_prompt(conn)
    invocation = _domain_invalid(
        conn, prompt, {}, {"layer": "domain", "reason_code": "value_not_in_quote"}
    )
    rows = conn.execute(
        "SELECT proposal_index, layer, reason_code::text AS code FROM ai_invocation_rejection "
        "WHERE invocation_id = %s ORDER BY proposal_index",
        (invocation,),
    ).fetchall()
    assert rows == [
        {"proposal_index": 0, "layer": "evidence", "code": "quote_not_found"},
        {"proposal_index": 1, "layer": "domain", "code": "value_not_in_quote"},
    ]


def test_a_domain_invalid_call_with_no_rejections_is_refused_at_commit(conn: Connection) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="list the proposals"):
        new_invocation(conn, new_prompt(conn), outcome="domain_invalid", reason_codes=["x"])


def test_a_domain_invalid_call_needs_reason_codes_like_any_failure(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation), conn.transaction():
        new_invocation(conn, new_prompt(conn), outcome="domain_invalid", reason_codes=[])


def test_a_domain_invalid_call_has_the_output_it_judged(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation), conn.transaction():
        new_invocation(
            conn,
            new_prompt(conn),
            outcome="domain_invalid",
            reason_codes=["x"],
            output_hash=None,
            output_chars=None,
        )


def test_only_a_domain_invalid_call_has_rejections(conn: Connection) -> None:
    ok = new_invocation(conn, new_prompt(conn))
    with pytest.raises(errors.ForeignKeyViolation):
        new_rejection(conn, ok)


def test_a_rejection_names_a_call_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_rejection(conn, uuid4())


def _reject(conn: Connection, prompt: UUID, *rejections: dict[str, object]) -> None:
    """A domain_invalid call with these rejections (the same index unless one is given)."""
    with conn.transaction():
        invocation = new_invocation(
            conn, prompt, outcome="domain_invalid", reason_codes=["quote_not_found"]
        )
        for rejection in rejections:
            new_rejection(conn, invocation, **rejection)


def test_a_proposal_is_rejected_once(conn: Connection) -> None:
    with pytest.raises(errors.UniqueViolation):
        _reject(conn, new_prompt(conn), {}, {"reason_code": "quote_ambiguous"})


def test_a_rejection_has_a_position_a_known_layer_and_a_code_not_text(conn: Connection) -> None:
    prompt = new_prompt(conn)
    for column, value in (
        ("proposal_index", -1),
        ("layer", "policy"),
        ("reason_code", "Has Capitals"),
        ("reason_code", "a reason with spaces"),
        ("reason_code", ""),
        ("reason_code", "x" * 65),
    ):
        with pytest.raises(errors.CheckViolation):
            _reject(conn, prompt, {column: value})


def test_rejections_are_never_edited_or_deleted(conn: Connection) -> None:
    invocation = _domain_invalid(conn, new_prompt(conn), {})
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(
            "UPDATE ai_invocation_rejection SET reason_code = 'other' WHERE invocation_id = %s",
            (invocation,),
        )
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM ai_invocation_rejection WHERE invocation_id = %s", (invocation,))
