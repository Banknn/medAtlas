"""Deciding facts through the service, on facts the real pipeline extracted (ADR-0018).

A scripted model stands in for the provider; everything else is the real path: upload, parse,
extract, then a person decides. The checks are about behaviour: what a decision does to a fact, what
it refuses, that a correction keeps the original beside it, that a rejected fact leaves the default
views, that extracting again never undoes a decision, and that two reviewers take turns.
"""

import threading
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    ConditionRevisionContent,
    Fact,
    MedicationRevisionContent,
    ObservationRevisionContent,
    RevisionContent,
)
from medatlas.platform.actor import LOCAL_USER_ID, Actor, get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.verification.service import transitions, verification_service
from medatlas.verification.type.verification import DecisionKind, DecisionOutcome, DecisionRequest
from tests.db.extraction_helpers import facts_of, parsed_document, queue_extraction, run_extract
from tests.extraction_support import (
    always,
    medication_proposal,
    observation_proposal,
    proposal,
    reply,
    time_proposal,
)

NOTE = (
    "The patient has type 2 diabetes mellitus.\n\n"
    "Haemoglobin 118 g/L was measured on 2024-03-04.\n\n"
    "Metformin 500 mg orally twice daily was restarted on 2024-03-07.\n\n"
    "Possible hypertension was raised."
)
DIABETES = proposal("p1", "type 2 diabetes mellitus")
HYPERTENSION = proposal("p4", "Possible hypertension", "hypertension", certainty="hedged")
HAEMOGLOBIN = observation_proposal(
    "p2",
    "Haemoglobin 118 g/L",
    "Haemoglobin",
    "118",
    unit="g/L",
    time=time_proposal("p2", "2024-03-04"),
)
METFORMIN = medication_proposal(
    "p3",
    "Metformin 500 mg orally twice daily was restarted",
    "Metformin",
    dose="500 mg",
    route="orally",
    frequency="twice daily",
    status="taking",
    status_words="restarted",
    time=time_proposal("p3", "2024-03-07"),
)
ALL_KINDS = reply(DIABETES, HYPERTENSION, observations=(HAEMOGLOBIN,), medications=(METFORMIN,))

ACTOR = get_actor()


@dataclass
class Scene:
    db: Database
    document: Document

    def fact(self, fact_type: str, *, text: str | None = None) -> Fact:
        found = [f for f in facts_of(self.db, self.document) if f.fact_type == fact_type]
        if text is not None:
            found = [f for f in found if _wording(f) == text]
        assert len(found) == 1, (fact_type, text, len(found))
        return found[0]

    def reload(self, fact: Fact) -> Fact:
        return fact_service.get_fact(self.db, fact.id)


def _wording(fact: Fact) -> str:
    content = fact.content
    for name in ("condition_text", "name", "substance"):
        if hasattr(content, name):
            return str(getattr(content, name))
    raise AssertionError(content)


@pytest.fixture
def scene(db: Database, store: BlobStore) -> Scene:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(ALL_KINDS))
    return Scene(db, document)


def request(
    decision: DecisionKind,
    *,
    expected: int | None = None,
    reason: str | None = None,
    correction: RevisionContent | None = None,
) -> DecisionRequest:
    return DecisionRequest(
        decision=decision, expected_decision_number=expected, reason=reason, correction=correction
    )


def decide(scene: Scene, fact: Fact, decision: DecisionKind, **kwargs: Any) -> DecisionOutcome:
    return verification_service.decide(scene.db, ACTOR, fact.id, request(decision, **kwargs))


def condition_correction(
    text: str = "type 2 diabetes mellitus (E11)", **changes: Any
) -> RevisionContent:
    values: dict[str, Any] = {
        "fact_type": "condition",
        "condition_text": text,
        "polarity": "affirmed",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
        **changes,
    }
    return ConditionRevisionContent(**values)


def refused(code: str, status: int) -> Any:
    """Expect an `AppError` with this code and HTTP status."""

    class _Expect:
        def __enter__(self) -> "_Expect":
            return self

        def __exit__(self, kind: Any, error: Any, trace: Any) -> bool:
            assert isinstance(error, AppError), f"expected {code}, got {error!r}"
            assert (error.code, error.status_code) == (code, status)
            return True

    return _Expect()


def count(db: Database, table: str) -> int:
    with db.transaction() as conn:
        row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608
    assert row is not None
    n: int = row["n"]
    return n


# --- verifying, rejecting, reopening -------------------------------------------------------------


def test_every_extracted_fact_starts_unverified_with_no_decision(scene: Scene) -> None:
    facts = facts_of(scene.db, scene.document)
    assert len(facts) == 4
    assert {(f.verification_state, f.decision_number) for f in facts} == {("unverified", None)}


@pytest.mark.parametrize("fact_type", ["condition", "observation", "medication_statement"])
def test_a_reviewer_can_verify_a_fact_of_any_kind(scene: Scene, fact_type: str) -> None:
    fact = next(f for f in facts_of(scene.db, scene.document) if f.fact_type == fact_type)
    outcome = decide(scene, fact, "verify")
    assert outcome.created is True
    assert (outcome.decision.decision, outcome.decision.decision_number) == ("verify", 1)
    assert (outcome.decision.from_state, outcome.decision.to_state) == ("unverified", "verified")
    assert outcome.decision.reviewer_id == LOCAL_USER_ID
    assert outcome.decision.reviewer_label == "Local user"
    after = scene.reload(fact)
    assert (after.verification_state, after.decision_number, after.revision_number) == (
        "verified",
        1,
        1,
    )
    assert (
        after.origin == "ai_extracted"
    )  # verifying changes what a person did, never where it came from


def test_verifying_changes_nothing_about_the_fact_but_its_state(scene: Scene) -> None:
    fact = scene.fact("observation")
    decide(scene, fact, "verify")
    after = scene.reload(fact)
    assert after.verification_state == "verified"
    assert (after.content, after.temporal, after.evidence, after.producer) == (
        fact.content,
        fact.temporal,
        fact.evidence,
        fact.producer,
    )


def test_a_rejection_needs_a_reason_and_keeps_the_fact(scene: Scene) -> None:
    fact = scene.fact("condition", text="hypertension")
    with refused("decision_reason_required", 422):
        decide(scene, fact, "reject")
    with refused("decision_reason_required", 422):
        decide(scene, fact, "reject", reason="   ")
    assert scene.reload(fact).verification_state == "unverified"

    outcome = decide(scene, fact, "reject", reason="Not a diagnosis, only raised as a question")
    assert outcome.decision.reason == "Not a diagnosis, only raised as a question"
    after = scene.reload(fact)
    assert after.verification_state == "rejected"
    assert after.content == fact.content  # kept, with its evidence, for audit and evaluation
    assert count(scene.db, "fact") == 4


def test_a_decided_fact_is_reopened_and_the_earlier_decision_stays(scene: Scene) -> None:
    fact = scene.fact("condition", text="hypertension")
    decide(scene, fact, "reject", reason="wrong")
    undone = decide(scene, fact, "reopen", expected=1)
    assert (undone.decision.decision_number, undone.fact.verification_state) == (2, "unverified")
    again = decide(scene, fact, "verify", expected=2)
    assert again.fact.verification_state == "verified"
    history = verification_service.history(scene.db, fact.id)
    assert [(d.decision, d.from_state, d.to_state) for d in history.decisions] == [
        ("reject", "unverified", "rejected"),
        ("reopen", "rejected", "unverified"),
        ("verify", "unverified", "verified"),
    ]


def test_a_reason_may_be_given_for_a_verification_and_is_kept(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    outcome = decide(scene, fact, "verify", reason="  Matches the discharge note.  ")
    assert outcome.decision.reason == "Matches the discharge note."


@pytest.mark.parametrize("reason", ["bad\x00reason", "bell\x07", "x" * 1001])
def test_a_reason_that_cannot_be_stored_is_refused_before_anything_happens(
    scene: Scene, reason: str
) -> None:
    fact = scene.fact("condition", text="hypertension")
    with pytest.raises((AppError, ValueError)):
        decide(scene, fact, "reject", reason=reason)
    assert scene.reload(fact).verification_state == "unverified"
    assert count(scene.db, "verification_decision") == 0


# --- the state machine ---------------------------------------------------------------------------


def _bring_to(scene: Scene, fact: Fact, state: str) -> Fact:
    steps: dict[str, list[tuple[DecisionKind, dict[str, Any]]]] = {
        "unverified": [],
        "verified": [("verify", {})],
        "rejected": [("reject", {"reason": "no"})],
        "corrected": [("correct", {"reason": "fixed", "correction": condition_correction("x")})],
    }
    for number, (decision, extra) in enumerate(steps[state]):
        decide(scene, fact, decision, expected=number or None, **extra)
    return scene.reload(fact)


@pytest.mark.parametrize("decision", ["verify", "correct", "reject", "reopen"])
@pytest.mark.parametrize("state", ["unverified", "verified", "corrected", "rejected"])
def test_every_decision_from_every_state_is_allowed_or_refused_as_the_table_says(
    scene: Scene, state: str, decision: DecisionKind
) -> None:
    fact = _bring_to(scene, scene.fact("condition", text="type 2 diabetes mellitus"), state)
    expected_state = transitions.next_state(decision, state)  # type: ignore[arg-type]
    extra: dict[str, Any] = {}
    if decision in ("correct", "reject"):
        extra["reason"] = "because"
    if decision == "correct":
        extra["correction"] = condition_correction("yet another reading")
    if expected_state is None:
        with refused("invalid_transition", 409):
            decide(scene, fact, decision, expected=fact.decision_number, **extra)
        assert scene.reload(fact).verification_state == state
    else:
        outcome = decide(scene, fact, decision, expected=fact.decision_number, **extra)
        assert outcome.fact.verification_state == expected_state


def test_a_verified_fact_cannot_be_corrected_until_it_is_reopened(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    decide(scene, fact, "verify")
    with refused("invalid_transition", 409):
        decide(scene, fact, "correct", expected=1, reason="r", correction=condition_correction())
    decide(scene, fact, "reopen", expected=1)
    assert (
        decide(
            scene, fact, "correct", expected=2, reason="r", correction=condition_correction()
        ).fact.verification_state
        == "corrected"
    )


# --- the shape of a request ----------------------------------------------------------------------


def test_a_correction_needs_its_content_and_nothing_else_carries_one(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    with refused("correction_required", 422):
        decide(scene, fact, "correct", reason="r")
    with refused("correction_not_allowed", 422):
        decide(scene, fact, "verify", correction=condition_correction())
    with refused("decision_reason_required", 422):
        decide(scene, fact, "correct", correction=condition_correction())
    assert count(scene.db, "verification_decision") == 0


def test_an_unknown_fact_is_not_found(scene: Scene) -> None:
    with refused("fact_not_found", 404):
        verification_service.decide(
            scene.db, ACTOR, UUID("5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10"), request("verify")
        )


# --- two reviewers, or one who asks twice --------------------------------------------------------


def test_a_decision_made_since_the_fact_was_opened_refuses_the_next(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    decide(scene, fact, "verify")  # reviewer A
    with refused("decision_conflict", 409):  # reviewer B still has the fact as it was
        decide(scene, fact, "reject", reason="no")
    assert scene.reload(fact).verification_state == "verified"
    assert count(scene.db, "verification_decision") == 1


def test_the_same_request_sent_again_is_answered_with_the_decision_it_made(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    first = decide(scene, fact, "verify")
    second = decide(scene, fact, "verify")
    assert (first.created, second.created) == (True, False)
    assert second.decision == first.decision
    assert second.fact.verification_state == "verified"
    assert count(scene.db, "verification_decision") == 1


def test_a_repeated_correction_is_not_a_second_revision(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    correction = condition_correction()
    first = decide(scene, fact, "correct", reason="r", correction=correction)
    second = decide(scene, fact, "correct", reason="r", correction=correction)
    assert (first.created, second.created) == (True, False)
    assert count(scene.db, "fact_revision") == 5  # four originals and one correction
    # A different correction, with the same expectation, is a conflict, not a repeat.
    with refused("decision_conflict", 409):
        decide(
            scene, fact, "correct", reason="r", correction=condition_correction("something else")
        )


def test_a_repeat_by_someone_else_or_with_another_reason_is_a_conflict(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    decide(scene, fact, "verify", reason="one")
    with refused("decision_conflict", 409):
        decide(scene, fact, "verify", reason="another")


def test_two_reviewers_asking_at_once_take_turns_and_one_decision_is_recorded(
    scene: Scene,
) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    barrier = threading.Barrier(2)
    results: list[Any] = []

    def ask() -> None:
        barrier.wait()
        try:
            results.append(decide(scene, fact, "verify"))
        except AppError as error:
            results.append(error)

    threads = [threading.Thread(target=ask) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    outcomes = [r for r in results if isinstance(r, DecisionOutcome)]
    assert len(outcomes) == 2  # the second is told what the first did
    assert sorted(o.created for o in outcomes) == [False, True]
    assert count(scene.db, "verification_decision") == 1


def test_two_reviewers_who_disagree_get_one_decision_and_one_conflict(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    barrier = threading.Barrier(2)
    results: list[Any] = []

    def ask(decision: DecisionKind, reason: str | None) -> None:
        barrier.wait()
        try:
            results.append(decide(scene, fact, decision, reason=reason))
        except AppError as error:
            results.append(error)

    threads = [
        threading.Thread(target=ask, args=("verify", None)),
        threading.Thread(target=ask, args=("reject", "no")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    errors = [r for r in results if isinstance(r, AppError)]
    assert [(e.code, e.status_code) for e in errors] == [("decision_conflict", 409)]
    assert count(scene.db, "verification_decision") == 1
    assert scene.reload(fact).verification_state in {"verified", "rejected"}


# --- corrections ---------------------------------------------------------------------------------


def test_a_corrected_condition_is_a_new_revision_and_the_original_stays(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    correction = condition_correction(
        "type 2 diabetes mellitus, newly diagnosed", certainty="hedged", modality="historical"
    )
    outcome = decide(
        scene, fact, "correct", reason="The note says it is new", correction=correction
    )
    after = outcome.fact
    assert (after.verification_state, after.revision_number, after.decision_number) == (
        "corrected",
        2,
        1,
    )
    assert after.content.condition_text == "type 2 diabetes mellitus, newly diagnosed"  # type: ignore[union-attr]
    assert (after.modality, after.certainty, after.polarity) == ("historical", "hedged", "affirmed")
    # The evidence is unchanged: the correction does not move the fact to other words.
    assert after.evidence == fact.evidence
    history = verification_service.history(scene.db, fact.id)
    assert [r.revision_number for r in history.revisions] == [1, 2]
    original, corrected = history.revisions
    assert original.content == condition_correction("type 2 diabetes mellitus")
    assert (original.created_by_run_id, original.created_by_user_id) == (fact.producer.run_id, None)
    assert corrected.content == correction
    assert (corrected.created_by_run_id, corrected.created_by_user_id) == (None, LOCAL_USER_ID)
    assert history.decisions[0].revision_number == 2


def test_a_corrected_observation_keeps_the_time_it_was_made_on_and_its_numeric_follows(
    scene: Scene,
) -> None:
    fact = scene.fact("observation")
    assert fact.temporal is not None
    assert fact.temporal.basis == "stated_date"
    correction = ObservationRevisionContent(
        fact_type="observation",
        name="Haemoglobin",
        value_text="119",
        unit="g/L",
        reference_range="115-165",
        flag=None,
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
    )
    after = decide(scene, fact, "correct", reason="Misread", correction=correction).fact
    assert after.revision_number == 2
    assert (after.content.value_text, str(after.content.value_numeric)) == ("119", "119")  # type: ignore[union-attr]
    assert after.content.reference_range == "115-165"  # type: ignore[union-attr]
    assert after.temporal == fact.temporal  # the time of revision 1, carried forward
    assert count(scene.db, "fact_temporal") == 2  # the two facts that have one; none was added


def test_a_value_that_is_not_a_plain_number_has_no_numeric(scene: Scene) -> None:
    fact = scene.fact("observation")
    correction = ObservationRevisionContent(
        fact_type="observation",
        name="Haemoglobin",
        value_text="about 118",
        unit="g/L",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
    )
    after = decide(scene, fact, "correct", reason="r", correction=correction).fact
    assert after.content.value_numeric is None  # type: ignore[union-attr]


def test_a_corrected_medication_statement_stays_a_statement_and_keeps_its_time(
    scene: Scene,
) -> None:
    fact = scene.fact("medication_statement")
    correction = MedicationRevisionContent(
        fact_type="medication_statement",
        substance="Metformin",
        dose="500 mg",
        route="orally",
        frequency="twice daily",
        status="stopped",
        status_text="held",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
    )
    after = decide(scene, fact, "correct", reason="It was held", correction=correction).fact
    assert (after.content.status, after.content.status_text) == ("stopped", "held")  # type: ignore[union-attr]
    assert after.temporal == fact.temporal
    original = verification_service.history(scene.db, fact.id).revisions[0].content
    assert isinstance(original, MedicationRevisionContent)
    assert original.status == "taking"


def test_a_correction_that_changes_nothing_is_refused(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    with refused("correction_unchanged", 422):
        decide(
            scene,
            fact,
            "correct",
            reason="r",
            correction=condition_correction("type 2 diabetes mellitus"),
        )
    assert count(scene.db, "fact_revision") == 4


def test_a_correction_for_another_kind_of_fact_is_refused(scene: Scene) -> None:
    fact = scene.fact("observation")
    with refused("correction_type_mismatch", 422):
        decide(scene, fact, "correct", reason="r", correction=condition_correction())
    assert scene.reload(fact).verification_state == "unverified"


def test_a_refused_correction_leaves_no_revision_and_no_decision(scene: Scene) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    with refused("invalid_transition", 409):
        decide(scene, fact, "reopen", expected=None)
    with refused("correction_unchanged", 422):
        decide(
            scene,
            fact,
            "correct",
            reason="r",
            correction=condition_correction("type 2 diabetes mellitus"),
        )
    assert (count(scene.db, "fact_revision"), count(scene.db, "verification_decision")) == (4, 0)


@pytest.mark.parametrize(
    "bad",
    [
        {"condition_text": ""},
        {"condition_text": "   "},
        {"condition_text": "x" * 501},
        {"condition_text": "a\x00b"},
        {"polarity": "maybe"},
    ],
)
def test_content_the_database_could_not_hold_never_reaches_it(bad: dict[str, Any]) -> None:
    values = {
        "fact_type": "condition",
        "condition_text": "ok",
        "polarity": "affirmed",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
        **bad,
    }
    with pytest.raises(ValueError, match="validation error"):
        ConditionRevisionContent(**values)


def test_a_medication_status_comes_with_the_words_that_state_it() -> None:
    values: dict[str, Any] = {
        "fact_type": "medication_statement",
        "substance": "Metformin",
        "polarity": "affirmed",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
    }
    with pytest.raises(ValueError, match="validation error"):
        MedicationRevisionContent(**values, status="taking")
    with pytest.raises(ValueError, match="validation error"):
        MedicationRevisionContent(**values, status_text="restarted")
    assert MedicationRevisionContent(**values, status="taking", status_text="restarted")
    assert MedicationRevisionContent(**values)


def test_a_reopened_correction_stays_the_current_content_but_is_unverified_again(
    scene: Scene,
) -> None:
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    decide(
        scene, fact, "correct", reason="r", correction=condition_correction("the reviewer's words")
    )
    reopened = decide(scene, fact, "reopen", expected=1).fact
    assert reopened.verification_state == "unverified"
    assert reopened.revision_number == 2
    assert reopened.content.condition_text == "the reviewer's words"  # type: ignore[union-attr]
    # It can be corrected again: that is a third revision, with the first two kept.
    again = decide(
        scene, fact, "correct", expected=2, reason="r", correction=condition_correction("third")
    ).fact
    assert again.revision_number == 3
    assert [
        r.revision_number for r in verification_service.history(scene.db, fact.id).revisions
    ] == [
        1,
        2,
        3,
    ]


def test_the_reviewer_who_wrote_a_correction_can_reopen_and_verify_it(scene: Scene) -> None:
    """The rule as it is: nothing compares who verifies with who corrected (ADR-0018, D4).

    There is one local reviewer, so a person can correct a fact, reopen it, and verify their own
    correction. This pins that behaviour so that changing it (roles, M19) is a decision that has to
    change this test and the ADR, not an accident. Neither the service nor the database refuses it.
    """
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    decide(
        scene, fact, "correct", reason="r", correction=condition_correction("the reviewer's words")
    )
    decide(scene, fact, "reopen", expected=1)
    verified = decide(scene, fact, "verify", expected=2).fact
    assert verified.verification_state == "verified"
    assert verified.content.condition_text == "the reviewer's words"  # type: ignore[union-attr]
    decisions = verification_service.history(scene.db, fact.id).decisions
    assert [d.decision for d in decisions] == ["correct", "reopen", "verify"]
    assert len({d.reviewer_id for d in decisions}) == 1  # the same person made all three


# --- what a default view shows -------------------------------------------------------------------


def test_a_rejected_fact_leaves_the_default_list_but_can_be_read_and_asked_for(
    scene: Scene,
) -> None:
    fact = scene.fact("condition", text="hypertension")
    decide(scene, fact, "reject", reason="no")
    document, version = scene.document.id, scene.document.latest_version.id

    default = fact_service.list_facts_for_version(
        scene.db, document, version, limit=100, cursor=None
    )
    assert fact.id not in {f.id for f in default.items}
    assert len(default.items) == 3
    everything = fact_service.list_facts_for_version(
        scene.db, document, version, limit=100, cursor=None, include_rejected=True
    )
    assert fact.id in {f.id for f in everything.items}
    assert len(everything.items) == 4
    assert (
        fact_service.get_fact(scene.db, fact.id).verification_state == "rejected"
    )  # by id: always


def test_a_reopened_fact_returns_to_the_default_list(scene: Scene) -> None:
    fact = scene.fact("condition", text="hypertension")
    decide(scene, fact, "reject", reason="no")
    decide(scene, fact, "reopen", expected=1)
    default = fact_service.list_facts_for_version(
        scene.db, scene.document.id, scene.document.latest_version.id, limit=100, cursor=None
    )
    assert fact.id in {f.id for f in default.items}


# --- extracting again never undoes a decision ----------------------------------------------------


def test_extracting_again_changes_no_decision_and_does_not_bring_back_a_rejected_fact(
    scene: Scene,
) -> None:
    verified = scene.fact("condition", text="type 2 diabetes mellitus")
    rejected = scene.fact("condition", text="hypertension")
    corrected = scene.fact("observation")
    decide(scene, verified, "verify")
    decide(scene, rejected, "reject", reason="no")
    decide(
        scene,
        corrected,
        "correct",
        reason="r",
        correction=ObservationRevisionContent(
            fact_type="observation",
            name="Haemoglobin",
            value_text="119",
            unit="g/L",
            polarity="affirmed",
            experiencer="subject",
            modality="actual",
            certainty="stated",
        ),
    )
    before = {f.id: f for f in (scene.reload(x) for x in (verified, rejected, corrected))}
    decisions_before = count(scene.db, "verification_decision")

    queue_extraction(scene.db, scene.document, model="scripted-model-2")
    run_extract(scene.db, always(ALL_KINDS), model="scripted-model-2")

    assert count(scene.db, "fact") == 4  # the rejected one was not made again
    for fact_id, was in before.items():
        now = fact_service.get_fact(scene.db, fact_id)
        assert (now.verification_state, now.decision_number, now.revision_number, now.content) == (
            was.verification_state,
            was.decision_number,
            was.revision_number,
            was.content,
        )
        assert len(now.evidence) > len(
            was.evidence
        )  # the second run is more evidence, nothing else
    assert count(scene.db, "verification_decision") == decisions_before


# --- the record ----------------------------------------------------------------------------------


def test_the_history_names_who_decided_what_when_and_why(scene: Scene) -> None:
    fact = scene.fact("condition", text="hypertension")
    decide(scene, fact, "reject", reason="A question, not a finding")
    decide(scene, fact, "reopen", expected=1)
    history = verification_service.history(scene.db, fact.id)
    assert [d.decision_number for d in history.decisions] == [1, 2]
    first = history.decisions[0]
    assert (first.reviewer_label, first.reason, first.revision_number) == (
        "Local user",
        "A question, not a finding",
        1,
    )
    assert history.decisions[1].reason is None
    assert first.decided_at <= history.decisions[1].decided_at


def test_the_history_of_an_unknown_fact_is_not_found(scene: Scene) -> None:
    with refused("fact_not_found", 404):
        verification_service.history(scene.db, UUID("5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10"))


def test_the_actor_is_whoever_the_request_context_says(scene: Scene, db: Database) -> None:
    with db.transaction() as conn:
        row = conn.execute(
            "INSERT INTO app_user (display_name) VALUES ('Second reviewer') RETURNING id"
        ).fetchone()
    assert row is not None
    fact = scene.fact("condition", text="type 2 diabetes mellitus")
    outcome = verification_service.decide(db, Actor(user_id=row["id"]), fact.id, request("verify"))
    assert (outcome.decision.reviewer_id, outcome.decision.reviewer_label) == (
        row["id"],
        "Second reviewer",
    )
