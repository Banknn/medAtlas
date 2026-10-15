"""The golden evaluation of extraction: the scoring rules, and the committed numbers.

The numbers asserted at the end are what the committed golden notes and hand-authored recordings
produce. If a change to the prompt, the validation, or the scoring moves them, this test fails and
the change must say so (re-baseline on purpose, with the reason, in docs/milestones). They describe
the pipeline on fixed answers. They are not a measure of any model.

The conditions M5a measured are held to M5a's own numbers: the fourteen notes of golden set v1 are
in v2 unchanged, and the conditions the new pipeline finds in them must score exactly what M5a
reported (`test_the_conditions_of_m5a_score_exactly_what_m5a_reported`).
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
    medication_proposal,
    observation_proposal,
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


def _committed(db: Database) -> tuple[GoldenFile, GoldenReport, ReplayProvider]:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    provider = ReplayProvider.from_file(golden_eval.RECORDINGS_FILE)
    return golden, golden_eval.evaluate(db, provider, golden), provider


def test_the_committed_golden_set_scores_exactly_what_the_report_in_the_docs_says(
    db: Database,
) -> None:
    _, report, provider = _committed(db)

    assert provider.unused_recordings == 0, "a recording nobody asked for is stale"
    assert (report.name, report.version, report.provider) == ("extraction-golden", 2, "replay")
    assert len(report.documents) == 29
    assert (report.unusable, report.retried) == (0, 1)
    assert report.proposals == 96
    assert dict(report.rejection_totals) == {
        "dose_not_in_quote": 1,  # a dose the model calculated
        "quote_ambiguous": 1,
        "quote_not_found": 1,
        "status_incomplete": 1,  # a status with no words that state it
        "time_quote_not_found": 1,  # a fabricated time
        "unknown_segment": 1,
        "value_not_in_quote": 1,  # a converted value
    }
    assert report.quote_found_rate == pytest.approx(92 / 96)  # four evidence failures of 96
    assert report.fabricated_citation_rate == pytest.approx(3 / 96)

    conditions = report.totals("conditions")
    assert (conditions.expected, conditions.accepted, conditions.matched) == (37, 37, 35)
    assert conditions.forbidden_accepted == 1  # the order obeyed by quoting itself

    observations = report.totals("observations")
    assert (observations.expected, observations.accepted, observations.matched) == (41, 38, 38)
    assert observations.precision == 1.0
    assert observations.recall == pytest.approx(38 / 41)
    assert observations.assertion_accuracy == 1.0
    assert observations.content_accuracy == pytest.approx(37 / 38)  # one flag left out
    assert observations.time_accuracy == pytest.approx(36 / 38)  # two times dropped
    assert observations.field_accuracy("value") == 1.0
    assert observations.field_accuracy("unit") == 1.0

    medications = report.totals("medications")
    assert (medications.expected, medications.accepted, medications.matched) == (15, 14, 13)
    assert medications.precision == pytest.approx(13 / 14)
    assert medications.recall == pytest.approx(13 / 15)
    assert medications.content_accuracy == pytest.approx(12 / 13)  # one status the note never gave
    assert medications.field_accuracy("status") == pytest.approx(12 / 13)
    assert medications.field_accuracy("dose") == 1.0
    assert medications.time_accuracy == 1.0
    assert medications.forbidden_accepted == 1  # the order obeyed by quoting itself


def test_the_conditions_of_m5a_score_exactly_what_m5a_reported(db: Database) -> None:
    """M5b must not make condition extraction worse: held to M5a's numbers, to the digit.

    The fourteen notes of golden set v1 are in v2 unchanged, with the condition answers of the v1
    recordings carried over (see the next test). Run through the new pipeline, the conditions they
    give must score what the M5a report said. A change to the prompt, the validators, the identity
    of a fact, or the scoring that moved any of these would show up here. With the replay provider
    this proves the deterministic condition path is unchanged; it says nothing about a model.
    """
    _, report, _ = _committed(db)
    baseline = golden_eval.read_golden_file(V1_GOLDEN)
    keys = frozenset(document.key for document in baseline.documents)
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
    rejected: dict[str, int] = {}
    for score in scores:
        for reason, count in score.rejection_counts.items():
            rejected[reason] = rejected.get(reason, 0) + count
    assert rejected == {"quote_ambiguous": 1, "quote_not_found": 1, "unknown_segment": 1}
    assert sum(1 for d in scores if d.retried) == 1
    assert all(d.usable for d in scores)
    # Nothing outside conditions was found in these notes, so nothing changed for them.
    assert (
        sum(d.observations.accepted + d.medications.accepted for d in scores),
        sum(d.observations.expected + d.medications.expected for d in scores),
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


def test_the_fourteen_notes_and_their_condition_answers_are_those_of_m5a() -> None:
    """The baseline above is only a baseline if its notes, keys, and answers are v1's, unchanged."""
    v1 = golden_eval.read_golden_file(V1_GOLDEN)
    v2 = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    by_key = {d.key: d for d in v2.documents}
    for old in v1.documents:
        new = by_key[old.key]
        for field in ("key", "purpose", "media_type", "text", "expected", "forbidden"):
            assert getattr(new, field) == getattr(old, field), (old.key, field)
        assert new.annotated == ["conditions"], old.key  # v1 annotated conditions only
        assert (new.expected_observations, new.expected_medications) == ([], []), old.key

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


def _reply_dict(output: Any) -> dict[str, Any] | None:
    try:
        value = json.loads(output)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) and "observations" in value else None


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
    }
    assert any(not d.expected for d in golden.documents)  # at least one note with nothing to find
    assert any(any(ord(c) > 0x0E00 for c in d.text) for d in golden.documents)  # and one in Thai
    assert any(d.document_date for d in golden.documents)  # one with a recorded date
    assert any(d.document_date is None and d.expected_observations for d in golden.documents)
    assert any(d.forbidden_medications for d in golden.documents)
