"""The golden evaluation of extraction: the scoring rules, and the committed numbers.

The numbers asserted at the end are what the committed golden notes and hand-authored recordings
produce. If a change to the prompt, the validation, or the scoring moves them, this test fails and
the change must say so (re-baseline on purpose, with the reason, in docs/milestones). They describe
the pipeline on fixed answers. They are not a measure of any model.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from medatlas.ai.client.replay_provider import ReplayProvider
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenFile, GoldenFileError, GoldenReport
from medatlas.platform.db import Database
from tests.extraction_support import ScriptedModel, always, proposal, reply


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


# --- the committed golden set -------------------------------------------------------------------


def test_the_committed_golden_set_scores_exactly_what_the_report_in_the_docs_says(
    db: Database,
) -> None:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    provider = ReplayProvider.from_file(golden_eval.RECORDINGS_FILE)

    report = golden_eval.evaluate(db, provider, golden)

    assert provider.unused_recordings == 0, "a recording nobody asked for is stale"
    assert (report.name, report.version, report.provider) == ("extraction-golden", 1, "replay")
    assert len(report.documents) == 14
    assert (report.unusable, report.retried) == (0, 1)
    assert (report.expected, report.accepted, report.matched) == (36, 36, 34)
    assert report.proposals == 39
    assert dict(report.rejection_totals) == {
        "quote_ambiguous": 1,
        "quote_not_found": 1,
        "unknown_segment": 1,
    }
    assert report.forbidden_accepted == 1  # the order that was obeyed by quoting itself
    assert report.precision == pytest.approx(34 / 36)
    assert report.recall == pytest.approx(34 / 36)
    assert report.assertion_accuracy == pytest.approx(31 / 34)
    assert report.attribute_accuracy("polarity") == 1.0
    assert report.attribute_accuracy("experiencer") == 1.0
    assert report.attribute_accuracy("modality") == pytest.approx(32 / 34)
    assert report.attribute_accuracy("certainty") == pytest.approx(33 / 34)
    assert report.quote_found_rate == pytest.approx(36 / 39)
    assert report.fabricated_citation_rate == pytest.approx(2 / 39)


def test_running_the_committed_golden_set_twice_gives_the_same_report(db: Database) -> None:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    first = golden_eval.evaluate(db, ReplayProvider.from_file(golden_eval.RECORDINGS_FILE), golden)
    second = golden_eval.evaluate(db, ReplayProvider.from_file(golden_eval.RECORDINGS_FILE), golden)
    assert golden_eval.format_report(first) == golden_eval.format_report(second)


def test_the_golden_set_covers_what_the_plan_promised() -> None:
    golden = golden_eval.read_golden_file(golden_eval.GOLDEN_FILE)
    keys = {d.key for d in golden.documents}
    assert keys >= {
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
    }
    assert any(not d.expected for d in golden.documents)  # at least one note with nothing to find
    assert any(any(ord(c) > 0x0E00 for c in d.text) for d in golden.documents)  # and one in Thai
