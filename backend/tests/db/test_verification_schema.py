"""The database itself keeps human verification honest.

Migration 0015 (ADR-0018). Each test writes valid rows with the helpers and then breaks one rule:
a fact cannot be decided without a decision, the transition must be legal and start where the fact
is, the decision must be the next number and the fact must point at it, only the verification
state may change, and a corrected revision is a reviewer's, whole, and the result of a `correct`
decision.
"""

from typing import Any

import pytest
from psycopg import errors

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.db import Connection
from tests.db.fact_helpers import (
    OBS_TEXT,
    Scene,
    make_scene,
    write_fact,
    write_observation,
)
from tests.db.verification_helpers import (
    STATE_AFTER,
    correct,
    decide,
    insert_decision,
    move_fact,
    new_reviewer,
    state_of,
    write_correction_revision,
)


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn)


# --- a new fact is unverified, with nothing behind it --------------------------------------------


def test_a_new_fact_is_unverified_and_has_no_decision(scene: Scene) -> None:
    fact = write_fact(scene)
    assert state_of(scene.conn, fact) == ("unverified", None)


# --- the legal transitions -----------------------------------------------------------------------


@pytest.mark.parametrize("decision", ["verify", "reject"])
def test_an_unverified_fact_can_be_verified_or_rejected(scene: Scene, decision: str) -> None:
    fact = write_fact(scene)
    decide(scene.conn, fact, decision)
    assert state_of(scene.conn, fact) == (STATE_AFTER[decision], 1)


def test_an_unverified_fact_can_be_corrected(scene: Scene) -> None:
    fact = write_fact(scene)
    correct(scene.conn, fact)
    assert state_of(scene.conn, fact) == ("corrected", 1)


@pytest.mark.parametrize("decision", ["verify", "reject", "correct"])
def test_any_decided_fact_can_be_reopened_and_decided_again(scene: Scene, decision: str) -> None:
    fact = write_fact(scene)
    if decision == "correct":
        correct(scene.conn, fact)
    else:
        decide(scene.conn, fact, decision)
    revision = 2 if decision == "correct" else 1
    decide(
        scene.conn,
        fact,
        "reopen",
        number=2,
        from_state=STATE_AFTER[decision],
        revision=revision,
        reason=None,
    )
    assert state_of(scene.conn, fact) == ("unverified", 2)
    decide(scene.conn, fact, "verify", number=3, revision=revision)
    assert state_of(scene.conn, fact) == ("verified", 3)


def _decision_in_one_transaction(
    scene: Scene,
    fact: Any,
    decision: str,
    *,
    number: int,
    from_state: str,
    revision: int,
    new_revision: bool = False,
    reviewer: Any = LOCAL_USER_ID,
    move_to: str | None = None,
) -> None:
    """A decision, the revision it concerns if new, and the move of the fact, in one commit."""
    with scene.conn.transaction():
        if new_revision:
            write_correction_revision(scene.conn, fact, number=revision)
        insert_decision(
            scene.conn,
            fact,
            decision=decision,
            number=number,
            from_state=from_state,
            revision=revision,
            reviewer=reviewer,
        )
        if move_to is not None:
            move_fact(scene.conn, fact, state=move_to, number=number)


def _put_in_state(scene: Scene, fact: Any, state: str) -> tuple[int, int]:
    """Bring a fact legitimately to `state`; return the next decision number and its revision."""
    if state == "unverified":
        return 1, 1
    if state == "corrected":
        correct(scene.conn, fact)
        return 2, 2
    decide(scene.conn, fact, {"verified": "verify", "rejected": "reject"}[state])
    return 2, 1


@pytest.mark.parametrize(
    ("decision", "from_state"),
    [
        ("verify", "verified"),
        ("verify", "corrected"),
        ("verify", "rejected"),
        ("reject", "verified"),
        ("reject", "rejected"),
        ("correct", "verified"),  # a verified fact is reopened first
        ("correct", "corrected"),
        ("reopen", "unverified"),  # nothing to reopen
    ],
)
def test_an_illegal_transition_is_refused(scene: Scene, decision: str, from_state: str) -> None:
    """The fact is really in `from_state`, so only the transition rule itself can refuse this."""
    fact = write_fact(scene)
    number, revision = _put_in_state(scene, fact, from_state)
    new_revision = decision == "correct" and from_state != "corrected"
    with pytest.raises(errors.CheckViolation, match="verification_decision_transition"):
        _decision_in_one_transaction(
            scene,
            fact,
            decision,
            number=number,
            from_state=from_state,
            revision=revision + 1 if new_revision else revision,
            new_revision=new_revision,
        )


def test_a_decision_cannot_lead_to_a_state_it_does_not_produce(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.CheckViolation):
        insert_decision(
            scene.conn,
            fact,
            decision="verify",
            number=1,
            from_state="unverified",
            to_state="rejected",
        )


# --- no decided state without a decision ---------------------------------------------------------


@pytest.mark.parametrize("state", ["verified", "corrected", "rejected"])
def test_a_fact_cannot_be_given_a_decided_state_without_a_decision(
    scene: Scene, state: str
) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.CheckViolation, match="fact_state_has_decision"):
        scene.conn.execute("UPDATE fact SET verification_state = %s WHERE id = %s", (state, fact))
    assert state_of(scene.conn, fact) == ("unverified", None)


def test_a_fact_cannot_point_at_a_decision_that_does_not_exist(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.ForeignKeyViolation, match="fact_state_is_its_latest_decision"):
        move_fact(scene.conn, fact, state="verified", number=1)


def test_a_fact_cannot_take_a_state_other_than_its_decision_produced(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.ForeignKeyViolation, match="fact_state_is_its_latest_decision"):
        _decision_in_one_transaction(
            scene, fact, "verify", number=1, from_state="unverified", revision=1, move_to="rejected"
        )
    assert state_of(scene.conn, fact) == ("unverified", None)


def test_a_decision_without_the_fact_moving_onto_it_is_refused_at_commit(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="latest decision"):
        decide(scene.conn, fact, "verify", move=False)
    assert state_of(scene.conn, fact) == ("unverified", None)


def test_a_fact_cannot_be_moved_back_onto_an_old_decision(scene: Scene) -> None:
    fact = write_fact(scene)
    decide(scene.conn, fact, "verify")
    decide(scene.conn, fact, "reopen", number=2, from_state="verified", reason=None)
    # Decision 1 did produce `verified`, so the foreign key alone would allow this.
    with (
        pytest.raises(errors.IntegrityConstraintViolation, match="latest decision"),
        scene.conn.transaction(),
    ):
        move_fact(scene.conn, fact, state="verified", number=1)
    assert state_of(scene.conn, fact) == ("unverified", 2)


# --- a decision starts where the fact is, and is the next number ---------------------------------


def test_a_decision_must_start_from_the_facts_current_state(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="current state"):
        insert_decision(
            scene.conn, fact, decision="reopen", number=1, from_state="verified", reason=None
        )


def test_decisions_are_numbered_one_after_another(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="one after another"):
        insert_decision(scene.conn, fact, decision="verify", number=2, from_state="unverified")
    decide(scene.conn, fact, "verify")
    with pytest.raises(errors.IntegrityConstraintViolation, match="one after another"):
        insert_decision(scene.conn, fact, decision="reopen", number=1, from_state="verified")


def test_a_decision_concerns_the_facts_current_revision(scene: Scene) -> None:
    fact = write_fact(scene)
    correct(scene.conn, fact)
    decide(scene.conn, fact, "reopen", number=2, from_state="corrected", revision=2, reason=None)
    with pytest.raises(errors.IntegrityConstraintViolation, match="current revision"):
        insert_decision(
            scene.conn, fact, decision="verify", number=3, from_state="unverified", revision=1
        )


# --- reasons -------------------------------------------------------------------------------------


@pytest.mark.parametrize("decision", ["reject", "correct"])
def test_a_correction_and_a_rejection_need_a_reason(scene: Scene, decision: str) -> None:
    fact = write_fact(scene)
    if decision == "correct":
        with pytest.raises(errors.CheckViolation, match="reason_required"):
            correct_without_reason(scene, fact)
    else:
        with pytest.raises(errors.CheckViolation, match="reason_required"):
            insert_decision(
                scene.conn, fact, decision="reject", number=1, from_state="unverified", reason=None
            )


def correct_without_reason(scene: Scene, fact: Any) -> None:
    with scene.conn.transaction():
        write_correction_revision(scene.conn, fact)
        insert_decision(
            scene.conn,
            fact,
            decision="correct",
            number=1,
            from_state="unverified",
            revision=2,
            reason=None,
        )


@pytest.mark.parametrize("reason", ["", "   ", "x" * 1001])
def test_a_reason_is_some_words_but_not_a_book(scene: Scene, reason: str) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.CheckViolation):
        insert_decision(
            scene.conn, fact, decision="verify", number=1, from_state="unverified", reason=reason
        )
    decide(scene.conn, fact, "verify", reason="x" * 1000)
    assert state_of(scene.conn, fact) == ("verified", 1)


def test_a_verification_or_a_reopening_needs_no_reason(scene: Scene) -> None:
    fact = write_fact(scene)
    decide(scene.conn, fact, "verify", reason=None)
    decide(scene.conn, fact, "reopen", number=2, from_state="verified", reason=None)
    assert state_of(scene.conn, fact) == ("unverified", 2)


# --- the reviewer and the record -----------------------------------------------------------------


def test_a_decision_names_a_real_reviewer(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.ForeignKeyViolation):
        insert_decision(
            scene.conn,
            fact,
            decision="verify",
            number=1,
            from_state="unverified",
            reviewer=scene.run,  # not a user
        )


def test_decisions_are_never_changed_or_deleted(scene: Scene) -> None:
    fact = write_fact(scene)
    decide(scene.conn, fact, "verify")
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute("UPDATE verification_decision SET reason = 'changed'")
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute("DELETE FROM verification_decision")


# --- a fact changes in its state and nowhere else ------------------------------------------------


@pytest.mark.parametrize(
    "assignment",
    [
        "subject_id = gen_random_uuid()",
        "fact_type = 'observation'",
        "processing_run_id = gen_random_uuid()",
        "proposal_key = repeat('a', 64)",
        "created_at = created_at + interval '1 second'",
    ],
)
def test_nothing_about_a_fact_but_its_state_can_change(scene: Scene, assignment: str) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="only the verification state"):
        scene.conn.execute(f"UPDATE fact SET {assignment} WHERE id = %s", (fact,))  # noqa: S608
    decide(scene.conn, fact, "verify")  # and the state still moves
    assert state_of(scene.conn, fact) == ("verified", 1)


def test_a_fact_is_never_deleted_even_after_a_decision(scene: Scene) -> None:
    fact = write_fact(scene)
    decide(scene.conn, fact, "reject")
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute("DELETE FROM fact WHERE id = %s", (fact,))


# --- revisions: 1 is the extraction's, the rest are a reviewer's ---------------------------------


def test_a_corrected_revision_keeps_the_original_beside_it(scene: Scene) -> None:
    fact = write_fact(scene)
    correct(scene.conn, fact)
    rows = scene.conn.execute(
        """
        SELECT r.revision_number, r.polarity, r.created_by_run_id, r.created_by_user_id,
               c.condition_text
        FROM fact_revision r JOIN fact_condition c USING (fact_id, revision_number)
        WHERE r.fact_id = %s ORDER BY r.revision_number
        """,
        (fact,),
    ).fetchall()
    assert [(r["revision_number"], r["polarity"], r["condition_text"]) for r in rows] == [
        (1, "affirmed", "type 2 diabetes mellitus"),
        (2, "negated", "type 2 diabetes mellitus, as the reviewer reads it"),
    ]
    assert rows[0]["created_by_run_id"] == scene.run
    assert rows[0]["created_by_user_id"] is None
    assert rows[1]["created_by_run_id"] is None
    assert rows[1]["created_by_user_id"] == LOCAL_USER_ID


def test_revision_1_cannot_be_written_by_a_person_and_a_later_one_not_by_a_run(
    scene: Scene,
) -> None:
    with pytest.raises(errors.CheckViolation, match="fact_revision_author"):
        write_fact(scene, revision={"created_by_run_id": None, "created_by_user_id": LOCAL_USER_ID})
    fact = write_fact(scene, proposal="second")
    with pytest.raises(errors.CheckViolation, match="fact_revision_author"):
        write_correction_revision(
            scene.conn, fact, revision={"created_by_run_id": scene.run, "created_by_user_id": None}
        )


def test_revisions_are_numbered_one_after_another(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="one after another"):
        write_correction_revision(scene.conn, fact, number=3)


def test_a_corrected_revision_without_a_correct_decision_is_refused_at_commit(scene: Scene) -> None:
    fact = write_fact(scene)
    with (
        pytest.raises(errors.IntegrityConstraintViolation, match="result of a correct decision"),
        scene.conn.transaction(),
    ):
        write_correction_revision(scene.conn, fact)
    assert scene.conn.execute("SELECT count(*) AS n FROM fact_revision").fetchone() == {"n": 1}


def _correction_without_content(scene: Scene, fact: Any) -> None:
    with scene.conn.transaction():
        write_correction_revision(scene.conn, fact, content_table=None)
        insert_decision(
            scene.conn, fact, decision="correct", number=1, from_state="unverified", revision=2
        )
        move_fact(scene.conn, fact, state="corrected", number=1)


def test_a_corrected_revision_without_its_content_is_refused_at_commit(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="must have its content"):
        _correction_without_content(scene, fact)


def test_a_correction_must_be_the_revision_its_reviewer_wrote(scene: Scene) -> None:
    fact = write_fact(scene)
    other = new_reviewer(scene.conn)
    with pytest.raises(errors.IntegrityConstraintViolation, match="its reviewer wrote"):
        _decision_in_one_transaction(
            scene,
            fact,
            "correct",
            number=1,
            from_state="unverified",
            revision=2,
            new_revision=True,  # written by the local user ...
            reviewer=other,  # ... but decided as another reviewer
        )
    with pytest.raises(errors.IntegrityConstraintViolation, match="its reviewer wrote"):
        insert_decision(  # a correction of revision 1 is not a correction
            scene.conn, fact, decision="correct", number=1, from_state="unverified", revision=1
        )


def test_a_revision_is_the_result_of_at_most_one_correction(scene: Scene) -> None:
    fact = write_fact(scene)
    correct(scene.conn, fact)
    decide(scene.conn, fact, "reopen", number=2, from_state="corrected", revision=2, reason=None)
    # The corrected revision is still the current one and its author is the reviewer, but it was
    # already the result of a correction: a second correction needs a revision of its own.
    with pytest.raises(errors.UniqueViolation):
        insert_decision(
            scene.conn, fact, decision="correct", number=3, from_state="unverified", revision=2
        )


def test_a_second_correction_is_a_third_revision_and_the_first_two_stay(scene: Scene) -> None:
    fact = write_fact(scene)
    correct(scene.conn, fact)
    decide(scene.conn, fact, "reopen", number=2, from_state="corrected", revision=2, reason=None)
    correct(scene.conn, fact, number=3, revision=3)
    assert state_of(scene.conn, fact) == ("corrected", 3)
    numbers = scene.conn.execute(
        "SELECT revision_number FROM fact_revision WHERE fact_id = %s ORDER BY 1", (fact,)
    ).fetchall()
    assert [r["revision_number"] for r in numbers] == [1, 2, 3]


def test_revisions_keep_being_immutable(scene: Scene) -> None:
    fact = write_fact(scene)
    correct(scene.conn, fact)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute(
            "UPDATE fact_revision SET polarity = 'affirmed' WHERE revision_number = 2"
        )
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        scene.conn.execute("DELETE FROM fact_condition WHERE revision_number = 2")


# --- a time is not corrected in M6 ---------------------------------------------------------------


def _time_for_a_later_revision(conn: Connection, fact: Any) -> None:
    with conn.transaction():
        write_correction_revision(
            conn,
            fact,
            content_table="fact_observation",
            content={"name": "Haemoglobin", "value_text": "119", "value_numeric": 119},
        )
        conn.execute(
            "INSERT INTO fact_temporal (fact_id, revision_number, fact_type, basis, "
            "temporal_certainty, resolver_version) "
            "VALUES (%s, 2, 'observation', 'not_stated', 'unknown', '1')",
            (fact,),
        )


def test_a_time_row_exists_only_for_revision_1(conn: Connection) -> None:
    scene = make_scene(conn, text=OBS_TEXT)
    fact = write_observation(scene)
    with pytest.raises(errors.CheckViolation, match="fact_temporal_revision_one"):
        _time_for_a_later_revision(conn, fact)
