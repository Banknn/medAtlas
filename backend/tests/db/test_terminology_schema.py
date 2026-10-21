"""The database itself keeps terminology and mappings honest.

Migration 0016 (ADR-0020). Each test writes valid rows with the helpers and then breaks one rule:
loaded terminology never changes, a term names one concept, a mapping points at a concept of the
right domain for its field and at a normalization of the version its fact comes from, it is
`verified` or `rejected` only because its latest decision says so, and a decision has one target
and is never a correction of a mapping.
"""

from uuid import UUID

import pytest
from psycopg import errors

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.db import Connection
from tests.db.ai_helpers import new_prompt
from tests.db.fact_helpers import Scene, make_scene, write_fact
from tests.db.helpers import new_run
from tests.db.terminology_helpers import (
    decide_mapping,
    insert_mapping_decision,
    mapping_state,
    move_mapping,
    new_concept,
    new_mapping,
    new_normalize_run,
    new_system,
)
from tests.db.verification_helpers import decide as decide_fact
from tests.db.verification_helpers import new_reviewer


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn)


@pytest.fixture
def system(conn: Connection) -> UUID:
    return new_system(conn)


@pytest.fixture
def diabetes(conn: Connection, system: UUID) -> UUID:
    return new_concept(conn, system, "C-T2DM", "Type 2 diabetes mellitus", synonyms=("T2DM",))


# --- coding systems and their concepts ----------------------------------------------------------


@pytest.mark.parametrize(
    "columns",
    [
        {"code": "Has-Capitals"},
        {"code": "1starts-with-digit"},
        {"version": "has space"},
        {"version": ""},
        {"name": "   "},
        {"kind": "standard"},
        {"license_note": ""},
        {"content_hash": "not-a-hash"},
    ],
)
def test_a_system_must_be_well_formed(conn: Connection, columns: dict[str, str]) -> None:
    with pytest.raises(errors.CheckViolation):
        new_system(conn, **{"code": "ok-system", **columns})


def test_a_system_version_is_loaded_once(conn: Connection, system: UUID) -> None:
    with pytest.raises(errors.UniqueViolation):
        new_system(conn)
    new_system(conn, version="2")  # another version of the same system is fine


def test_a_concept_has_one_code_per_system(conn: Connection, system: UUID, diabetes: UUID) -> None:
    with pytest.raises(errors.UniqueViolation):
        new_concept(conn, system, "C-T2DM", "Something else")
    other = new_system(conn, "other-system")
    new_concept(conn, other, "C-T2DM", "Same code, other system")


@pytest.mark.parametrize("code", ["has space", "tab\there", "", "x" * 101])
def test_a_code_is_printable_and_has_no_spaces(conn: Connection, system: UUID, code: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_concept(conn, system, code, "A concept")


def test_a_concept_names_one_of_the_four_domains(conn: Connection, system: UUID) -> None:
    for domain in ("condition", "observation", "substance", "unit"):
        new_concept(conn, system, f"D-{domain}", f"A {domain}", domain)
    with pytest.raises(errors.CheckViolation):
        new_concept(conn, system, "D-other", "A procedure", "procedure")  # type: ignore[arg-type]


def test_a_normalized_term_names_one_concept_per_system_and_domain(
    conn: Connection, system: UUID, diabetes: UUID
) -> None:
    with pytest.raises(errors.UniqueViolation):
        new_concept(conn, system, "C-OTHER", "Other", synonyms=("t2dm",))
    # The same words in another domain, or another system, are another term.
    new_concept(conn, system, "O-1", "T2DM", "observation")
    other = new_system(conn, "other-system")
    new_concept(conn, other, "C-1", "T2DM")


def test_a_term_cannot_point_at_a_concept_of_another_system_or_domain(
    conn: Connection, system: UUID, diabetes: UUID
) -> None:
    other = new_system(conn, "other-system")
    for system_id, domain in ((other, "condition"), (system, "observation")):
        with pytest.raises(errors.ForeignKeyViolation):
            conn.execute(
                "INSERT INTO concept_term (system_id, domain, normalized_term, concept_id, kind, "
                "term) VALUES (%s, %s, 'x', %s, 'synonym', 'x')",
                (system_id, domain, diabetes),
            )


def test_a_concept_has_one_display_term(conn: Connection, system: UUID, diabetes: UUID) -> None:
    with pytest.raises(errors.UniqueViolation):
        conn.execute(
            "INSERT INTO concept_term (system_id, domain, normalized_term, concept_id, kind, term)"
            " VALUES (%s, 'condition', 'second display', %s, 'display', 'Second display')",
            (system, diabetes),
        )


@pytest.mark.parametrize("table", ["terminology_system", "concept", "concept_term"])
def test_loaded_terminology_never_changes_or_disappears(
    conn: Connection, system: UUID, diabetes: UUID, table: str
) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(f"DELETE FROM {table}")  # noqa: S608  (constant name)
    column = {"terminology_system": "name", "concept": "display", "concept_term": "term"}[table]
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(f"UPDATE {table} SET {column} = {column}")  # noqa: S608  (constant names)


# --- a mapping ----------------------------------------------------------------------------------


@pytest.fixture
def fact(scene: Scene) -> UUID:
    return write_fact(scene)


@pytest.fixture
def run(scene: Scene) -> UUID:
    return new_normalize_run(scene.conn, scene.version)


def test_a_valid_mapping_starts_unverified_with_no_decision(
    scene: Scene, fact: UUID, run: UUID, diabetes: UUID
) -> None:
    mapping = new_mapping(scene.conn, fact, diabetes, run)
    assert mapping_state(scene.conn, mapping) == ("unverified", None)


@pytest.mark.parametrize("method", ["exact", "rule", "ai_suggested"])
def test_a_mapping_is_made_by_one_of_three_methods(
    scene: Scene, fact: UUID, run: UUID, diabetes: UUID, method: str
) -> None:
    new_mapping(scene.conn, fact, diabetes, run, method=method)


def test_a_method_outside_the_three_is_refused(
    scene: Scene, fact: UUID, run: UUID, diabetes: UUID
) -> None:
    with pytest.raises(errors.CheckViolation):
        new_mapping(scene.conn, fact, diabetes, run, method="human")


def test_a_mapping_needs_a_concept_of_the_domain_its_field_is_about(
    scene: Scene, fact: UUID, run: UUID, system: UUID
) -> None:
    unit = new_concept(scene.conn, system, "U-1", "milligram per decilitre", "unit")
    with pytest.raises(errors.ForeignKeyViolation):
        new_mapping(scene.conn, fact, unit, run)  # a unit is not a condition


def test_a_mapping_needs_a_field_of_the_facts_own_type(
    scene: Scene, fact: UUID, run: UUID, system: UUID
) -> None:
    name = new_concept(scene.conn, system, "O-1", "Haemoglobin", "observation")
    with pytest.raises(errors.ForeignKeyViolation):
        new_mapping(
            scene.conn, fact, name, run, field="observation_name"
        )  # the fact is a condition


def test_a_mapping_needs_a_revision_the_fact_has(
    scene: Scene, fact: UUID, run: UUID, diabetes: UUID
) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_mapping(scene.conn, fact, diabetes, run, revision=2)


def test_a_mapping_needs_a_normalize_run(scene: Scene, fact: UUID, diabetes: UUID) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_mapping(scene.conn, fact, diabetes, scene.run)  # an extraction does not map


def test_a_mapping_needs_a_normalization_of_the_facts_own_version(
    scene: Scene, fact: UUID, diabetes: UUID
) -> None:
    from tests.db.helpers import new_document, new_version

    conn = scene.conn
    other_document = new_document(conn, subject_id=scene.subject)
    other_version = new_version(conn, other_document, content=b"another document")
    elsewhere = new_normalize_run(conn, other_version)
    with pytest.raises(errors.IntegrityConstraintViolation, match="document version"):
        new_mapping(conn, fact, diabetes, elsewhere)


def test_one_wording_of_one_revision_has_one_mapping(
    scene: Scene, fact: UUID, run: UUID, system: UUID, diabetes: UUID
) -> None:
    new_mapping(scene.conn, fact, diabetes, run)
    other = new_concept(scene.conn, system, "C-OTHER", "Another condition")
    with pytest.raises(errors.UniqueViolation):
        new_mapping(scene.conn, fact, other, run, method="rule")


def test_a_mapping_stays_when_its_wording_is_unchanged_and_nothing_else_may_change(
    scene: Scene, fact: UUID, run: UUID, system: UUID, diabetes: UUID
) -> None:
    mapping = new_mapping(scene.conn, fact, diabetes, run)
    other = new_concept(scene.conn, system, "C-OTHER", "Another condition")
    for column, value in (("concept_id", other), ("method", "rule"), ("revision_number", 1)):
        if column == "revision_number":
            continue  # unchanged value: not a change
        with pytest.raises(
            errors.IntegrityConstraintViolation, match="only the verification state"
        ):
            scene.conn.execute(
                f"UPDATE concept_mapping SET {column} = %s WHERE id = %s",  # noqa: S608
                (value, mapping),
            )
    with pytest.raises(errors.IntegrityConstraintViolation, match="DELETE"):
        scene.conn.execute("DELETE FROM concept_mapping WHERE id = %s", (mapping,))


# --- a mapping's state is its latest decision's -------------------------------------------------


@pytest.fixture
def mapping(scene: Scene, fact: UUID, run: UUID, diabetes: UUID) -> UUID:
    return new_mapping(scene.conn, fact, diabetes, run)


@pytest.mark.parametrize("decision", ["verify", "reject"])
def test_an_unverified_mapping_can_be_verified_or_rejected(
    conn: Connection, mapping: UUID, decision: str
) -> None:
    decide_mapping(conn, mapping, decision)
    assert mapping_state(conn, mapping) == (
        {"verify": "verified", "reject": "rejected"}[decision],
        1,
    )


@pytest.mark.parametrize(("decision", "state"), [("verify", "verified"), ("reject", "rejected")])
def test_a_decided_mapping_can_be_reopened_and_decided_again(
    conn: Connection, mapping: UUID, decision: str, state: str
) -> None:
    decide_mapping(conn, mapping, decision)
    decide_mapping(conn, mapping, "reopen", number=2, from_state=state, reason=None)
    assert mapping_state(conn, mapping) == ("unverified", 2)
    decide_mapping(conn, mapping, "verify", number=3)
    assert mapping_state(conn, mapping) == ("verified", 3)


@pytest.mark.parametrize("state", ["verified", "rejected"])
def test_a_mapping_cannot_be_decided_again_without_being_reopened(
    conn: Connection, mapping: UUID, state: str
) -> None:
    decide_mapping(conn, mapping, "verify" if state == "verified" else "reject")
    with pytest.raises(errors.CheckViolation, match="transition"):
        decide_mapping(conn, mapping, "verify", number=2, from_state=state)
    with pytest.raises(errors.CheckViolation, match="transition"):
        decide_mapping(conn, mapping, "reject", number=2, from_state=state)


def test_a_mapping_cannot_be_corrected(conn: Connection, mapping: UUID) -> None:
    """Choosing another concept is not built: the decision 'correct' is refused for a mapping."""
    with pytest.raises(errors.CheckViolation):
        insert_mapping_decision(
            conn,
            mapping,
            decision="correct",
            number=1,
            from_state="unverified",
            to_state="corrected",
        )


def test_a_mapping_cannot_be_in_the_state_corrected(conn: Connection, mapping: UUID) -> None:
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "UPDATE concept_mapping SET verification_state = 'corrected' WHERE id = %s", (mapping,)
        )


def test_a_decided_state_without_a_decision_is_refused(conn: Connection, mapping: UUID) -> None:
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "UPDATE concept_mapping SET verification_state = 'verified' WHERE id = %s", (mapping,)
        )
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute(
            "UPDATE concept_mapping SET verification_state = 'verified', last_decision_number = 1 "
            "WHERE id = %s",
            (mapping,),
        )


def test_the_state_must_be_what_the_decision_produced(conn: Connection, mapping: UUID) -> None:
    def verify_but_move_to_rejected() -> None:
        with conn.transaction():
            insert_mapping_decision(
                conn, mapping, decision="verify", number=1, from_state="unverified"
            )
            move_mapping(conn, mapping, state="rejected", number=1)  # it produced 'verified'

    with pytest.raises(errors.ForeignKeyViolation):
        verify_but_move_to_rejected()


def test_a_decision_must_start_from_the_mappings_state_and_be_the_next_number(
    conn: Connection, mapping: UUID
) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="current state"):
        insert_mapping_decision(conn, mapping, decision="reopen", number=1, from_state="verified")
    with pytest.raises(errors.IntegrityConstraintViolation, match="one after another"):
        insert_mapping_decision(conn, mapping, decision="verify", number=2, from_state="unverified")
    with pytest.raises(errors.IntegrityConstraintViolation, match="one after another"):
        insert_mapping_decision(conn, mapping, decision="verify", number=0, from_state="unverified")


def test_a_rejection_needs_a_reason_and_a_verification_does_not(
    conn: Connection, mapping: UUID
) -> None:
    with pytest.raises(errors.CheckViolation):
        insert_mapping_decision(
            conn, mapping, decision="reject", number=1, from_state="unverified", reason=None
        )
    decide_mapping(conn, mapping, "verify", reason=None)


def test_a_decision_without_the_move_is_refused_at_commit(conn: Connection, mapping: UUID) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="latest decision"):
        decide_mapping(conn, mapping, "verify", move=False)
    assert mapping_state(conn, mapping) == ("unverified", None)


def test_a_mapping_cannot_be_moved_back_onto_an_old_decision(
    conn: Connection, mapping: UUID
) -> None:
    decide_mapping(conn, mapping, "verify")
    decide_mapping(conn, mapping, "reopen", number=2, from_state="verified", reason=None)
    with pytest.raises(errors.IntegrityConstraintViolation):
        move_mapping(conn, mapping, state="verified", number=1)


def test_a_decision_is_never_changed_or_removed(conn: Connection, mapping: UUID) -> None:
    decide_mapping(conn, mapping, "verify")
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(
            "UPDATE verification_decision SET reason = 'x' WHERE concept_mapping_id = %s",
            (mapping,),
        )
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM verification_decision WHERE concept_mapping_id = %s", (mapping,))


def test_two_reviewers_decide_in_turn_and_each_is_recorded(conn: Connection, mapping: UUID) -> None:
    second = new_reviewer(conn)
    decide_mapping(conn, mapping, "verify")
    decide_mapping(
        conn, mapping, "reopen", number=2, from_state="verified", reviewer=second, reason=None
    )
    rows = conn.execute(
        "SELECT reviewer_id FROM verification_decision WHERE concept_mapping_id = %s "
        "ORDER BY decision_number",
        (mapping,),
    ).fetchall()
    assert len(rows) == 2
    assert rows[0]["reviewer_id"] != rows[1]["reviewer_id"]


# --- a decision has one target ------------------------------------------------------------------


def test_a_decision_about_a_mapping_names_no_revision(scene: Scene, mapping: UUID) -> None:
    with pytest.raises(errors.CheckViolation, match="revision_for_facts"):
        insert_mapping_decision(
            scene.conn,
            mapping,
            decision="verify",
            number=1,
            from_state="unverified",
            revision_number=1,
        )


def test_a_decision_needs_exactly_one_target(conn: Connection) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="exactly one target"):
        conn.execute(
            "INSERT INTO verification_decision (decision_number, decision, from_state, to_state, "
            "reviewer_id) VALUES (1, 'verify', 'unverified', 'verified', %s)",
            (LOCAL_USER_ID,),
        )


def test_a_decision_cannot_have_two_targets(scene: Scene, fact: UUID, mapping: UUID) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="exactly one target"):
        insert_mapping_decision(
            scene.conn,
            mapping,
            decision="verify",
            number=1,
            from_state="unverified",
            fact_id=fact,
            revision_number=1,
        )


def test_a_decision_about_a_fact_names_the_revision_it_concerns(scene: Scene, fact: UUID) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="current revision"):
        scene.conn.execute(
            "INSERT INTO verification_decision (fact_id, decision_number, decision, from_state, "
            "to_state, reviewer_id) VALUES (%s, 1, 'verify', 'unverified', 'verified', %s)",
            (fact, LOCAL_USER_ID),
        )


def test_deciding_a_mapping_leaves_its_fact_alone_and_the_other_way_round(
    scene: Scene, fact: UUID, mapping: UUID
) -> None:
    decide_mapping(scene.conn, mapping, "verify")
    state = scene.conn.execute(
        "SELECT verification_state, last_decision_number FROM fact WHERE id = %s", (fact,)
    ).fetchone()
    assert state == {"verification_state": "unverified", "last_decision_number": None}
    decide_fact(scene.conn, fact, "reject")  # numbers are per target: this is its first
    assert mapping_state(scene.conn, mapping) == ("verified", 1)


# --- the stage ----------------------------------------------------------------------------------


def test_a_normalize_run_names_its_prompt_provider_and_model(scene: Scene) -> None:
    conn = scene.conn
    for columns in (
        {"prompt_version_id": None},
        {"provider": None},
        {"model": None},
    ):
        with pytest.raises(errors.CheckViolation):
            new_normalize_run(conn, scene.version, component_version="2", **columns)  # type: ignore[arg-type]


def test_a_normalize_run_reads_no_parse(scene: Scene) -> None:
    with pytest.raises(errors.CheckViolation):
        new_normalize_run(scene.conn, scene.version, parent_run_id=scene.parse_run)


def test_a_parse_run_still_names_no_model(scene: Scene) -> None:
    prompt = new_prompt(scene.conn, name="never_used")
    with pytest.raises(errors.CheckViolation):
        new_run(
            scene.conn,
            scene.version,
            component_name="plain_text",
            component_version="9",
            prompt_version_id=prompt,
            provider="replay",
            model="recorded-model-1",
        )


def test_the_same_normalization_is_never_queued_or_stored_twice(scene: Scene) -> None:
    conn = scene.conn
    new_normalize_run(conn, scene.version, status="succeeded")
    with pytest.raises(errors.UniqueViolation):
        new_normalize_run(conn, scene.version, status="queued")
    new_normalize_run(conn, scene.version, status="queued", model="another-model-1")


def test_the_declared_rules_hold_even_with_the_insert_trigger_out_of_the_way(
    scene: Scene, fact: UUID, mapping: UUID
) -> None:
    """The one-target and revision rules are checks as well as parts of the insert trigger: each
    must refuse a bad row on its own, so neither depends on the other."""
    conn = scene.conn
    conn.execute("ALTER TABLE verification_decision DISABLE TRIGGER verification_decision_check")
    try:
        with pytest.raises(errors.CheckViolation, match="one_target"):
            insert_mapping_decision(
                conn,
                mapping,
                decision="verify",
                number=1,
                from_state="unverified",
                fact_id=fact,
                revision_number=1,
            )
        with pytest.raises(errors.CheckViolation, match="one_target"):
            conn.execute(
                "INSERT INTO verification_decision (decision_number, decision, from_state, "
                "to_state, reviewer_id) VALUES (1, 'verify', 'unverified', 'verified', %s)",
                (LOCAL_USER_ID,),
            )
        with pytest.raises(errors.CheckViolation, match="revision_for_facts"):
            conn.execute(
                "INSERT INTO verification_decision (fact_id, decision_number, decision, "
                "from_state, to_state, reviewer_id) "
                "VALUES (%s, 1, 'verify', 'unverified', 'verified', %s)",
                (fact, LOCAL_USER_ID),
            )
    finally:
        conn.execute("ALTER TABLE verification_decision ENABLE TRIGGER verification_decision_check")
