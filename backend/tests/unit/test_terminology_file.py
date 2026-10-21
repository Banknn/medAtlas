"""A terminology file: what is accepted, what is refused whole, and the files the project ships."""

import json
from pathlib import Path

import pytest

from medatlas.terminology.service import loader
from medatlas.terminology.type.terminology import TerminologyFile, TerminologyFileError

HEADER = {
    "code": "test-system",
    "version": "1",
    "name": "A test system",
    "kind": "local_sample",
    "license_note": "Invented for a test.",
}


def _file(*concepts: dict[str, object]) -> TerminologyFile:
    return TerminologyFile.model_validate({"system": HEADER, "concepts": list(concepts)})


def _concept(
    code: str, display: str, *synonyms: str, domain: str = "condition"
) -> dict[str, object]:
    return {"code": code, "display": display, "domain": domain, "synonyms": list(synonyms)}


def test_a_consistent_file_is_accepted() -> None:
    loader.check_definition(
        _file(_concept("C-1", "Fever", "pyrexia"), _concept("C-2", "Cough", "tussis"))
    )


def test_two_concepts_with_one_code_are_refused() -> None:
    with pytest.raises(TerminologyFileError, match="C-1"):
        loader.check_definition(_file(_concept("C-1", "Fever"), _concept("C-1", "Cough")))


def test_two_concepts_of_one_domain_sharing_a_term_are_refused() -> None:
    """A match would be a choice between them, so the file is refused before anything is stored."""
    with pytest.raises(TerminologyFileError, match="share a term"):
        loader.check_definition(
            _file(
                _concept("C-1", "Fever", "febrile"), _concept("C-2", "Febrile illness", "FEBRILE")
            )
        )


def test_the_same_wording_in_different_domains_is_not_a_clash() -> None:
    loader.check_definition(
        _file(
            _concept("C-1", "Glucose", domain="observation"),
            _concept("S-1", "Glucose", domain="substance"),
        )
    )


def test_a_term_listed_twice_for_one_concept_is_refused() -> None:
    with pytest.raises(TerminologyFileError, match="twice"):
        loader.check_definition(_file(_concept("C-1", "Fever", "pyrexia", "PYREXIA")))


def test_a_synonym_that_repeats_the_display_text_is_refused() -> None:
    with pytest.raises(TerminologyFileError, match="twice"):
        loader.check_definition(_file(_concept("C-1", "Fever", "fever")))


def test_a_code_that_reads_as_its_display_text_is_one_term_not_a_repeat() -> None:
    loader.check_definition(_file(_concept("fever", "Fever")))


def test_a_blank_term_is_refused() -> None:
    with pytest.raises(TerminologyFileError, match="empty"):
        loader.check_definition(_file(_concept("C-1", "Fever", "   ")))


def test_spaces_inside_a_unit_do_not_make_two_terms() -> None:
    with pytest.raises(TerminologyFileError, match="share a term"):
        loader.check_definition(
            _file(
                _concept("mm[Hg]", "millimetre of mercury", "mmHg", domain="unit"),
                _concept("x", "something", "mm Hg", domain="unit"),
            )
        )


def test_unknown_members_are_refused_when_the_file_is_read(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps({"system": HEADER, "concepts": [_concept("C-1", "Fever")], "extra": 1})
    )
    with pytest.raises(TerminologyFileError):
        loader.read_terminology_file(path)


def test_a_missing_or_broken_file_is_refused_without_quoting_it(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    with pytest.raises(TerminologyFileError) as error:
        loader.read_terminology_file(broken)
    assert "not json" not in str(error.value)
    with pytest.raises(TerminologyFileError):
        loader.read_terminology_file(tmp_path / "missing.json")


def test_the_content_hash_ignores_layout_and_notices_content() -> None:
    first = _file(_concept("C-1", "Fever", "pyrexia"))
    same = TerminologyFile.model_validate_json(first.model_dump_json(indent=4))
    assert loader.content_hash(first) == loader.content_hash(same)
    changed = _file(_concept("C-1", "Fever", "pyrexia", "febrile"))
    assert loader.content_hash(first) != loader.content_hash(changed)
    assert len(loader.content_hash(first)) == 64


@pytest.mark.parametrize("path", loader.DEFAULT_FILES, ids=lambda p: p.name)
def test_the_shipped_files_are_consistent_and_say_what_they_are(path: Path) -> None:
    definition = loader.read_terminology_file(path)
    header = definition.system
    assert header.license_note.strip()
    if header.kind == "local_sample":
        assert "not a standard" in header.name or "no standard" in header.license_note
    else:
        assert header.kind == "external_subset"
        assert "licence" in header.license_note.lower() or "license" in header.license_note.lower()


def test_the_sample_system_covers_the_domains_a_model_is_asked_about() -> None:
    definition = loader.read_terminology_file(loader.FIXTURES_DIR / "medatlas-sample-1.json")
    assert {entry.domain for entry in definition.concepts} == {
        "condition",
        "observation",
        "substance",
    }
    assert all(entry.code.startswith(("COND-", "OBS-", "SUBST-")) for entry in definition.concepts)


def test_the_unit_file_has_only_units() -> None:
    definition = loader.read_terminology_file(loader.FIXTURES_DIR / "ucum-2.2-s1.json")
    assert {entry.domain for entry in definition.concepts} == {"unit"}
