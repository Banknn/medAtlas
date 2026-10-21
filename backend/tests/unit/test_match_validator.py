"""Judging the matches in a model's reply (ADR-0020): a code the model made up is discarded."""

from uuid import UUID, uuid4

import pytest

from medatlas.extraction.service.normalize_validation import MatchValidator
from medatlas.extraction.type.normalization import ConceptMatches
from medatlas.terminology.type.terminology import CatalogEntry

HYPERTENSION = uuid4()
ASTHMA = uuid4()


def _entry(concept_id: UUID, code: str, display: str, system: str = "sample") -> CatalogEntry:
    return CatalogEntry(
        concept_id=concept_id, system_code=system, system_version="1", code=code, display=display
    )


CATALOG = {
    ("sample", "COND-HTN"): _entry(HYPERTENSION, "COND-HTN", "Hypertension"),
    ("sample", "COND-ASTHMA"): _entry(ASTHMA, "COND-ASTHMA", "Asthma"),
}


def _reply(*matches: dict[str, str | None]) -> ConceptMatches:
    return ConceptMatches.model_validate({"matches": list(matches)})


def _match(item: str, system: str | None, code: str | None) -> dict[str, str | None]:
    return {"item": item, "system": system, "code": code}


def _validator() -> MatchValidator:
    return MatchValidator(frozenset({"w1", "w2", "w3"}), CATALOG)


def test_a_listed_concept_is_accepted() -> None:
    validator = _validator()
    assert validator.check(_reply(_match("w1", "sample", "COND-HTN"))) == []
    assert [(a.label, a.concept_id) for a in validator.accepted] == [("w1", HYPERTENSION)]


def test_no_concept_is_an_answer_not_a_rejection() -> None:
    validator = _validator()
    assert validator.check(_reply(_match("w1", None, None))) == []
    assert validator.accepted == []
    assert validator.abstained == 1


def test_a_code_that_is_not_in_the_list_is_discarded_and_counted() -> None:
    validator = _validator()
    rejections = validator.check(_reply(_match("w1", "sample", "COND-HTN-001")))
    assert [(r.proposal_index, r.layer, r.reason_code) for r in rejections] == [
        (0, "domain", "concept_not_found")
    ]
    assert validator.accepted == []


def test_a_system_that_is_not_loaded_is_discarded() -> None:
    rejections = _validator().check(_reply(_match("w1", "elsewhere", "COND-HTN")))
    assert [r.reason_code for r in rejections] == ["concept_not_found"]


def test_a_real_looking_code_is_not_believed_because_it_looks_real() -> None:
    """The model's memory is not a source: only the loaded list is."""
    rejections = _validator().check(_reply(_match("w1", "snomed", "38341003")))
    assert [r.reason_code for r in rejections] == ["concept_not_found"]


@pytest.mark.parametrize(("system", "code"), [("sample", None), (None, "COND-HTN")])
def test_a_system_without_a_code_or_a_code_without_a_system_is_discarded(
    system: str | None, code: str | None
) -> None:
    rejections = _validator().check(_reply(_match("w1", system, code)))
    assert [r.reason_code for r in rejections] == ["incomplete_concept"]


def test_a_label_the_model_was_not_shown_is_a_fabricated_reference() -> None:
    validator = _validator()
    rejections = validator.check(_reply(_match("w9", "sample", "COND-HTN")))
    assert [(r.layer, r.reason_code) for r in rejections] == [("evidence", "unknown_item")]
    assert validator.accepted == []


def test_a_label_answered_twice_is_answered_once() -> None:
    validator = _validator()
    rejections = validator.check(
        _reply(_match("w1", "sample", "COND-HTN"), _match("w1", "sample", "COND-ASTHMA"))
    )
    assert [(r.proposal_index, r.reason_code) for r in rejections] == [(1, "duplicate_item")]
    assert [a.concept_id for a in validator.accepted] == [HYPERTENSION]


def test_one_bad_match_does_not_discard_the_good_ones() -> None:
    validator = _validator()
    rejections = validator.check(
        _reply(
            _match("w1", "sample", "COND-HTN"),
            _match("w2", "sample", "NOPE"),
            _match("w3", "sample", "COND-ASTHMA"),
        )
    )
    assert [(r.proposal_index, r.reason_code) for r in rejections] == [(1, "concept_not_found")]
    assert [a.label for a in validator.accepted] == ["w1", "w3"]


def test_a_second_check_starts_from_nothing() -> None:
    """The helper asks again after a malformed reply; an earlier attempt leaves nothing behind."""
    validator = _validator()
    validator.check(_reply(_match("w1", "sample", "COND-HTN")))
    validator.check(_reply(_match("w2", None, None)))
    assert validator.accepted == []
    assert validator.abstained == 1
