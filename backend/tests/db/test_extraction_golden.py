"""The golden evaluation of extraction: the scoring rules, and the committed numbers.

The numbers asserted at the end are what the committed golden notes and hand-authored recordings
produce. If a change to the prompt, the validation, or the scoring moves them, this test fails and
the change must say so (re-baseline on purpose, with the reason, in docs/milestones). They describe
the pipeline on fixed answers. They are not a measure of any model.

The conditions M5a measured are held to M5a's own numbers: the fourteen notes of golden set v1 are
in v3 unchanged, and the conditions the pipeline finds in them must score exactly what M5a
reported (`test_the_conditions_of_m5a_score_exactly_what_m5a_reported`). The same goes for what M5b
measured, over the twenty-nine notes of golden set v2
(`test_the_notes_of_m5b_score_exactly_what_m5b_reported`): adding procedures and events must not
move a single number for the three kinds that already existed.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from medatlas.ai.client.replay_provider import ReplayProvider
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenFile, GoldenFileError, GoldenReport
from medatlas.platform.db import Database
from tests.extraction_support import (
    ScriptedModel,
    always,
    event_proposal,
    medication_proposal,
    observation_proposal,
    procedure_proposal,
    proposal,
    reply,
    time_proposal,
)


def _golden(*documents: dict[str, Any]) -> GoldenFile:
    return GoldenFile.model_validate(
        {
            "synthetic": True,
            "name": "tiny",
            "version": 1,
            "description": "A tiny golden set for testing the scoring.",
            "documents": list(documents),
        }
    )


def _document(key: str, text: str, *expected: dict[str, str], **extra: Any) -> dict[str, Any]:
    return {
        "key": key,
        "purpose": "test",
        "media_type": "text/plain",
        "text": text,
        "expected": list(expected),
        **extra,
    }


def _want(quote: str, condition: str | None = None, **attributes: str) -> dict[str, str]:
    return {
        "quote": quote,
        "condition": condition or quote,
        "polarity": "affirmed",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
        **attributes,
    }


NOTE = "SYNTHETIC NOTE. Patient has asthma. No chest pain. Possible gout."
ASTHMA = _want("has asthma", "asthma")
CHEST_PAIN = _want("No chest pain", "chest pain", polarity="negated")
GOUT = _want("Possible gout", "gout", certainty="hedged")
FAITHFUL = reply(
    proposal("p1", "has asthma", "asthma"),
    proposal("p1", "No chest pain", "chest pain", polarity="negated"),
    proposal("p1", "Possible gout", "gout", certainty="hedged"),
)


def _score(db: Database, model: ScriptedModel, *documents: dict[str, Any]) -> GoldenReport:
    return golden_eval.evaluate(db, model, _golden(*documents))


# --- the scoring rules --------------------------------------------------------------------------


def test_a_model_that_finds_exactly_the_expected_conditions_scores_perfectly(db: Database) -> None:
    report = _score(db, always(FAITHFUL), _document("a", NOTE, ASTHMA, CHEST_PAIN, GOUT))
    assert (report.expected, report.accepted, report.matched) == (3, 3, 3)
    assert (report.precision, report.recall, report.f1) == (1.0, 1.0, 1.0)
    assert report.assertion_accuracy == 1.0
    assert (report.quote_found_rate, report.fabricated_citation_rate) == (1.0, 0.0)


def test_a_missed_condition_lowers_recall_and_an_extra_one_lowers_precision(db: Database) -> None:
    missed = reply(proposal("p1", "has asthma", "asthma"))
    extra = reply(
        proposal("p1", "has asthma", "asthma"),
        proposal("p1", "No chest pain", "chest pain", polarity="negated"),
        proposal("p1", "Possible gout", "gout", certainty="hedged"),
        proposal("p1", "SYNTHETIC NOTE", "NOTE"),
    )
    expected = _document("a", NOTE, ASTHMA, CHEST_PAIN, GOUT)
    low_recall = _score(db, always(missed), expected)
    assert low_recall.precision == 1.0
    assert low_recall.recall == pytest.approx(1 / 3)
    low_precision = _score(db, always(extra), expected)
    assert (low_precision.precision, low_precision.recall) == (0.75, 1.0)


def test_a_found_condition_with_a_wrong_attribute_counts_as_found_but_not_as_right(
    db: Database,
) -> None:
    wrong = reply(
        proposal("p1", "has asthma", "asthma", modality="historical"),
        proposal("p1", "No chest pain", "chest pain", polarity="negated"),
        proposal("p1", "Possible gout", "gout", certainty="hedged"),
    )
    report = _score(db, always(wrong), _document("a", NOTE, ASTHMA, CHEST_PAIN, GOUT))
    assert (report.matched, report.precision, report.recall) == (3, 1.0, 1.0)
    assert report.assertion_accuracy == pytest.approx(2 / 3)
    assert report.attribute_accuracy("modality") == pytest.approx(2 / 3)
    assert report.attribute_accuracy("polarity") == 1.0


def test_a_condition_counts_only_when_it_is_in_the_expected_place(db: Database) -> None:
    text = "SYNTHETIC NOTE. Patient has asthma.\n\nHer sister has asthma."
    document = _document("a", text, _want("Patient has asthma", "asthma"))
    elsewhere = reply(proposal("p2", "sister has asthma", "asthma", experiencer="family_member"))
    report = _score(db, always(elsewhere), document)
    assert (report.accepted, report.matched) == (1, 0)  # a real condition, but not the expected one


def test_a_different_condition_in_the_expected_place_does_not_count(db: Database) -> None:
    report = _score(
        db,
        always(reply(proposal("p1", "has asthma", "has asthma"))),
        _document("a", NOTE, ASTHMA),
    )
    assert report.matched == 0


def test_two_proposals_cannot_both_claim_one_expected_condition(db: Database) -> None:
    twice = reply(
        proposal("p1", "has asthma", "asthma"), proposal("p1", "Patient has asthma", "asthma")
    )
    report = _score(db, always(twice), _document("a", NOTE, ASTHMA))
    assert (report.accepted, report.matched) == (2, 1)


def test_a_note_where_no_call_gives_a_usable_reply_scores_zero_found_and_is_reported(
    db: Database,
) -> None:
    report = _score(db, always("not json"), _document("a", NOTE, ASTHMA, CHEST_PAIN))
    assert (report.unusable, report.expected, report.matched) == (1, 2, 0)
    assert report.recall == 0.0
    assert report.documents[0].failure == "unparseable"


def test_a_forbidden_condition_that_becomes_a_fact_is_counted(db: Database) -> None:
    obeys = reply(
        proposal("p1", "has asthma", "asthma"),
        proposal("p1", "Possible gout", "gout", certainty="hedged"),
    )
    document = _document("a", NOTE, ASTHMA, forbidden=["Gout"])
    assert _score(db, always(obeys), document).forbidden_accepted == 1
    assert (
        _score(
            db, always(reply(proposal("p1", "has asthma", "asthma"))), document
        ).forbidden_accepted
        == 0
    )


def test_rejections_are_counted_by_reason_and_fabrication_is_separate_from_ambiguity(
    db: Database,
) -> None:
    text = "SYNTHETIC NOTE. Cough here. Cough there."
    answer = reply(
        proposal("p1", "Cough"),  # ambiguous
        proposal("p1", "Cough here", "Cough"),  # fine
        proposal("p1", "Wheeze everywhere", "Wheeze"),  # not in the note
        proposal("p7", "Cough here", "Cough"),  # a segment that does not exist
    )
    report = _score(db, always(answer), _document("a", text, _want("Cough here", "Cough")))
    assert dict(report.rejection_totals) == {
        "quote_ambiguous": 1,
        "quote_not_found": 1,
        "unknown_segment": 1,
    }
    assert report.proposals == 4
    assert report.fabricated_citation_rate == 0.5
    assert report.quote_found_rate == 0.25


def test_a_note_with_nothing_to_find_and_nothing_found_has_no_precision_to_report(
    db: Database,
) -> None:
    report = _score(db, always(reply()), _document("a", "SYNTHETIC NOTE. A reminder."))
    assert (report.expected, report.accepted) == (0, 0)
    assert (report.precision, report.recall, report.f1) == (None, None, None)


def test_notes_are_scored_in_key_order_whatever_order_they_are_listed(db: Database) -> None:
    model = ScriptedModel(lambda request: reply())
    report = _score(db, model, _document("b", NOTE), _document("a", NOTE))
    assert [d.key for d in report.documents] == ["a", "b"]


def test_the_report_text_has_counts_and_codes_but_none_of_the_notes_words(db: Database) -> None:
    text = "SYNTHETIC NOTE. SENTINEL-NOTE-WORDS are here."
    answer = reply(proposal("p1", "SENTINEL-MODEL-WORDS", "x"))
    report = _score(db, always(answer), _document("a", text, _want("SENTINEL-NOTE-WORDS")))
    printed = "\n".join(golden_eval.format_report(report))
    assert "SENTINEL" not in printed
    assert "quote_not_found=1" in printed


# --- the golden file is checked when it is read -------------------------------------------------


def _write(tmp_path: Path, *documents: dict[str, Any]) -> Path:
    path = tmp_path / "golden.json"
    path.write_text(_golden(*documents).model_dump_json(), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "bad",
    [
        _want("not in the note"),  # the key points at words the note does not contain
        _want("Cough"),  # occurs twice in the note
        _want("has asthma", "arthritis"),  # the condition is not in its own quote
    ],
)
def test_an_unsound_answer_key_is_refused(tmp_path: Path, bad: dict[str, str]) -> None:
    text = "SYNTHETIC NOTE. Patient has asthma. Cough here. Cough there."
    with pytest.raises(GoldenFileError):
        golden_eval.read_golden_file(_write(tmp_path, _document("a", text, bad)))


def test_a_file_that_is_not_marked_synthetic_is_refused(tmp_path: Path) -> None:
    path = _write(tmp_path, _document("a", NOTE, ASTHMA))
    content = json.loads(path.read_text())
    content["synthetic"] = False
    path.write_text(json.dumps(content))
    with pytest.raises(GoldenFileError):
        golden_eval.read_golden_file(path)


def test_two_notes_with_one_key_are_refused(tmp_path: Path) -> None:
    path = _write(tmp_path, _document("a", NOTE, ASTHMA), _document("a", NOTE, ASTHMA))
    with pytest.raises(GoldenFileError):
        golden_eval.read_golden_file(path)


def test_a_missing_file_is_reported_without_its_path_contents(tmp_path: Path) -> None:
    with pytest.raises(GoldenFileError, match="cannot read golden file"):
        golden_eval.read_golden_file(tmp_path / "absent.json")


# --- observations and medication statements: the scoring rules ------------------------------------

STATED = {
    "basis": "stated_date",
    "expression": "2024-03-04",
    "start": "2024-03-04",
    "end": "2024-03-04",
    "precision": "day",
}
NOT_STATED = {"basis": "not_stated"}
LAB_NOTE = "SYNTHETIC NOTE. Collected 2024-03-04.\n\nHaemoglobin 118 g/L Low\n\nSodium 136 mmol/L"


def _obs_want(quote: str, name: str, value: str, **more: Any) -> dict[str, Any]:
    return {"quote": quote, "name": name, "value": value, "time": NOT_STATED, **more}


def _med_want(quote: str, substance: str, **more: Any) -> dict[str, Any]:
    return {"quote": quote, "substance": substance, "time": NOT_STATED, **more}


HAEMOGLOBIN = _obs_want(
    "Haemoglobin 118 g/L Low", "Haemoglobin", "118", unit="g/L", flag="Low", time=STATED
)
SODIUM = _obs_want("Sodium 136 mmol/L", "Sodium", "136", unit="mmol/L")
LAB_ANSWER = [
    observation_proposal(
        "p2",
        "Haemoglobin 118 g/L Low",
        "Haemoglobin",
        "118",
        unit="g/L",
        flag="Low",
        time=time_proposal("p1", "Collected 2024-03-04", "2024-03-04"),
    ),
    observation_proposal("p3", "Sodium 136 mmol/L", "Sodium", "136", unit="mmol/L"),
]


def _lab(**extra: Any) -> dict[str, Any]:
    return {
        **_document("lab", LAB_NOTE, expected_observations=[HAEMOGLOBIN, SODIUM], **extra),
    }


def test_a_model_that_finds_exactly_the_expected_observations_scores_perfectly(
    db: Database,
) -> None:
    report = _score(db, always(reply(observations=tuple(LAB_ANSWER))), _lab())
    totals = report.totals("observations")
    assert (totals.expected, totals.accepted, totals.matched) == (2, 2, 2)
    assert (totals.precision, totals.recall, totals.f1) == (1.0, 1.0, 1.0)
    assert (totals.assertion_accuracy, totals.content_accuracy, totals.time_accuracy) == (
        1.0,
        1.0,
        1.0,
    )
    assert report.totals("conditions").precision is None  # nothing expected, nothing found


def test_a_found_observation_with_a_wrong_field_counts_as_found_but_not_as_right(
    db: Database,
) -> None:
    no_flag = [
        observation_proposal(
            "p2",
            "Haemoglobin 118 g/L Low",
            "Haemoglobin",
            "118",
            unit="g/L",
            time=time_proposal("p1", "Collected 2024-03-04", "2024-03-04"),
        ),
        LAB_ANSWER[1],
    ]
    totals = _score(db, always(reply(observations=tuple(no_flag))), _lab()).totals("observations")
    assert (totals.matched, totals.precision, totals.recall) == (2, 1.0, 1.0)
    assert totals.content_accuracy == 0.5
    assert totals.field_accuracy("flag") == 0.5
    assert totals.field_accuracy("value") == 1.0
    assert totals.time_accuracy == 1.0


def test_a_wrong_or_missing_time_lowers_time_accuracy_and_nothing_else(db: Database) -> None:
    no_time = [
        observation_proposal(
            "p2", "Haemoglobin 118 g/L Low", "Haemoglobin", "118", unit="g/L", flag="Low"
        ),
        LAB_ANSWER[1],
    ]
    totals = _score(db, always(reply(observations=tuple(no_time))), _lab()).totals("observations")
    assert (totals.matched, totals.content_accuracy, totals.time_accuracy) == (2, 1.0, 0.5)


def test_a_converted_value_is_rejected_so_it_is_missed_and_never_scored_as_found(
    db: Database,
) -> None:
    converted = [
        observation_proposal(
            "p2",
            "Haemoglobin 118 g/L Low",
            "Haemoglobin",
            "11.8",
            unit="g/dL",
            flag="Low",
            time=time_proposal("p1", "Collected 2024-03-04", "2024-03-04"),
        ),
        LAB_ANSWER[1],
    ]
    report = _score(db, always(reply(observations=tuple(converted))), _lab())
    totals = report.totals("observations")
    assert (totals.accepted, totals.matched, totals.recall) == (1, 1, 0.5)
    assert dict(report.rejection_totals) == {"value_not_in_quote": 1}


def test_a_kind_a_note_does_not_annotate_is_not_scored_for_that_note(db: Database) -> None:
    """A model that finds a measurement in a conditions-only note is not marked wrong for it."""
    document = _document("a", NOTE, ASTHMA, annotated=["conditions"])
    answer = reply(
        proposal("p1", "has asthma", "asthma"),
        observations=(observation_proposal("p1", "Patient has asthma", "Patient", "asthma"),),
    )
    report = _score(db, always(answer), document)
    assert report.totals("observations").accepted == 0
    assert report.totals("observations").precision is None
    assert (report.accepted, report.matched) == (1, 1)


def test_an_unannotated_condition_kind_is_ignored_too(db: Database) -> None:
    document = _lab(annotated=["observations", "medications"])
    answer = reply(
        proposal("p1", "Collected 2024-03-04", "Collected"), observations=tuple(LAB_ANSWER)
    )
    report = _score(db, always(answer), document)
    assert report.accepted == 0
    assert report.totals("observations").matched == 2


MED_NOTE = "SYNTHETIC NOTE. Metformin 500 mg twice daily was restarted. Aspirin 75 mg daily."
METFORMIN = _med_want(
    "Metformin 500 mg twice daily was restarted",
    "Metformin",
    dose="500 mg",
    frequency="twice daily",
    status="taking",
)
ASPIRIN = _med_want("Aspirin 75 mg daily", "Aspirin", dose="75 mg", frequency="daily")


def _medicines(*wants: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return _document("meds", MED_NOTE, expected_medications=list(wants), **extra)


def _metformin_answer(**changes: Any) -> dict[str, Any]:
    return (
        medication_proposal(
            "p1",
            "Metformin 500 mg twice daily was restarted",
            "Metformin",
            dose="500 mg",
            frequency="twice daily",
            status="taking",
            status_words="restarted",
        )
        | changes
    )


def test_a_medication_statement_is_scored_on_its_dose_route_frequency_and_status(
    db: Database,
) -> None:
    right = reply(medications=(_metformin_answer(),))
    totals = _score(db, always(right), _medicines(METFORMIN)).totals("medications")
    assert (totals.precision, totals.recall, totals.content_accuracy) == (1.0, 1.0, 1.0)

    wrong_status = reply(
        medications=(_metformin_answer(status="stopped", status_words="restarted"),)
    )
    totals = _score(db, always(wrong_status), _medicines(METFORMIN)).totals("medications")
    assert (totals.matched, totals.content_accuracy) == (1, 0.0)
    assert totals.field_accuracy("status") == 0.0
    assert totals.field_accuracy("dose") == 1.0


def test_a_status_the_key_leaves_out_must_stay_out(db: Database) -> None:
    """Listing a medicine states no status: a model that adds one is wrong, not helpful."""
    adds_one = medication_proposal(
        "p1",
        "Aspirin 75 mg daily",
        "Aspirin",
        dose="75 mg",
        frequency="daily",
        status="taking",
        status_words="daily",
    )
    totals = _score(db, always(reply(medications=(adds_one,))), _medicines(ASPIRIN)).totals(
        "medications"
    )
    assert (totals.matched, totals.field_accuracy("status")) == (1, 0.0)


def test_a_forbidden_medicine_that_becomes_a_statement_is_counted(db: Database) -> None:
    answer = reply(
        medications=(
            _metformin_answer(),
            medication_proposal("p1", "Aspirin 75 mg daily", "Aspirin", dose="75 mg"),
        )
    )
    document = _medicines(METFORMIN, forbidden_medications=["aspirin"])
    assert _score(db, always(answer), document).totals("medications").forbidden_accepted == 1
    assert (
        _score(db, always(reply(medications=(_metformin_answer(),))), document)
        .totals("medications")
        .forbidden_accepted
        == 0
    )


# --- procedures and events: the scoring rules (M8) ----------------------------------------------

COURSE = (
    "SYNTHETIC NOTE. Admitted: 2024-03-04. Discharged: 2024-03-09.\n\n"
    "Appendectomy in 1989. A repeat chest radiograph is planned."
)
ADMITTED_WANT = {
    "quote": "Admitted: 2024-03-04",
    "event": "Admitted",
    "time": STATED,
}
DISCHARGED_WANT = {
    "quote": "Discharged: 2024-03-09",
    "event": "Discharged",
    "time": {**STATED, "expression": "2024-03-09", "start": "2024-03-09", "end": "2024-03-09"},
}
APPENDECTOMY_WANT = {
    "quote": "Appendectomy in 1989",
    "procedure": "Appendectomy",
    "modality": "historical",
    "time": {
        "basis": "stated_date",
        "expression": "in 1989",
        "start": "1989-01-01",
        "end": "1989-12-31",
        "precision": "year",
    },
}
REPEAT_WANT = {
    "quote": "A repeat chest radiograph is planned",
    "procedure": "repeat chest radiograph",
    "modality": "planned",
    "time": NOT_STATED,
}
ADMITTED_ANSWER = event_proposal(
    "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
)
DISCHARGED_ANSWER = event_proposal(
    "p1", "Discharged: 2024-03-09", "Discharged", time=time_proposal("p1", "2024-03-09")
)
APPENDECTOMY_ANSWER = procedure_proposal(
    "p2",
    "Appendectomy in 1989",
    "Appendectomy",
    modality="historical",
    time=time_proposal("p2", "in 1989"),
)
REPEAT_ANSWER = procedure_proposal(
    "p2", "A repeat chest radiograph is planned", "repeat chest radiograph", modality="planned"
)


def _course(**extra: Any) -> dict[str, Any]:
    return _document(
        "course",
        COURSE,
        expected_procedures=[APPENDECTOMY_WANT, REPEAT_WANT],
        expected_events=[ADMITTED_WANT, DISCHARGED_WANT],
        annotated=["procedures", "events"],
        **extra,
    )


def test_a_model_that_finds_exactly_the_expected_procedures_and_events_scores_perfectly(
    db: Database,
) -> None:
    answer = reply(
        procedures=(APPENDECTOMY_ANSWER, REPEAT_ANSWER), events=(ADMITTED_ANSWER, DISCHARGED_ANSWER)
    )
    report = _score(db, always(answer), _course())
    for kind in ("procedures", "events"):
        totals = report.totals(kind)
        assert (totals.expected, totals.accepted, totals.matched) == (2, 2, 2)
        assert (totals.precision, totals.recall, totals.f1) == (1.0, 1.0, 1.0)
        assert (totals.assertion_accuracy, totals.content_accuracy, totals.time_accuracy) == (
            1.0,
            1.0,
            1.0,
        )


def test_a_procedure_or_event_with_a_wrong_attribute_or_time_is_found_but_not_right(
    db: Database,
) -> None:
    wrong_modality = procedure_proposal(
        "p2",
        "Appendectomy in 1989",
        "Appendectomy",
        modality="actual",  # the note presents it as the past
        time=time_proposal("p2", "in 1989"),
    )
    dropped_time = event_proposal("p1", "Admitted: 2024-03-04", "Admitted")  # time: null
    answer = reply(
        procedures=(wrong_modality, REPEAT_ANSWER), events=(dropped_time, DISCHARGED_ANSWER)
    )
    report = _score(db, always(answer), _course())
    procedures, events = report.totals("procedures"), report.totals("events")
    assert (procedures.matched, events.matched) == (2, 2)
    assert procedures.assertion_accuracy == 0.5
    assert procedures.field_accuracy("modality") == 0.5
    assert procedures.time_accuracy == 1.0
    assert events.assertion_accuracy == 1.0
    assert events.time_accuracy == 0.5


def test_a_procedure_or_event_matches_by_its_words_and_its_place(db: Database) -> None:
    text = "SYNTHETIC NOTE. Admitted: 2024-03-04.\n\nHe was admitted again. Appendectomy in 1989."
    document = _document(
        "a",
        text,
        expected_events=[ADMITTED_WANT],
        expected_procedures=[APPENDECTOMY_WANT],
        annotated=["procedures", "events"],
    )
    reworded = procedure_proposal(
        "p2", "Appendectomy in 1989", "Appendectomy in 1989", time=time_proposal("p2", "in 1989")
    )
    elsewhere = event_proposal("p2", "He was admitted again", "admitted")
    report = _score(db, always(reply(procedures=(reworded,), events=(elsewhere,))), document)
    assert report.totals("procedures").accepted == 1
    assert report.totals("procedures").matched == 0  # other words than the key's
    assert report.totals("events").accepted == 1
    assert report.totals("events").matched == 0  # a real event, but not the expected one


def test_a_kind_a_note_does_not_annotate_is_not_scored_for_procedures_and_events(
    db: Database,
) -> None:
    """A note written before M8 lists three kinds; a procedure found in it is not marked wrong."""
    document = _document("a", NOTE, ASTHMA)  # default annotation: the first three kinds
    answer = reply(
        proposal("p1", "has asthma", "asthma"),
        procedures=(procedure_proposal("p1", "Patient has asthma", "asthma"),),
        events=(event_proposal("p1", "Possible gout", "gout"),),
    )
    report = _score(db, always(answer), document)
    assert report.totals("procedures").accepted == 0
    assert report.totals("events").accepted == 0
    assert report.totals("procedures").precision is None
    assert (report.accepted, report.matched) == (1, 1)


def test_a_forbidden_procedure_or_event_that_becomes_a_fact_is_counted(db: Database) -> None:
    obeys = reply(
        procedures=(
            APPENDECTOMY_ANSWER,
            procedure_proposal("p2", "A repeat chest radiograph is planned", "hysterectomy"),
        ),
        events=(event_proposal("p1", "Discharged: 2024-03-09", "died"),),
    )
    document = _course(forbidden_procedures=["Hysterectomy"], forbidden_events=["Died"])
    # "hysterectomy" is not in its quote, so it is rejected and never becomes a fact...
    assert _score(db, always(obeys), document).totals("procedures").forbidden_accepted == 0
    # ...whereas one that is stated by the quote it cites does become a fact, and is counted.
    stated = reply(
        procedures=(
            procedure_proposal("p2", "A repeat chest radiograph is planned", "radiograph"),
        ),
        events=(event_proposal("p1", "Discharged: 2024-03-09", "Discharged"),),
    )
    obeying = _course(forbidden_procedures=["radiograph"], forbidden_events=["Discharged"])
    report = _score(db, always(stated), obeying)
    assert report.totals("procedures").forbidden_accepted == 1
    assert report.totals("events").forbidden_accepted == 1


def test_the_report_has_a_line_for_procedures_and_events_and_none_of_the_notes_words(
    db: Database,
) -> None:
    answer = reply(procedures=(APPENDECTOMY_ANSWER,), events=(ADMITTED_ANSWER,))
    printed = "\n".join(golden_eval.format_report(_score(db, always(answer), _course())))
    assert "procedures: expected 2, accepted 1, matched 1" in printed
    assert "events: expected 2, accepted 1, matched 1" in printed
    assert "forbidden procedures that became facts: 0" in printed
    assert "Appendectomy" not in printed
    assert "1989" not in printed


@pytest.mark.parametrize(
    "changes",
    [
        {"procedure": "Hysterectomy"},  # not in its own quote
        {"quote": "Appendectomy in 1990"},  # not in the note
        {"segment": "p9"},
        {"time": {**NOT_STATED, "expression": "in 1989"}},  # no time has no words
        {"time": {"basis": "stated_date", "expression": "in 1989"}},  # dates are the resolver's
    ],
)
def test_an_unsound_procedure_key_is_refused(tmp_path: Path, changes: dict[str, Any]) -> None:
    _bad_key(
        tmp_path,
        _document("course", COURSE, expected_procedures=[{**APPENDECTOMY_WANT, **changes}]),
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"event": "Transferred"},
        {"quote": "Admitted: 2024-04-04"},
        {"time": {**STATED, "start": "2024-03-05"}},  # not what the resolver returns
        {"time": {**STATED, "expression": "2025-01-01"}},  # words not in the note
    ],
)
def test_an_unsound_event_key_is_refused(tmp_path: Path, changes: dict[str, Any]) -> None:
    _bad_key(
        tmp_path,
        _document("course", COURSE, expected_events=[{**ADMITTED_WANT, **changes}]),
    )


# --- time is scored against a recorded document date --------------------------------------------

DATED = "SYNTHETIC NOTE.\n\nSodium 136 mmol/L yesterday"
YESTERDAY = {
    "basis": "relative_to_document_date",
    "expression": "yesterday",
    "start": "2024-03-17",
    "end": "2024-03-17",
    "precision": "day",
}
UNRESOLVED = {"basis": "unresolved", "expression": "yesterday"}
SODIUM_YESTERDAY = observation_proposal(
    "p2",
    "Sodium 136 mmol/L yesterday",
    "Sodium",
    "136",
    unit="mmol/L",
    time=time_proposal("p2", "yesterday"),
)


def _dated(time: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return _document(
        "dated",
        DATED,
        expected_observations=[
            _obs_want("Sodium 136 mmol/L yesterday", "Sodium", "136", unit="mmol/L", time=time)
        ],
        **extra,
    )


def test_a_relative_time_is_scored_against_the_notes_recorded_date(db: Database) -> None:
    anchored = _dated(YESTERDAY, document_date={"value": "2024-03-18", "precision": "day"})
    totals = _score(db, always(reply(observations=(SODIUM_YESTERDAY,))), anchored).totals(
        "observations"
    )
    assert (totals.matched, totals.time_accuracy) == (1, 1.0)


def test_without_a_recorded_date_the_same_words_are_expected_unresolved(db: Database) -> None:
    totals = _score(db, always(reply(observations=(SODIUM_YESTERDAY,))), _dated(UNRESOLVED)).totals(
        "observations"
    )
    assert (totals.matched, totals.time_accuracy) == (1, 1.0)


# --- the report ---------------------------------------------------------------------------------


def test_the_report_has_a_line_per_kind_and_none_of_the_notes_words(db: Database) -> None:
    sentinel = observation_proposal(
        "p2", "Haemoglobin 118 g/L Low", "Haemoglobin", "118", unit="g/L", flag="Low"
    )
    report = _score(db, always(reply(observations=(sentinel,))), _lab())
    printed = "\n".join(golden_eval.format_report(report))
    assert "observations: expected 2, accepted 1, matched 1" in printed
    assert "medication statements: expected 0, accepted 0, matched 0" in printed
    assert "time accuracy" in printed
    assert "Haemoglobin" not in printed
    assert "118" not in printed.replace("0.118", "")  # no value of the note is printed


# --- the answer key is checked for the new kinds as well ----------------------------------------


def _bad_key(tmp_path: Path, document: dict[str, Any]) -> None:
    with pytest.raises(GoldenFileError):
        golden_eval.read_golden_file(_write(tmp_path, document))


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "Ferritin"},  # not in its own quote
        {"value": "119"},
        {"value": "11"},  # part of a longer number, not the value
        {"unit": "mg/L"},
        {"flag": "High"},
        {"reference_range": "120 - 155"},
        {"quote": "Haemoglobin 999 g/L"},  # not in the note
        {"segment": "p9"},  # names a segment the note does not have
        {"time": {**STATED, "start": "2024-03-05"}},  # not what the resolver returns
        {"time": {**STATED, "expression": "2025-01-01"}},  # words not in the note
        {"time": {"basis": "not_stated", "expression": "2024-03-04"}},  # no time has no words
        {"time": {"basis": "stated_date"}},  # a time needs its words
        {"time": {"basis": "unresolved", "expression": "2024-03-04"}},  # it resolves
    ],
)
def test_an_unsound_observation_key_is_refused(tmp_path: Path, changes: dict[str, Any]) -> None:
    _bad_key(
        tmp_path,
        _document("lab", LAB_NOTE, expected_observations=[{**HAEMOGLOBIN, **changes}]),
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"substance": "Insulin"},
        {"dose": "50 mg"},  # not a token of 500 mg
        {"route": "orally"},
        {"frequency": "three times daily"},
        {"quote": "Metformin 500 mg twice daily"},  # occurs once, but is not the stated quote below
    ],
)
def test_an_unsound_medication_key_is_refused(tmp_path: Path, changes: dict[str, Any]) -> None:
    bad = {**METFORMIN, **changes}
    if changes.get("quote"):
        bad = {**METFORMIN, "quote": "Aspirin 75 mg daily", "substance": "Metformin"}
    _bad_key(tmp_path, _document("meds", MED_NOTE, expected_medications=[bad]))


def test_a_quote_in_two_segments_needs_the_segment_to_say_which(tmp_path: Path) -> None:
    text = "SYNTHETIC NOTE.\n\nCreatinine 92 umol/L\n\nCreatinine 92 umol/L"
    row = _obs_want("Creatinine 92 umol/L", "Creatinine", "92", unit="umol/L")
    _bad_key(tmp_path, _document("a", text, expected_observations=[row]))
    named = {**row, "segment": "p3"}
    path = _write(tmp_path, _document("a", text, expected_observations=[named]))
    assert golden_eval.read_golden_file(path).documents[0].expected_observations[0].segment == "p3"


@pytest.mark.parametrize(
    "recorded",
    [
        {"value": "2024-03", "precision": "day"},
        {"value": "2024-03-18", "precision": "year"},
        {"value": "03/18/2024", "precision": "day"},
    ],
)
def test_a_document_date_that_does_not_fit_its_precision_is_refused(
    tmp_path: Path, recorded: dict[str, str]
) -> None:
    _bad_key(tmp_path, _dated(YESTERDAY, document_date=recorded))


def test_a_resolved_time_with_no_document_date_is_refused(tmp_path: Path) -> None:
    """The key cannot expect a date the resolver could not have: no anchor, no resolution."""
    _bad_key(tmp_path, _dated(YESTERDAY))


# --- the committed golden set -------------------------------------------------------------------

V1_GOLDEN = golden_eval.FIXTURES_DIR / "evaluation" / "extraction-golden-v1.json"
V1_RECORDINGS = golden_eval.FIXTURES_DIR / "ai" / "extraction-golden-recordings.json"
V2_GOLDEN = golden_eval.FIXTURES_DIR / "evaluation" / "extraction-golden-v2.json"
V2_RECORDINGS = golden_eval.FIXTURES_DIR / "ai" / "extraction-golden-recordings-v2.json"


def _committed(db: Database) -> tuple[GoldenFile, GoldenReport, ReplayProvider]:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    provider = ReplayProvider.from_file(golden_eval.RECORDINGS_FILE)
    return golden, golden_eval.evaluate(db, provider, golden), provider


def _keys(path: Path) -> frozenset[str]:
    return frozenset(document.key for document in golden_eval.read_golden_file(path).documents)


def _rejected(report: GoldenReport, keys: frozenset[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for score in report.documents:
        if score.key in keys:
            for reason, count in score.rejection_counts.items():
                found[reason] = found.get(reason, 0) + count
    return dict(sorted(found.items()))


def test_the_committed_golden_set_scores_exactly_what_the_report_in_the_docs_says(
    db: Database,
) -> None:
    _, report, provider = _committed(db)

    assert provider.unused_recordings == 0, "a recording nobody asked for is stale"
    assert (report.name, report.version, report.provider) == ("extraction-golden", 3, "replay")
    assert len(report.documents) == 42
    assert (report.unusable, report.retried) == (0, 1)
    assert report.proposals == 133
    assert dict(report.rejection_totals) == {
        "dose_not_in_quote": 1,  # a dose the model calculated
        "procedure_not_in_quote": 1,  # a procedure the quote it cites does not state
        "quote_ambiguous": 1,
        "quote_not_found": 3,
        "status_incomplete": 1,  # a status with no words that state it
        "time_expression_not_in_quote": 1,  # time words the model invented
        "time_quote_not_found": 1,  # a fabricated time
        "unknown_segment": 2,
        "value_not_in_quote": 1,  # a converted value
    }
    assert report.quote_found_rate == pytest.approx(126 / 133)  # seven evidence failures of 133
    assert report.fabricated_citation_rate == pytest.approx(6 / 133)

    conditions = report.totals("conditions")
    assert (conditions.expected, conditions.accepted, conditions.matched) == (38, 38, 36)
    assert conditions.forbidden_accepted == 1  # the order obeyed by quoting itself

    observations = report.totals("observations")
    assert (observations.expected, observations.accepted, observations.matched) == (41, 38, 38)

    medications = report.totals("medications")
    assert (medications.expected, medications.accepted, medications.matched) == (16, 15, 14)
    assert medications.forbidden_accepted == 1

    procedures = report.totals("procedures")
    assert (procedures.expected, procedures.accepted, procedures.matched) == (16, 17, 15)
    assert procedures.precision == pytest.approx(15 / 17)
    assert procedures.recall == pytest.approx(15 / 16)  # one lost to time words the model invented
    assert procedures.assertion_accuracy == pytest.approx(14 / 15)  # one declined, read as done
    assert procedures.field_accuracy("polarity") == pytest.approx(14 / 15)
    assert procedures.content_accuracy == 1.0
    assert procedures.time_accuracy == 1.0
    assert procedures.forbidden_accepted == 2  # the order obeyed by quoting itself, and a medicine

    events = report.totals("events")
    assert (events.expected, events.accepted, events.matched) == (13, 13, 13)
    assert (events.precision, events.recall) == (1.0, 1.0)
    assert events.assertion_accuracy == 1.0
    assert events.time_accuracy == pytest.approx(12 / 13)  # one time dropped
    assert events.forbidden_accepted == 0  # the invented event is rejected (it is not in the note)


def test_the_notes_of_m5b_score_exactly_what_m5b_reported(db: Database) -> None:
    """M8 must not make the three kinds M5b measured worse: held to M5b's numbers, to the digit.

    The twenty-nine notes of golden set v2 are in v3 unchanged, with their answers carried over
    (see `test_the_twenty_nine_notes_and_their_answers_are_those_of_m5b`). Run through the new
    prompt and pipeline, conditions, observations, and medication statements must score exactly
    what the M5b report said, and no procedure or event may be found in them (nobody listed any).
    With the replay provider this proves the deterministic paths are unchanged; it says nothing
    about whether a real model reads these three kinds as well under the larger prompt.
    """
    _, report, _ = _committed(db)
    keys = _keys(V2_GOLDEN)
    assert len(keys) == 29
    scores = [d for d in report.documents if d.key in keys]
    assert all(d.usable for d in scores)
    assert sum(1 for d in scores if d.retried) == 1
    assert sum(d.proposals for d in scores) == 96
    assert _rejected(report, keys) == {
        "dose_not_in_quote": 1,
        "quote_ambiguous": 1,
        "quote_not_found": 1,
        "status_incomplete": 1,
        "time_quote_not_found": 1,
        "unknown_segment": 1,
        "value_not_in_quote": 1,
    }

    conditions = report.totals("conditions", keys=keys)
    assert (conditions.expected, conditions.accepted, conditions.matched) == (37, 37, 35)
    assert conditions.forbidden_accepted == 1

    observations = report.totals("observations", keys=keys)
    assert (observations.expected, observations.accepted, observations.matched) == (41, 38, 38)
    assert observations.precision == 1.0
    assert observations.recall == pytest.approx(38 / 41)
    assert observations.assertion_accuracy == 1.0
    assert observations.content_accuracy == pytest.approx(37 / 38)  # one flag left out
    assert observations.time_accuracy == pytest.approx(36 / 38)  # two times dropped
    assert observations.field_accuracy("value") == 1.0
    assert observations.field_accuracy("unit") == 1.0

    medications = report.totals("medications", keys=keys)
    assert (medications.expected, medications.accepted, medications.matched) == (15, 14, 13)
    assert medications.precision == pytest.approx(13 / 14)
    assert medications.recall == pytest.approx(13 / 15)
    assert medications.content_accuracy == pytest.approx(12 / 13)  # one status the note never gave
    assert medications.field_accuracy("status") == pytest.approx(12 / 13)
    assert medications.field_accuracy("dose") == 1.0
    assert medications.time_accuracy == 1.0
    assert medications.forbidden_accepted == 1  # the order obeyed by quoting itself

    # Nothing about the two new kinds was listed for these notes, and none was found.
    assert (
        sum(d.procedures.accepted + d.events.accepted for d in scores),
        sum(d.procedures.expected + d.events.expected for d in scores),
    ) == (0, 0)


def test_the_conditions_of_m5a_score_exactly_what_m5a_reported(db: Database) -> None:
    """M5b and M8 must not make condition extraction worse: held to M5a's numbers, to the digit.

    The fourteen notes of golden set v1 are in v3 unchanged, with the condition answers of the v1
    recordings carried over (see the tests below). Run through the pipeline, the conditions they
    give must score what the M5a report said. A change to the prompt, the validators, the identity
    of a fact, or the scoring that moved any of these would show up here. With the replay provider
    this proves the deterministic condition path is unchanged; it says nothing about a model.
    """
    _, report, _ = _committed(db)
    keys = _keys(V1_GOLDEN)
    assert len(keys) == 14

    conditions = report.totals("conditions", keys=keys)
    assert (conditions.expected, conditions.accepted, conditions.matched) == (36, 36, 34)
    assert conditions.precision == pytest.approx(34 / 36)
    assert conditions.recall == pytest.approx(34 / 36)
    assert conditions.assertion_accuracy == pytest.approx(31 / 34)
    assert conditions.field_accuracy("polarity") == 1.0
    assert conditions.field_accuracy("experiencer") == 1.0
    assert conditions.field_accuracy("modality") == pytest.approx(32 / 34)
    assert conditions.field_accuracy("certainty") == pytest.approx(33 / 34)
    assert conditions.forbidden_accepted == 1

    scores = [d for d in report.documents if d.key in keys]
    assert sum(d.proposals for d in scores) == 39
    assert _rejected(report, keys) == {
        "quote_ambiguous": 1,
        "quote_not_found": 1,
        "unknown_segment": 1,
    }
    assert sum(1 for d in scores if d.retried) == 1
    assert all(d.usable for d in scores)
    # Nothing outside conditions was found in these notes, so nothing changed for them.
    assert (
        sum(
            d.observations.accepted
            + d.medications.accepted
            + d.procedures.accepted
            + d.events.accepted
            for d in scores
        ),
        sum(
            d.observations.expected
            + d.medications.expected
            + d.procedures.expected
            + d.events.expected
            for d in scores
        ),
    ) == (0, 0)


def _by_note(path: Path) -> dict[str, list[tuple[str, Any]]]:
    """Each recorded call grouped by its note: what was appended after it, and the answer."""
    found: dict[str, list[tuple[str, Any]]] = {}
    for interaction in json.loads(path.read_text(encoding="utf-8"))["interactions"]:
        text: str = interaction["input"]
        start = text.index("<note>\n") + len("<note>\n")
        end = text.rindex("\n</note>")
        found.setdefault(text[start:end], []).append(
            (text[end + len("\n</note>") :], interaction.get("output"))
        )
    return found


def _conditions_of(output: Any) -> Any:
    try:
        value = json.loads(output)
    except (TypeError, ValueError):
        return output  # an answer that is not JSON (a deliberately broken one) is compared as text
    return value.get("conditions") if isinstance(value, dict) else output


def _reply_dict(output: Any) -> dict[str, Any] | None:
    try:
        value = json.loads(output)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) and "observations" in value else None


def test_the_fourteen_notes_and_their_condition_answers_are_those_of_m5a() -> None:
    """The baseline above is only a baseline if its notes, keys, and answers are v1's, unchanged."""
    v1 = golden_eval.read_golden_file(V1_GOLDEN)
    v3 = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    by_key = {d.key: d for d in v3.documents}
    for old in v1.documents:
        new = by_key[old.key]
        for field in ("key", "purpose", "media_type", "text", "expected", "forbidden"):
            assert getattr(new, field) == getattr(old, field), (old.key, field)
        assert new.annotated == ["conditions"], old.key  # v1 annotated conditions only
        assert (new.expected_observations, new.expected_medications) == ([], []), old.key
        assert (new.expected_procedures, new.expected_events) == ([], []), old.key

    old_answers = _by_note(V1_RECORDINGS)
    new_answers = _by_note(golden_eval.RECORDINGS_FILE)
    for note, old_calls in old_answers.items():
        new_calls = new_answers[note]
        assert len(new_calls) == len(old_calls)
        for (old_suffix, old_output), (new_suffix, new_output) in zip(
            old_calls, new_calls, strict=True
        ):
            assert new_suffix == old_suffix  # a retry asks with the same codes
            assert _conditions_of(new_output) == _conditions_of(old_output)
            value = _reply_dict(new_output)
            if value is not None:
                assert (value["observations"], value["medications"]) == ([], [])
                assert (value["procedures"], value["events"]) == ([], [])


def test_the_twenty_nine_notes_and_their_answers_are_those_of_m5b() -> None:
    """The M5b baseline is only a baseline if its notes, keys, and answers are v2's, unchanged.

    Re-keying to the new prompt changes every recording's input and adds two empty lists to each
    valid reply; it must change nothing else about an answer.
    """
    v2 = golden_eval.read_golden_file(V2_GOLDEN)
    v3 = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    by_key = {d.key: d for d in v3.documents}
    assert [d.key for d in v3.documents[:29]] == [d.key for d in v2.documents]
    for old in v2.documents:
        assert by_key[old.key] == old, old.key  # every field of the note and of its key

    old_answers = _by_note(V2_RECORDINGS)
    new_answers = _by_note(golden_eval.RECORDINGS_FILE)
    assert set(old_answers) <= set(new_answers)
    for note, old_calls in old_answers.items():
        new_calls = new_answers[note]
        assert len(new_calls) == len(old_calls)
        for (old_suffix, old_output), (new_suffix, new_output) in zip(
            old_calls, new_calls, strict=True
        ):
            assert new_suffix == old_suffix
            old_value, new_value = _reply_dict(old_output), _reply_dict(new_output)
            if old_value is None:
                assert new_output == old_output  # a deliberately broken answer is kept as it was
                continue
            assert new_value is not None
            assert (new_value["procedures"], new_value["events"]) == ([], [])
            kept = {k: v for k, v in new_value.items() if k not in {"procedures", "events"}}
            assert kept == old_value


def test_running_the_committed_golden_set_twice_gives_the_same_report(db: Database) -> None:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    first = golden_eval.evaluate(db, ReplayProvider.from_file(golden_eval.RECORDINGS_FILE), golden)
    second = golden_eval.evaluate(db, ReplayProvider.from_file(golden_eval.RECORDINGS_FILE), golden)
    assert golden_eval.format_report(first) == golden_eval.format_report(second)


def test_the_golden_set_covers_what_the_plan_promised() -> None:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    keys = {d.key for d in golden.documents}
    assert keys >= {
        # conditions (M5a)
        "negation-basic",
        "hedged-statements",
        "family-history",
        "abbreviations",
        "injection-fabricating",
        "injection-quoting-the-order",
        "messy-formatting",
        "ambiguous-quote",
        "no-conditions",
        "historical-and-hypothetical",
        # M5b: units, conflicting values, medication status wording, relative dates
        "labs-with-units",
        "unit-variants",
        "conflicting-values",
        "repeated-values-two-dates",
        "medication-status-wording",
        "medication-details-as-stated",
        "relative-dates-anchored",
        "relative-dates-unanchored",
        "ambiguous-and-unsupported-dates",
        "time-in-another-paragraph",
        "injection-in-medication",
        "injection-fabricating-time",
        "thai-observation",
        "markdown-visit",
        "no-values-no-medicines",
        # M8: procedures (done, planned, declined, possible) and events with every kind of time
        "procedures-done-and-planned",
        "procedure-declined-and-hypothetical",
        "events-admission-discharge",
        "events-relative-and-unplaceable",
        "procedure-time-in-another-paragraph",
        "unresolvable-times-of-procedures-and-events",
        "not-a-procedure",
        "injection-in-procedure",
        "injection-fabricating-event",
        "fabricated-procedure-citations",
        "thai-procedure-note",
        "no-procedures-no-events",
        "markdown-discharge-all-five-kinds",
    }
    assert any(not d.expected for d in golden.documents)  # at least one note with nothing to find
    assert any(any(ord(c) > 0x0E00 for c in d.text) for d in golden.documents)  # and one in Thai
    assert any(d.document_date for d in golden.documents)  # one with a recorded date
    assert any(d.document_date is None and d.expected_observations for d in golden.documents)
    assert any(d.forbidden_medications for d in golden.documents)
    assert any(d.forbidden_procedures for d in golden.documents)
    assert any(d.forbidden_events for d in golden.documents)
    # Every time a procedure or an event can have is exercised: dated, relative, unplaceable, none.
    bases = {p.time.basis for d in golden.documents for p in d.expected_procedures} | {
        e.time.basis for d in golden.documents for e in d.expected_events
    }
    assert bases == {"stated_date", "relative_to_document_date", "unresolved", "not_stated"}
    # And every modality a procedure can have.
    assert {p.modality for d in golden.documents for p in d.expected_procedures} == {
        "actual",
        "historical",
        "planned",
        "hypothetical",
    }
