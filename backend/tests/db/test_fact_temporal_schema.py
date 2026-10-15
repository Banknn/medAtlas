"""The database itself keeps observations, medication statements, and their time honest.

Migration 0014 (ADR-0017). Each test writes valid rows with the helpers and then breaks one rule.
"""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.fact_helpers import (
    MED_TEXT,
    OBS_QUOTE,
    OBS_TEXT,
    PHRASE,
    Scene,
    make_scene,
    write_fact,
    write_medication,
    write_observation,
)
from tests.db.helpers import new_extract_run


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn, text=OBS_TEXT)


@pytest.fixture
def med_scene(conn: Connection) -> Scene:
    return make_scene(conn, text=MED_TEXT, label="SYN-0002")


def _count(conn: Connection, table: str) -> int:
    row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608
    assert row is not None
    return int(row["n"])


# --- a whole observation and a whole medication statement ---------------------------------------


def test_a_whole_observation_with_its_time_can_be_written(scene: Scene) -> None:
    fact = write_observation(scene)
    row = scene.conn.execute(
        """
        SELECT f.fact_type, o.name, o.value_text, o.value_numeric, o.unit,
               t.basis, t.phrase, t.start_date, t.end_date, t.precision, t.resolver_version,
               l.role
        FROM fact f
        JOIN fact_observation o ON o.fact_id = f.id
        JOIN fact_temporal t ON t.fact_id = f.id
        JOIN evidence_link l ON l.id = t.phrase_evidence_id
        WHERE f.id = %s
        """,
        (fact,),
    ).fetchone()
    assert row == {
        "fact_type": "observation",
        "name": "Haemoglobin",
        "value_text": "118",
        "value_numeric": Decimal("118"),
        "unit": "g/L",
        "basis": "stated_date",
        "phrase": PHRASE,
        "start_date": date(2024, 3, 4),
        "end_date": date(2024, 3, 4),
        "precision": "day",
        "resolver_version": "1",
        "role": "context",
    }


def test_a_whole_medication_statement_with_its_time_can_be_written(med_scene: Scene) -> None:
    fact = write_medication(med_scene)
    row = med_scene.conn.execute(
        "SELECT substance, dose, route, frequency, status, status_text "
        "FROM fact_medication_statement WHERE fact_id = %s",
        (fact,),
    ).fetchone()
    assert row == {
        "substance": "Metformin",
        "dose": "500 mg",
        "route": "orally",
        "frequency": "twice daily",
        "status": "taking",
        "status_text": "restarted",
    }


def test_a_medication_statement_may_state_only_its_substance(med_scene: Scene) -> None:
    """Nothing is inferred: what the document does not say is null."""
    assert write_medication(
        med_scene,
        medication={
            "dose": None,
            "route": None,
            "frequency": None,
            "status": None,
            "status_text": None,
        },
    )


def test_an_observation_without_its_observation_content_is_refused(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="observation content"):
        write_observation(scene, with_content=False)
    assert _count(scene.conn, "fact") == 0


def test_a_medication_statement_without_its_content_is_refused(med_scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="medication content"):
        write_medication(med_scene, with_content=False)


@pytest.mark.parametrize("writer", [write_observation, write_medication])
def test_an_observation_or_medication_statement_needs_its_time(
    conn: Connection, writer: Any
) -> None:
    """Even "the document gives no time" is a row (`not_stated`), so absence is never ambiguous."""
    scene = make_scene(conn, text=OBS_TEXT + " " + MED_TEXT)
    with pytest.raises(errors.IntegrityConstraintViolation, match="temporal context"):
        writer(scene, with_temporal=False, phrase_quote=None)


def test_a_fact_with_only_a_context_link_has_no_evidence(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="must have evidence"):
        write_observation(scene, supports=False)


def test_the_same_span_may_support_a_fact_and_be_its_time(scene: Scene) -> None:
    """One range of text can be both: the role is part of what an evidence link makes unique."""
    assert write_observation(scene, quote=PHRASE, phrase_quote=PHRASE)


# --- a condition has no time, and typed content belongs to its type ----------------------------


def test_a_condition_cannot_have_a_temporal_row(conn: Connection) -> None:
    scene = make_scene(conn)
    fact = write_fact(scene)
    link = conn.execute("SELECT id FROM evidence_link WHERE fact_id = %s", (fact,)).fetchone()
    assert link is not None
    row = {
        "fact_id": fact,
        "revision_number": 1,
        "basis": "not_stated",
        "temporal_certainty": "unknown",
        "resolver_version": "1",
    }
    for fact_type, error in (
        ("condition", errors.CheckViolation),  # the table does not admit the type
        ("observation", errors.ForeignKeyViolation),  # the revision is a condition
    ):
        with pytest.raises(error):
            conn.execute(
                "INSERT INTO fact_temporal (fact_id, revision_number, fact_type, basis, "
                "temporal_certainty, resolver_version) VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    row["fact_id"],
                    row["revision_number"],
                    fact_type,
                    row["basis"],
                    row["temporal_certainty"],
                    row["resolver_version"],
                ),
            )


def test_observation_content_cannot_be_attached_to_another_type(conn: Connection) -> None:
    scene = make_scene(conn)
    fact = write_fact(scene)
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO fact_observation (fact_id, revision_number, name, value_text) "
            "VALUES (%s, 1, 'x', 'x')",
            (fact,),
        )
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO fact_medication_statement (fact_id, revision_number, substance) "
            "VALUES (%s, 1, 'x')",
            (fact,),
        )


def test_the_only_evidence_roles_are_supports_and_context(conn: Connection) -> None:
    scene = make_scene(conn)
    fact = write_fact(scene)
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id, role) "
            "SELECT %s, source_span_id, processing_run_id, 'refutes' FROM evidence_link "
            "WHERE fact_id = %s",
            (fact, fact),
        )


# --- observation content ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value_text", "value_numeric"),
    [
        ("118", Decimal("118")),
        ("11.2", Decimal("11.2")),
        ("11.20", Decimal("11.2")),  # the same number
        ("-0.5", Decimal("-0.5")),
        ("007", Decimal("7")),
        ("148/92", None),  # a compound value has no single number
        ("<5", None),
        (">= 60", None),
        ("no growth", None),
        ("1,5", None),  # a comma is not read as a decimal point
    ],
)
def test_a_numeric_value_is_exactly_the_parse_of_the_stated_value(
    scene: Scene, value_text: str, value_numeric: Decimal | None
) -> None:
    assert write_observation(
        scene, observation={"value_text": value_text, "value_numeric": value_numeric}
    )


@pytest.mark.parametrize(
    ("value_text", "value_numeric"),
    [
        ("118", Decimal("119")),  # not the parse
        ("118", None),  # a plain number must have its numeric
        ("148/92", Decimal("148")),  # a compound value has none
        ("no growth", Decimal("0")),
        ("<5", Decimal("5")),
    ],
)
def test_a_numeric_that_is_not_the_parse_of_the_value_is_refused(
    scene: Scene, value_text: str, value_numeric: Decimal | None
) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(
            scene, observation={"value_text": value_text, "value_numeric": value_numeric}
        )


@pytest.mark.parametrize(
    "observation",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 201},
        {"value_text": ""},
        {"value_text": "9" * 101, "value_numeric": None},
        {"unit": ""},
        {"unit": "  "},
        {"unit": "u" * 51},
        {"reference_range": " "},
        {"flag": "f" * 51},
    ],
)
def test_observation_texts_are_never_blank_or_huge(
    scene: Scene, observation: dict[str, Any]
) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(scene, observation=observation)


def test_an_observation_may_state_no_unit_range_or_flag(scene: Scene) -> None:
    assert write_observation(
        scene, observation={"unit": None, "reference_range": None, "flag": None}
    )


# --- medication content -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "medication",
    [
        {"status": "taking", "status_text": None},  # a status needs the words that state it
        {"status": None, "status_text": "restarted"},  # words need a status
        {"status": "unknown", "status_text": "restarted"},  # only the values in use exist
        {"status": "held", "status_text": "held"},
        {"substance": ""},
        {"substance": "  "},
        {"dose": ""},
        {"route": "r" * 51},
        {"frequency": " "},
        {"status_text": "s" * 101},
    ],
)
def test_medication_content_is_checked(med_scene: Scene, medication: dict[str, Any]) -> None:
    with pytest.raises(errors.CheckViolation):
        write_medication(med_scene, medication=medication)


@pytest.mark.parametrize("status", ["taking", "stopped", "planned"])
def test_the_medication_statuses_are_those_the_data_model_names(
    med_scene: Scene, status: str
) -> None:
    assert write_medication(med_scene, medication={"status": status, "status_text": "words"})


# --- the shape of a time ------------------------------------------------------------------------


def _times(**changes: Any) -> dict[str, Any]:
    return changes


NOT_STATED = _times(
    basis="not_stated",
    phrase=None,
    temporal_certainty="unknown",
    start_date=None,
    end_date=None,
    precision=None,
)
UNRESOLVED = _times(basis="unresolved", start_date=None, end_date=None, precision=None)
RELATIVE = _times(
    basis="relative_to_document_date",
    anchor_date=date(2024, 3, 18),
    anchor_precision="day",
    start_date=date(2024, 3, 4),
    end_date=date(2024, 3, 10),
)


def test_a_time_the_document_does_not_state_is_a_row_with_nothing_in_it(scene: Scene) -> None:
    assert write_observation(scene, temporal=NOT_STATED, phrase_quote=None)


def test_an_unresolved_time_keeps_its_words_and_has_no_dates(scene: Scene) -> None:
    assert write_observation(scene, temporal=UNRESOLVED)


def test_a_relative_time_names_the_anchor_it_was_resolved_against(scene: Scene) -> None:
    assert write_observation(scene, temporal=RELATIVE)


@pytest.mark.parametrize(
    ("temporal", "phrase_quote"),
    [
        # not_stated carries nothing, and is "unknown" about its certainty
        ({**NOT_STATED, "temporal_certainty": "stated"}, None),
        ({**NOT_STATED, "phrase": PHRASE}, None),
        ({**NOT_STATED, "start_date": date(2024, 3, 4), "precision": "day"}, None),
        (NOT_STATED, PHRASE),  # a phrase link without a phrase
        # unresolved has its words and no dates
        ({**UNRESOLVED, "phrase": None}, PHRASE),
        (UNRESOLVED, None),  # no evidence for the words
        ({**UNRESOLVED, "start_date": date(2024, 3, 4)}, PHRASE),
        ({**UNRESOLVED, "precision": "day"}, PHRASE),
        ({**UNRESOLVED, "anchor_date": date(2024, 3, 18), "anchor_precision": "day"}, PHRASE),
        # stated_date has bounds, a precision, and no anchor
        (_times(start_date=None, end_date=None), PHRASE),
        (_times(precision=None), PHRASE),
        (_times(anchor_date=date(2024, 3, 18), anchor_precision="day"), PHRASE),
        (_times(phrase=None), PHRASE),
        (_times(), None),  # no evidence for the words
        # a relative time has its anchor
        ({**RELATIVE, "anchor_date": None, "anchor_precision": None}, PHRASE),
        ({**RELATIVE, "precision": None}, PHRASE),
    ],
)
def test_a_time_must_have_the_shape_its_basis_requires(
    scene: Scene, temporal: dict[str, Any], phrase_quote: str | None
) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(scene, temporal=temporal, phrase_quote=phrase_quote)


def test_an_anchor_has_a_value_and_a_precision_together(scene: Scene) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(scene, temporal={**RELATIVE, "anchor_precision": None})
    with pytest.raises(errors.CheckViolation):
        write_observation(scene, temporal={**RELATIVE, "anchor_date": None})


@pytest.mark.parametrize(
    "temporal",
    [
        _times(basis="guessed"),
        _times(temporal_certainty="high"),
        _times(precision="hour"),
        _times(resolver_version=""),
        _times(resolver_version="v 1"),
        _times(resolver_version="1" * 21),
    ],
)
def test_only_the_values_in_use_are_accepted_for_a_time(
    scene: Scene, temporal: dict[str, Any]
) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(scene, temporal=temporal)


def test_a_time_does_not_end_before_it_starts(scene: Scene) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(
            scene, temporal=_times(start_date=date(2024, 3, 5), end_date=date(2024, 3, 4))
        )


def test_a_time_may_have_only_a_start(scene: Scene) -> None:
    """`since 2019` has no end: absent is not "today"."""
    assert write_observation(
        scene,
        temporal=_times(start_date=date(2019, 1, 1), end_date=None, precision="year"),
    )


@pytest.mark.parametrize(
    ("start", "end", "precision"),
    [
        (date(2024, 1, 1), date(2024, 12, 31), "year"),
        (date(2024, 3, 1), date(2024, 3, 31), "month"),
        (date(2024, 2, 1), date(2024, 2, 29), "month"),  # a leap February
        (date(2023, 2, 1), date(2023, 2, 28), "month"),
        (date(2024, 3, 4), date(2024, 3, 4), "day"),
        (date(2024, 3, 4), date(2024, 3, 10), "day"),  # a week
        (date(2019, 1, 1), None, "year"),
        (date(2019, 6, 1), None, "month"),
    ],
)
def test_bounds_are_period_edges_that_agree_with_the_precision(
    scene: Scene, start: date, end: date | None, precision: str
) -> None:
    assert write_observation(
        scene, temporal=_times(start_date=start, end_date=end, precision=precision)
    )


@pytest.mark.parametrize(
    ("start", "end", "precision"),
    [
        (date(2024, 2, 1), date(2024, 12, 31), "year"),  # a year starts on January 1st
        (date(2024, 1, 1), date(2024, 12, 30), "year"),  # and ends on December 31st
        (date(2024, 1, 15), date(2024, 12, 31), "year"),
        (date(2024, 3, 2), date(2024, 3, 31), "month"),  # a month starts on its first day
        (date(2024, 3, 1), date(2024, 3, 30), "month"),  # and ends on its last
        (date(2024, 2, 1), date(2024, 2, 28), "month"),  # not the last day of a leap February
    ],
)
def test_bounds_cannot_claim_a_precision_they_do_not_have(
    scene: Scene, start: date, end: date, precision: str
) -> None:
    with pytest.raises(errors.CheckViolation):
        write_observation(
            scene, temporal=_times(start_date=start, end_date=end, precision=precision)
        )


def test_an_anchor_is_the_start_of_the_period_its_precision_names(scene: Scene) -> None:
    ok = {**RELATIVE, "anchor_date": date(2024, 3, 1), "anchor_precision": "month"}
    assert write_observation(scene, temporal=ok)


def test_an_anchor_cannot_pretend_to_more_precision_than_it_has(conn: Connection) -> None:
    scene = make_scene(conn, text=OBS_TEXT)
    for date_, precision in ((date(2024, 3, 15), "month"), (date(2024, 3, 1), "year")):
        with pytest.raises(errors.CheckViolation):
            write_observation(
                scene,
                temporal={**RELATIVE, "anchor_date": date_, "anchor_precision": precision},
                proposal=f"p-{precision}",
            )


# --- the evidence of a time ---------------------------------------------------------------------


def test_a_time_cannot_be_evidenced_by_a_support_link(scene: Scene) -> None:
    """The phrase's evidence must have the role `context`, not merely be a link of the fact."""
    with pytest.raises(errors.ForeignKeyViolation):
        write_observation(
            scene,
            phrase_quote=None,
            phrase_on_support_link=True,
            temporal={"phrase": PHRASE},
        )
    assert _count(scene.conn, "fact") == 0


def test_a_time_cannot_use_another_facts_evidence(scene: Scene) -> None:
    first = write_observation(scene)
    row = scene.conn.execute(
        "SELECT phrase_evidence_id FROM fact_temporal WHERE fact_id = %s", (first,)
    ).fetchone()
    assert row is not None
    # Refused twice over: one link serves one time (unique), and it belongs to its own fact (key).
    with pytest.raises(errors.IntegrityError):
        write_observation(
            scene,
            proposal="second",
            quote="Creatinine 92 umol/L",
            phrase_quote=None,
            temporal={"phrase": PHRASE, "phrase_evidence_id": row["phrase_evidence_id"]},
        )
    assert _count(scene.conn, "fact") == 1


def test_the_evidence_of_a_time_must_come_from_the_run_that_created_the_revision(
    scene: Scene,
) -> None:
    other_run = new_extract_run(
        scene.conn,
        scene.version,
        scene.parse_run,
        scene.prompt,
        status="running",
        model="another-model-1",
    )
    with pytest.raises(errors.IntegrityConstraintViolation, match="run that created the revision"):
        write_observation(scene, context_run=other_run)


def test_a_context_link_that_no_time_names_is_refused_when_the_transaction_commits(
    scene: Scene,
) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="context link"):
        write_observation(scene, stray_context_quote="Creatinine 92 umol/L")
    assert _count(scene.conn, "fact") == 0
    assert _count(scene.conn, "evidence_link") == 0


def test_a_context_link_may_not_be_written_for_a_condition(conn: Connection) -> None:
    scene = make_scene(conn)
    fact = write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="context link"):
        conn.execute(
            "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id, role) "
            "SELECT %s, source_span_id, processing_run_id, 'context' FROM evidence_link "
            "WHERE fact_id = %s",
            (fact, fact),
        )


def test_the_evidence_of_a_time_is_in_a_document_of_the_facts_own_subject(
    conn: Connection,
) -> None:
    """The existing scope triggers apply to a `context` link like any other link."""
    scene = make_scene(conn, text=OBS_TEXT, label="SYN-0001")
    stranger = make_scene(conn, text=OBS_TEXT, label="SYN-0009")
    foreign_span = conn.execute(
        "INSERT INTO source_span (segment_id, start_offset, end_offset, quote) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (stranger.segment, 0, len(OBS_QUOTE), OBS_QUOTE),
    ).fetchone()
    assert foreign_span is not None
    fact = write_observation(scene)
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute(
            "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id, role) "
            "VALUES (%s, %s, %s, 'context')",
            (fact, foreign_span["id"], scene.run),
        )


# --- nothing is edited or deleted ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "assignment"),
    [
        ("fact_observation", "name = 'something else'"),
        ("fact_medication_statement", "substance = 'something else'"),
        ("fact_temporal", "temporal_certainty = 'hedged'"),
    ],
)
def test_typed_content_and_time_are_immutable(
    conn: Connection, table: str, assignment: str
) -> None:
    scene = make_scene(conn, text=OBS_TEXT + " " + MED_TEXT)
    write_observation(scene)
    write_medication(scene)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute(f"UPDATE {table} SET {assignment}")  # noqa: S608
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute(f"DELETE FROM {table}")  # noqa: S608
    assert _count(conn, table) >= 1
