"""Loading terminology, matching a wording to it, and looking concepts up (ADR-0020)."""

from pathlib import Path

import pytest

from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.terminology.service import loader, terminology_service
from medatlas.terminology.type.terminology import (
    ConceptDomain,
    TerminologyChangedError,
    TerminologyFile,
    TerminologyFileError,
)


def _file(
    code: str = "test-system",
    version: str = "1",
    *concepts: dict[str, object],
    kind: str = "local_sample",
) -> TerminologyFile:
    return TerminologyFile.model_validate(
        {
            "system": {
                "code": code,
                "version": version,
                "name": f"{code} {version}",
                "kind": kind,
                "license_note": "Invented for a test.",
            },
            "concepts": list(concepts),
        }
    )


def concept(
    code: str, display: str, *synonyms: str, domain: str = "condition"
) -> dict[str, object]:
    return {"code": code, "display": display, "domain": domain, "synonyms": list(synonyms)}


FEVER = concept("C-FEVER", "Fever", "pyrexia", "febrile")
COUGH = concept("C-COUGH", "Cough")


# --- loading ------------------------------------------------------------------------------------


def test_loading_a_system_stores_it_with_its_concepts(db: Database) -> None:
    result = loader.load_system(db, _file("test-system", "1", FEVER, COUGH))
    assert result.created is True
    assert (result.system.code, result.system.version, result.system.concept_count) == (
        "test-system",
        "1",
        2,
    )
    assert terminology_service.list_systems(db)[0].kind == "local_sample"
    assert terminology_service.has_terminology(db) is True


def test_loading_the_same_file_again_changes_nothing(db: Database) -> None:
    definition = _file("test-system", "1", FEVER, COUGH)
    loader.load_system(db, definition)
    again = loader.load_system(db, definition)
    assert again.created is False
    assert again.system.concept_count == 2
    assert len(terminology_service.list_systems(db)) == 1


def test_different_content_under_a_loaded_version_is_refused(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER))
    with pytest.raises(TerminologyChangedError):
        loader.load_system(db, _file("test-system", "1", FEVER, COUGH))
    assert terminology_service.list_systems(db)[0].concept_count == 1  # nothing was added


def test_a_file_that_contradicts_itself_stores_nothing(db: Database) -> None:
    clashing = _file("test-system", "1", concept("A", "Fever", "febrile"), concept("B", "Febrile"))
    with pytest.raises(TerminologyFileError):
        loader.load_system(db, clashing)
    assert terminology_service.list_systems(db) == []
    assert terminology_service.has_terminology(db) is False


def test_nothing_is_loaded_until_a_file_is_loaded(db: Database) -> None:
    assert terminology_service.list_systems(db) == []
    assert terminology_service.has_terminology(db) is False


def test_the_shipped_files_load_and_load_again_as_no_ops(db: Database) -> None:
    for path in loader.DEFAULT_FILES:
        assert loader.load_system(db, loader.read_terminology_file(path)).created is True
    for path in loader.DEFAULT_FILES:
        assert loader.load_system(db, loader.read_terminology_file(path)).created is False
    codes = {system.code: system for system in terminology_service.list_systems(db)}
    assert set(codes) == {"medatlas-sample", "ucum"}
    assert codes["medatlas-sample"].kind == "local_sample"
    assert codes["ucum"].kind == "external_subset"


def test_a_system_file_can_be_read_from_disk(tmp_path: Path) -> None:
    path = tmp_path / "system.json"
    path.write_text(_file("test-system", "1", FEVER).model_dump_json(), encoding="utf-8")
    assert loader.read_terminology_file(path).concepts[0].code == "C-FEVER"


# --- matching -----------------------------------------------------------------------------------


def _match(db: Database, domain: ConceptDomain, text: str):  # type: ignore[no-untyped-def]
    return terminology_service.match_wordings(db, [(domain, text)])[0]


def test_a_wording_equal_to_the_display_text_or_the_code_is_an_exact_match(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER))
    assert _match(db, "condition", "FEVER").method == "exact"
    assert _match(db, "condition", "  fever ").method == "exact"
    assert _match(db, "condition", "c-fever").method == "exact"  # the code, however it is cased


def test_a_wording_equal_to_a_listed_synonym_is_a_rule_match(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER))
    for wording in ("pyrexia", "Febrile", "PYREXIA "):
        match = _match(db, "condition", wording)
        assert (match.method, match.ambiguous) == ("rule", False)
        assert match.concept_id is not None


def test_a_wording_that_is_only_similar_matches_nothing(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER))
    for wording in ("fevers", "high fever", "fever of unknown origin", "feverish", ""):
        match = _match(db, "condition", wording)
        assert (match.concept_id, match.method, match.ambiguous) == (None, None, False)


def test_a_match_is_only_in_the_domain_of_the_wording(db: Database) -> None:
    loader.load_system(
        db, _file("test-system", "1", concept("O-1", "Glucose", domain="observation"))
    )
    assert _match(db, "observation", "glucose").method == "exact"
    assert _match(db, "condition", "glucose").concept_id is None
    assert _match(db, "substance", "glucose").concept_id is None


def test_a_wording_two_systems_claim_is_ambiguous_and_maps_nothing(db: Database) -> None:
    loader.load_system(db, _file("system-a", "1", concept("A-1", "Fever")))
    loader.load_system(db, _file("system-b", "1", concept("B-1", "Fever", "pyrexia")))
    match = _match(db, "condition", "fever")
    assert (match.concept_id, match.method, match.ambiguous) == (None, None, True)
    assert _match(db, "condition", "pyrexia").method == "rule"  # only one claims this one


def test_only_the_latest_version_of_a_system_is_offered_for_matching(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER))
    old = _match(db, "condition", "fever").concept_id
    loader.load_system(db, _file("test-system", "2", FEVER, COUGH))
    current = _match(db, "condition", "fever")
    assert current.ambiguous is False  # not a clash between version 1 and version 2
    assert current.concept_id is not None
    assert current.concept_id != old
    assert {e.code for e in terminology_service.catalog(db, "condition")} == {"C-FEVER", "C-COUGH"}


def test_the_catalog_lists_the_concepts_of_one_domain_in_a_fixed_order(db: Database) -> None:
    loader.load_system(
        db,
        _file(
            "test-system",
            "1",
            COUGH,
            FEVER,
            concept("O-1", "Glucose", domain="observation"),
        ),
    )
    catalog = terminology_service.catalog(db, "condition")
    assert [(e.system_code, e.code, e.display) for e in catalog] == [
        ("test-system", "C-COUGH", "Cough"),
        ("test-system", "C-FEVER", "Fever"),
    ]
    assert terminology_service.catalog(db, "unit") == []


def test_matching_several_wordings_keeps_their_order(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER, COUGH))
    matches = terminology_service.match_wordings(
        db, [("condition", "cough"), ("condition", "nothing"), ("condition", "pyrexia")]
    )
    assert [m.method for m in matches] == ["exact", None, "rule"]


# --- looking concepts up ------------------------------------------------------------------------


def _search(db: Database, text: str | None = None, **filters: object):  # type: ignore[no-untyped-def]
    return terminology_service.search_concepts(
        db,
        text=text,
        domain=filters.get("domain"),  # type: ignore[arg-type]
        system_code=filters.get("system_code"),  # type: ignore[arg-type]
        limit=int(filters.get("limit", 50)),  # type: ignore[call-overload]
        cursor=filters.get("cursor"),  # type: ignore[arg-type]
    )


def test_a_search_finds_a_concept_by_its_display_code_or_synonym(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER, COUGH))
    for text in ("fever", "FEV", "pyrex", "c-fev", "  Febril"):
        page = _search(db, text)
        assert [e.concept.code for e in page.items] == ["C-FEVER"], text
    assert _search(db, "tussis").items == []


def test_a_search_shows_the_synonyms_and_the_system_of_each_concept(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER))
    (entry,) = _search(db, "fever").items
    assert entry.synonyms == ("febrile", "pyrexia")
    assert (entry.concept.system.code, entry.concept.system.kind) == ("test-system", "local_sample")


def test_a_search_can_be_limited_to_a_domain_or_a_system(db: Database) -> None:
    loader.load_system(
        db, _file("system-a", "1", FEVER, concept("O-1", "Fever chart", domain="observation"))
    )
    loader.load_system(db, _file("system-b", "1", concept("B-1", "Fever blister")))
    assert {e.concept.code for e in _search(db, "fever").items} == {"C-FEVER", "O-1", "B-1"}
    assert {e.concept.code for e in _search(db, "fever", domain="observation").items} == {"O-1"}
    assert {e.concept.code for e in _search(db, "fever", system_code="system-b").items} == {"B-1"}


def test_a_unit_is_found_whatever_its_spacing(db: Database) -> None:
    loader.load_system(
        db,
        _file(
            "test-system", "1", concept("mm[Hg]", "millimetre of mercury", "mmHg", domain="unit")
        ),
    )
    for text in ("mmhg", "mm hg", "MM[HG]", "millimetre"):
        assert [e.concept.code for e in _search(db, text).items] == ["mm[Hg]"], text


def test_a_search_treats_wildcards_as_ordinary_characters(db: Database) -> None:
    loader.load_system(db, _file("test-system", "1", FEVER, COUGH))
    assert _search(db, "%").items == []
    assert _search(db, "_").items == []
    assert _search(db, "f%r").items == []


def test_a_search_is_paged_by_display_text_without_skipping_or_repeating(db: Database) -> None:
    concepts = [concept(f"C-{n:02d}", f"Condition {chr(97 + n)}") for n in range(7)]
    loader.load_system(db, _file("test-system", "1", *concepts))
    seen: list[str] = []
    cursor: str | None = None
    while True:
        page = _search(db, None, limit=3, cursor=cursor)
        seen.extend(e.concept.display for e in page.items)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert seen == [f"Condition {chr(97 + n)}" for n in range(7)]


def test_a_malformed_cursor_is_a_client_error(db: Database) -> None:
    with pytest.raises(AppError) as error:
        _search(db, None, cursor="not-a-cursor")
    assert (error.value.code, error.value.status_code) == ("invalid_cursor", 422)
