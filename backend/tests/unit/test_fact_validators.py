"""Judging observations, medication statements, and their time (ADR-0017).

The rules under test: every text a proposal states must be the note's own words and appear in
its own quote; nothing is converted or computed; a status needs the words that state it; a time
is located like any quote and then resolved by code against the recorded document date, never a
default.
"""

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from medatlas.extraction.service.selector import InputGroup, select_groups
from medatlas.extraction.service.validation import ProposalValidator, Seen
from medatlas.extraction.type.extraction import FactExtraction
from medatlas.extraction.type.temporal import Anchor
from medatlas.fact.type.fact import (
    ConditionToRecord,
    MedicationToRecord,
    ObservationToRecord,
)
from tests.extraction_support import (
    medication_proposal,
    observation_proposal,
    proposal,
    segment,
    time_proposal,
)

DATES = "Collected: 2024-03-04 08:15 and reported the same day. Seen two weeks ago."
LAB = (
    "Haemoglobin 118 g/L 120 - 155 Low. Sodium 136 mmol/L. Blood pressure 148/92 mmHg. "
    "Result <5 mg/L. Oxygen saturation 96% on room air. Creatinine 92 umol/L. "
    "Creatinine 92 umol/L."
)
MEDS = (
    "Metformin 500 mg orally twice daily (resumed). Aspirin was stopped last week. "
    "Ramipril 5 mg once daily. Atorvastatin 20 mg at night."
)
P1 = segment("p1", DATES)
P2 = segment("p2", LAB, ordinal=2)
P3 = segment("p3", MEDS, ordinal=3)
DAY = Anchor(date(2024, 3, 18), "day")


def _group() -> InputGroup:
    return select_groups([P1, P2, P3])[0]


def _check(
    *,
    observations: tuple[dict[str, Any], ...] = (),
    medications: tuple[dict[str, Any], ...] = (),
    conditions: tuple[dict[str, Any], ...] = (),
    procedures: tuple[dict[str, Any], ...] = (),
    events: tuple[dict[str, Any], ...] = (),
    anchor: Anchor | None = None,
    seen: set[Seen] | None = None,
) -> tuple[ProposalValidator, list[Any]]:
    validator = ProposalValidator(uuid4(), _group(), seen if seen is not None else set(), anchor)
    reply = FactExtraction.model_validate(
        {
            "conditions": list(conditions),
            "observations": list(observations),
            "medications": list(medications),
            "procedures": list(procedures),
            "events": list(events),
        }
    )
    return validator, validator.check(reply)


def _only_observation(validator: ProposalValidator) -> ObservationToRecord:
    (accepted,) = validator.accepted
    assert isinstance(accepted, ObservationToRecord)
    return accepted


def _only_medication(validator: ProposalValidator) -> MedicationToRecord:
    (accepted,) = validator.accepted
    assert isinstance(accepted, MedicationToRecord)
    return accepted


def hb(**changes: Any) -> dict[str, Any]:
    """The haemoglobin proposal as a model would write it, with raw overrides."""
    base = observation_proposal(
        "p2",
        "Haemoglobin 118 g/L 120 - 155 Low",
        "Haemoglobin",
        "118",
        unit="g/L",
        reference_range="120 - 155",
        flag="Low",
    )
    return {**base, **changes}


def metformin(**changes: Any) -> dict[str, Any]:
    """The metformin proposal as a model would write it, with raw overrides."""
    base = medication_proposal(
        "p3",
        "Metformin 500 mg orally twice daily (resumed)",
        "Metformin",
        dose="500 mg",
        route="orally",
        frequency="twice daily",
        status="taking",
        status_words="resumed",
    )
    return {**base, **changes}


# --- observations -------------------------------------------------------------------------------


def test_an_observation_is_accepted_with_its_own_words_and_a_span_of_the_source() -> None:
    validator, rejections = _check(observations=(hb(),))
    assert rejections == []
    observation = _only_observation(validator)
    assert (observation.name, observation.value_text, observation.unit) == (
        "Haemoglobin",
        "118",
        "g/L",
    )
    assert (observation.reference_range, observation.flag) == ("120 - 155", "Low")
    assert observation.value_numeric == Decimal("118")
    span = observation.span
    assert span.segment_id == P2.id
    assert LAB[span.start_offset : span.end_offset] == span.quote
    assert span.quote == "Haemoglobin 118 g/L 120 - 155 Low"


@pytest.mark.parametrize(
    ("quote", "name", "value", "unit", "numeric"),
    [
        ("Sodium 136 mmol/L", "Sodium", "136", "mmol/L", Decimal("136")),
        ("Blood pressure 148/92 mmHg", "Blood pressure", "148/92", "mmHg", None),
        ("Result <5 mg/L", "Result", "<5", "mg/L", None),
        ("Oxygen saturation 96% on room air", "Oxygen saturation", "96", "%", Decimal("96")),
    ],
)
def test_a_value_is_kept_as_the_note_writes_it_and_only_a_plain_number_has_a_numeric(
    quote: str, name: str, value: str, unit: str, numeric: Decimal | None
) -> None:
    validator, rejections = _check(
        observations=(observation_proposal("p2", quote, name, value, unit=unit),)
    )
    assert rejections == []
    observation = _only_observation(validator)
    assert (observation.value_text, observation.unit) == (value, unit)  # never converted
    assert observation.value_numeric == numeric


def test_an_observation_may_state_no_unit_range_or_flag_and_a_blank_is_none() -> None:
    validator, rejections = _check(
        observations=(
            observation_proposal(
                "p2",
                "Sodium 136 mmol/L",
                "Sodium",
                "136",
                unit="  ",
                reference_range="",
                flag=None,
            ),
        )
    )
    assert rejections == []
    observation = _only_observation(validator)
    assert (observation.unit, observation.reference_range, observation.flag) == (None, None, None)


@pytest.mark.parametrize(
    ("changes", "layer", "reason"),
    [
        ({"name": "Ferritin"}, "domain", "name_not_in_quote"),
        ({"name": "  "}, "domain", "empty_name"),
        ({"name": "x" * 201}, "domain", "name_too_long"),
        ({"value": "119"}, "domain", "value_not_in_quote"),
        ({"value": "11"}, "domain", "value_not_in_quote"),  # part of 118, not the value
        ({"value": "8"}, "domain", "value_not_in_quote"),
        ({"value": "  "}, "domain", "empty_value"),  # "" itself fails the schema
        ({"value": "1" * 101}, "domain", "value_too_long"),
        ({"unit": "mg/L"}, "domain", "unit_not_in_quote"),
        ({"unit": "mmol/L"}, "domain", "unit_not_in_quote"),
        ({"unit": "u" * 51}, "domain", "unit_too_long"),
        ({"reference_range": "120 - 160"}, "domain", "range_not_in_quote"),
        ({"reference_range": "r" * 101}, "domain", "range_too_long"),
        ({"flag": "High"}, "domain", "flag_not_in_quote"),
        ({"flag": "Lo"}, "domain", "flag_not_in_quote"),  # part of Low, not the flag
        ({"flag": "f" * 51}, "domain", "flag_too_long"),
    ],
)
def test_an_observation_that_states_what_its_quote_does_not_is_rejected(
    changes: dict[str, Any], layer: str, reason: str
) -> None:
    validator, rejections = _check(observations=(hb(**changes),))
    assert validator.accepted == []
    (rejection,) = rejections
    assert (rejection.layer, rejection.reason_code) == (layer, reason)


def test_a_unit_that_is_only_the_end_of_another_unit_is_not_found() -> None:
    """`g/L` is not in `mg/L`: a boundary is required at the edges that are letters or digits."""
    validator, rejections = _check(
        observations=(observation_proposal("p2", "Result <5 mg/L", "Result", "<5", unit="g/L"),)
    )
    assert validator.accepted == []
    assert [r.reason_code for r in rejections] == ["unit_not_in_quote"]


def test_a_digit_is_not_found_inside_a_longer_decimal() -> None:
    note = segment("p1", "Glucose 11.2 mmol/L and 2 more.")
    group = select_groups([note])[0]
    validator = ProposalValidator(uuid4(), group, set())
    rejections = validator.check(
        FactExtraction.model_validate(
            {
                "conditions": [],
                "observations": [
                    observation_proposal("p1", "Glucose 11.2 mmol/L", "Glucose", "2", unit="mmol/L")
                ],
                "medications": [],
                "procedures": [],
                "events": [],
            }
        )
    )
    assert [r.reason_code for r in rejections] == ["value_not_in_quote"]


# --- medication statements ----------------------------------------------------------------------


def test_a_medication_statement_is_accepted_as_stated() -> None:
    validator, rejections = _check(medications=(metformin(),))
    assert rejections == []
    medication = _only_medication(validator)
    assert (medication.substance, medication.dose, medication.route, medication.frequency) == (
        "Metformin",
        "500 mg",
        "orally",
        "twice daily",
    )
    assert (medication.status, medication.status_text) == ("taking", "resumed")


def test_a_medication_that_says_nothing_about_its_use_has_no_status() -> None:
    validator, rejections = _check(
        medications=(
            medication_proposal(
                "p3",
                "Ramipril 5 mg once daily",
                "Ramipril",
                dose="5 mg",
                frequency="once daily",
            ),
        )
    )
    assert rejections == []
    medication = _only_medication(validator)
    assert (medication.status, medication.status_text) == (None, None)
    assert medication.route is None


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"substance": "Insulin"}, "substance_not_in_quote"),
        ({"substance": "  "}, "empty_substance"),
        ({"substance": "s" * 201}, "substance_too_long"),
        ({"dose": "50 mg"}, "dose_not_in_quote"),
        ({"dose": "00 mg"}, "dose_not_in_quote"),  # the end of 500 mg is not a dose
        ({"dose": "500 mg daily"}, "dose_not_in_quote"),
        ({"dose": "d" * 101}, "dose_too_long"),
        ({"route": "intravenously"}, "route_not_in_quote"),
        ({"route": "r" * 51}, "route_too_long"),
        ({"frequency": "three times daily"}, "frequency_not_in_quote"),
        ({"frequency": "f" * 101}, "frequency_too_long"),
        ({"status": "taking", "status_words": None}, "status_incomplete"),
        ({"status": None, "status_words": "resumed"}, "status_incomplete"),
        ({"status": "taking", "status_words": "started"}, "status_not_in_quote"),
        ({"status": "taking", "status_words": "w" * 101}, "status_words_too_long"),
    ],
)
def test_a_medication_statement_that_states_what_its_quote_does_not_is_rejected(
    changes: dict[str, Any], reason: str
) -> None:
    validator, rejections = _check(medications=(metformin(**changes),))
    assert validator.accepted == []
    (rejection,) = rejections
    assert (rejection.layer, rejection.reason_code) == ("domain", reason)


def test_a_dose_is_never_found_inside_a_larger_number() -> None:
    note = segment("p1", "Metformin 5000 mg daily.")
    group = select_groups([note])[0]
    validator = ProposalValidator(uuid4(), group, set())
    rejections = validator.check(
        FactExtraction.model_validate(
            {
                "conditions": [],
                "observations": [],
                "medications": [
                    medication_proposal("p1", "Metformin 5000 mg daily", "Metformin", dose="500 mg")
                ],
                "procedures": [],
                "events": [],
            }
        )
    )
    assert [r.reason_code for r in rejections] == ["dose_not_in_quote"]


# --- time ---------------------------------------------------------------------------------------


def test_a_proposal_with_no_time_is_not_stated_and_nothing_is_filled_in() -> None:
    validator, _ = _check(observations=(hb(time=None),), anchor=DAY)
    temporal = _only_observation(validator).temporal
    assert (temporal.basis, temporal.phrase, temporal.phrase_span) == ("not_stated", None, None)
    assert (temporal.start, temporal.end, temporal.precision) == (None, None, None)
    assert (temporal.anchor_start, temporal.certainty) == (None, "unknown")


def test_a_stated_date_is_resolved_and_keeps_its_words_and_its_own_evidence() -> None:
    validator, rejections = _check(
        observations=(
            hb(time=time_proposal("p1", "Collected: 2024-03-04 08:15", "2024-03-04 08:15")),
        )
    )
    assert rejections == []
    temporal = _only_observation(validator).temporal
    assert (temporal.basis, temporal.phrase) == ("stated_date", "2024-03-04 08:15")
    assert (temporal.start, temporal.end, temporal.precision) == (
        date(2024, 3, 4),
        date(2024, 3, 4),
        "day",
    )
    assert (temporal.anchor_start, temporal.anchor_precision) == (None, None)
    assert temporal.resolver_version == "1"
    span = temporal.phrase_span
    assert span is not None
    assert span.segment_id == P1.id  # the time is in another entry than the value
    assert DATES[span.start_offset : span.end_offset] == span.quote == "Collected: 2024-03-04 08:15"


def test_a_relative_time_is_resolved_against_the_recorded_document_date_and_names_it() -> None:
    validator, rejections = _check(
        observations=(hb(time=time_proposal("p1", "Seen two weeks ago.", "two weeks ago")),),
        anchor=DAY,
    )
    assert rejections == []
    temporal = _only_observation(validator).temporal
    assert temporal.basis == "relative_to_document_date"
    assert (temporal.start, temporal.end, temporal.precision) == (
        date(2024, 3, 4),
        date(2024, 3, 10),
        "day",
    )
    assert (temporal.anchor_start, temporal.anchor_precision) == (date(2024, 3, 18), "day")


def test_without_a_document_date_a_relative_time_stays_unresolved_with_its_words() -> None:
    """Never the upload date, never today: no anchor means the words are kept and not resolved."""
    validator, rejections = _check(
        observations=(hb(time=time_proposal("p1", "Seen two weeks ago.", "two weeks ago")),),
        anchor=None,
    )
    assert rejections == []
    temporal = _only_observation(validator).temporal
    assert (temporal.basis, temporal.phrase) == ("unresolved", "two weeks ago")
    assert (temporal.start, temporal.end, temporal.precision, temporal.anchor_start) == (
        None,
        None,
        None,
        None,
    )
    assert temporal.phrase_span is not None  # still evidenced: the words are in the note


def test_a_month_precision_document_date_cannot_place_a_day_relative_time() -> None:
    validator, _ = _check(
        observations=(hb(time=time_proposal("p1", "Seen two weeks ago.", "two weeks ago")),),
        anchor=Anchor(date(2024, 3, 1), "month"),
    )
    assert _only_observation(validator).temporal.basis == "unresolved"


def test_code_never_records_a_time_as_more_certain_than_its_words() -> None:
    note = segment("p1", "Seen about two weeks ago. Creatinine 92 umol/L.")
    group = select_groups([note])[0]

    def run(certainty: str):  # type: ignore[no-untyped-def]
        v = ProposalValidator(uuid4(), group, set(), DAY)
        v.check(
            FactExtraction.model_validate(
                {
                    "conditions": [],
                    "observations": [
                        observation_proposal(
                            "p1",
                            "Creatinine 92 umol/L",
                            "Creatinine",
                            "92",
                            unit="umol/L",
                            time=time_proposal(
                                "p1",
                                "about two weeks ago",
                                "about two weeks ago",
                                certainty=certainty,
                            ),
                        )
                    ],
                    "medications": [],
                    "procedures": [],
                    "events": [],
                }
            )
        )
        return _only_observation(v).temporal

    assert run("stated").certainty == "hedged"  # lowered: the words say "about"
    assert run("hedged").certainty == "hedged"
    assert run("unknown").certainty == "unknown"  # never raised either


@pytest.mark.parametrize(
    ("time", "layer", "reason"),
    [
        (time_proposal("p9", "2024-03-04"), "evidence", "time_unknown_segment"),
        (time_proposal("p1", "2025-01-01"), "evidence", "time_quote_not_found"),
        (time_proposal("p1", "a"), "evidence", "time_quote_ambiguous"),
        (
            time_proposal("p1", "Collected: 2024-03-04", "2025-01-01"),
            "domain",
            "time_expression_not_in_quote",
        ),
        (time_proposal("p1", "Collected: 2024-03-04", "   "), "domain", "empty_time_expression"),
    ],
)
def test_a_time_the_note_does_not_contain_rejects_the_whole_proposal(
    time: dict[str, str], layer: str, reason: str
) -> None:
    """The note is not claimed to state no time when the model said it did."""
    validator, rejections = _check(observations=(hb(time=time),))
    assert validator.accepted == []
    (rejection,) = rejections
    assert (rejection.layer, rejection.reason_code) == (layer, reason)


def test_an_over_long_time_expression_is_rejected() -> None:
    padding = "y" * 250
    note = segment("p1", f"Creatinine 92 umol/L measured {padding}")
    group = select_groups([note])[0]
    validator = ProposalValidator(uuid4(), group, set())
    rejections = validator.check(
        FactExtraction.model_validate(
            {
                "conditions": [],
                "observations": [
                    observation_proposal(
                        "p1",
                        "Creatinine 92 umol/L",
                        "Creatinine",
                        "92",
                        unit="umol/L",
                        time=time_proposal("p1", padding, padding),
                    )
                ],
                "medications": [],
                "procedures": [],
                "events": [],
            }
        )
    )
    assert [(r.layer, r.reason_code) for r in rejections] == [
        ("domain", "time_expression_too_long")
    ]


def test_an_unsupported_time_is_kept_unresolved_and_not_guessed() -> None:
    note = segment("p1", "Result 5 mg/L, drawn after the surgery.")
    group = select_groups([note])[0]
    validator = ProposalValidator(uuid4(), group, set(), DAY)
    rejections = validator.check(
        FactExtraction.model_validate(
            {
                "conditions": [],
                "observations": [
                    observation_proposal(
                        "p1",
                        "Result 5 mg/L",
                        "Result",
                        "5",
                        unit="mg/L",
                        time=time_proposal("p1", "after the surgery"),
                    )
                ],
                "medications": [],
                "procedures": [],
                "events": [],
            }
        )
    )
    assert rejections == []
    temporal = _only_observation(validator).temporal
    assert (temporal.basis, temporal.phrase, temporal.start) == (
        "unresolved",
        "after the surgery",
        None,
    )


# --- identity and the order of rejections -------------------------------------------------------


def test_the_same_row_under_different_times_is_not_a_duplicate() -> None:
    two_dates = segment("p1", "Collected 2024-03-04. Collected 2024-03-18. Creatinine 92 umol/L.")
    group = select_groups([two_dates])[0]
    row = ("p1", "Creatinine 92 umol/L", "Creatinine", "92")
    validator = ProposalValidator(uuid4(), group, set())
    rejections = validator.check(
        FactExtraction.model_validate(
            {
                "conditions": [],
                "observations": [
                    observation_proposal(
                        *row,
                        unit="umol/L",
                        time=time_proposal("p1", "Collected 2024-03-04", "2024-03-04"),
                    ),
                    observation_proposal(
                        *row,
                        unit="umol/L",
                        time=time_proposal("p1", "Collected 2024-03-18", "2024-03-18"),
                    ),
                ],
                "medications": [],
                "procedures": [],
                "events": [],
            }
        )
    )
    assert rejections == []
    assert len(validator.accepted) == 2


def test_the_same_proposal_listed_twice_at_the_same_place_is_a_duplicate() -> None:
    validator, rejections = _check(observations=(hb(), hb()))
    assert len(validator.accepted) == 1
    assert [(r.layer, r.reason_code) for r in rejections] == [("domain", "duplicate_proposal")]


def test_indexes_count_conditions_then_observations_then_medications() -> None:
    validator, rejections = _check(
        conditions=(proposal("p2", "Sodium"),),
        observations=(hb(value="119"), hb()),
        medications=(metformin(dose="1 g"), metformin()),
    )
    kinds = [type(fact) for fact in validator.accepted]
    assert kinds == [ConditionToRecord, ObservationToRecord, MedicationToRecord]
    assert [(r.proposal_index, r.reason_code) for r in rejections] == [
        (1, "value_not_in_quote"),
        (3, "dose_not_in_quote"),
    ]


def test_a_bad_medication_does_not_discard_a_good_observation() -> None:
    validator, rejections = _check(
        observations=(hb(),), medications=(metformin(substance="Insulin"),)
    )
    assert [type(fact) for fact in validator.accepted] == [ObservationToRecord]
    assert [r.reason_code for r in rejections] == ["substance_not_in_quote"]


def test_rejections_carry_codes_only_never_the_proposals_words() -> None:
    _, rejections = _check(
        observations=(hb(name="SENTINEL-FABRICATED-NAME"),),
        medications=(metformin(substance="SENTINEL-FABRICATED-DRUG"),),
    )
    assert len(rejections) == 2
    assert "SENTINEL" not in repr(rejections)
