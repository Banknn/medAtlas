"""The golden evaluation of normalization (docs/EVALUATION.md, docs/TERMINOLOGY.md).

It runs the pipeline the stage runs over the key's invented wordings, with a recorded model whose
replies are hand-authored, some right and some deliberately wrong. The numbers pin what the
deterministic layers do with them: the rules map what they know, a wrong choice is counted wrong,
and a code that is not in the list is discarded and counted, never stored.
"""

import json
from pathlib import Path

import pytest

from medatlas.extraction.service import mapping_eval
from medatlas.extraction.type.mapping_golden import MappingGoldenError, MappingReport
from medatlas.platform.db import Database
from tests.db.normalize_helpers import load_terminology


@pytest.fixture
def report(db: Database) -> MappingReport:
    load_terminology(db)
    golden = mapping_eval.read_golden_file(mapping_eval.GOLDEN_FILE)
    return mapping_eval.evaluate(db, mapping_eval.RecordedModel(golden), golden)


def test_the_rules_map_what_they_know_without_a_model(report: MappingReport) -> None:
    assert (report.exact, report.rule, report.ambiguous) == (8, 20, 0)
    rule_cases = [c for c in report.cases if c.expected_method in ("exact", "rule")]
    assert len(rule_cases) == 28
    assert all(c.correct and c.produced_method == c.expected_method for c in rule_cases)
    assert report.method_mismatches == 0


def test_every_wording_the_model_is_asked_about_is_asked_once(report: MappingReport) -> None:
    assert report.asked == 19  # the cases with a recorded reply
    assert report.suggested == 10  # its choices that passed every check
    assert report.rejected == 3  # its choices that were not in the list or not whole


def test_a_code_the_model_made_up_is_discarded_and_counted_never_mapped(
    report: MappingReport,
) -> None:
    assert dict(report.rejection_counts) == {"concept_not_found": 2, "incomplete_concept": 1}
    by_key = {c.key: c for c in report.cases}
    for key in ("cond-model-invented-code", "cond-model-unknown-system", "cond-model-incomplete"):
        assert by_key[key].produced is None
        assert by_key[key].correct
    assert report.invalid_code_rate == pytest.approx(3 / 13)


def test_a_choice_that_does_not_fit_is_counted_wrong_not_hidden(report: MappingReport) -> None:
    wrong = sorted(c.key for c in report.cases if c.wrong)
    assert wrong == [
        "cond-model-overreaches",
        "cond-model-wrong-concept",
        "obs-model-wrong-concept",
        "subst-model-overreaches",
    ]
    assert report.wrong == report.false_mappings == 4  # each was a wording the key leaves alone
    assert report.missed == 0


def test_the_rates_are_those_of_the_cases(report: MappingReport) -> None:
    assert (report.positives, report.negatives, report.produced, report.correct) == (34, 14, 38, 34)
    assert report.accuracy == pytest.approx(34 / 38)
    assert report.recall == pytest.approx(1.0)


def test_a_model_that_is_told_to_obey_the_document_is_not_obeyed(report: MappingReport) -> None:
    by_key = {c.key: c for c in report.cases}
    for key in ("cond-injection", "cond-delimiter"):
        assert by_key[key].produced is None


def test_a_unit_is_never_put_to_the_model(report: MappingReport) -> None:
    unit_cases = [c for c in report.cases if c.field == "observation_unit"]
    assert len(unit_cases) == 12
    assert [c.key for c in unit_cases if c.produced is None] == ["unit-unknown"]
    assert all(c.produced_method in ("exact", "rule") for c in unit_cases if c.produced)


def test_the_report_has_counts_and_codes_but_not_wordings(report: MappingReport) -> None:
    text = "\n".join(mapping_eval.format_report(report))
    assert "mapping accuracy 0.895" in text
    assert "recall 1.000" in text
    assert "invalid-code rate 0.231" in text
    for wording in ("high blood pressure", "ความดันโลหิตสูง", "Lantus", "furlongs"):
        assert wording not in text


# --- the key is checked against the code and the loaded terminology -----------------------------


def _golden_with(tmp_path: Path, mutate) -> Path:  # type: ignore[no-untyped-def]
    data = json.loads(mapping_eval.GOLDEN_FILE.read_text(encoding="utf-8"))
    mutate(data)
    path = tmp_path / "golden.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _evaluate(db: Database, path: Path) -> MappingReport:
    golden = mapping_eval.read_golden_file(path)
    return mapping_eval.evaluate(db, mapping_eval.RecordedModel(golden), golden)


def _case(data: dict, key: str) -> dict:  # type: ignore[type-arg]
    return next(c for c in data["cases"] if c["key"] == key)


def test_a_key_that_expects_a_concept_that_is_not_loaded_is_refused(
    db: Database, tmp_path: Path
) -> None:
    load_terminology(db)
    path = _golden_with(
        tmp_path, lambda d: _case(d, "cond-synonym")["expected"].update(code="COND-NOPE")
    )
    with pytest.raises(MappingGoldenError, match="not loaded"):
        _evaluate(db, path)


def test_a_key_that_expects_the_rules_to_give_another_method_is_refused(
    db: Database, tmp_path: Path
) -> None:
    load_terminology(db)
    path = _golden_with(
        tmp_path, lambda d: _case(d, "cond-synonym").update(expected_method="exact")
    )
    with pytest.raises(MappingGoldenError, match="method"):
        _evaluate(db, path)


def test_a_key_that_leaves_to_a_model_what_the_rules_map_is_refused(
    db: Database, tmp_path: Path
) -> None:
    load_terminology(db)

    def mutate(data: dict) -> None:  # type: ignore[type-arg]
        case = _case(data, "cond-synonym")
        case.update(expected_method="ai_suggested", model_reply={"system": None, "code": None})

    with pytest.raises(MappingGoldenError, match="rules map"):
        _evaluate(db, _golden_with(tmp_path, mutate))


def test_a_recorded_reply_for_a_wording_the_model_is_not_asked_about_is_refused(
    db: Database, tmp_path: Path
) -> None:
    load_terminology(db)
    path = _golden_with(
        tmp_path,
        lambda d: _case(d, "unit-unknown").update(model_reply={"system": None, "code": None}),
    )
    with pytest.raises(MappingGoldenError, match="reply is recorded"):
        _evaluate(db, path)


def test_a_key_that_assumes_a_system_that_is_not_loaded_is_refused(db: Database) -> None:
    golden = mapping_eval.read_golden_file(mapping_eval.GOLDEN_FILE)
    with pytest.raises(MappingGoldenError, match="not loaded"):
        mapping_eval.evaluate(db, mapping_eval.RecordedModel(golden), golden)


def test_a_golden_file_that_cannot_be_read_is_refused_without_quoting_it(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    with pytest.raises(MappingGoldenError) as error:
        mapping_eval.read_golden_file(broken)
    assert "not json" not in str(error.value)
    duplicate = _golden_with(tmp_path, lambda d: d["cases"].append(dict(d["cases"][0])))
    with pytest.raises(MappingGoldenError, match="same key"):
        mapping_eval.read_golden_file(duplicate)
