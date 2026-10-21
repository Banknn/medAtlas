"""How a wording is compared with the words of a concept (ADR-0020, docs/TERMINOLOGY.md).

These pin the rules: if they change, the stored forms of loaded terminology no longer match, so a
change must be a decision that changes these tests.
"""

import pytest

from medatlas.terminology.service.terms import normalize_term
from medatlas.terminology.type.terminology import ConceptDomain


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hypertension", "hypertension"),
        ("  high   blood\tpressure \n", "high blood pressure"),
        ("TYPE  2 Diabetes", "type 2 diabetes"),
        ("ＨＴＮ", "htn"),  # noqa: RUF001  (full-width letters fold to their plain forms)
        ("Straße", "strasse"),  # case folding, not just lower-casing
        ("ความดันโลหิตสูง", "ความดันโลหิตสูง"),  # other scripts pass through unchanged
    ],
)
def test_a_wording_is_folded_and_its_spacing_collapsed(text: str, expected: str) -> None:
    assert normalize_term(text, "condition") == expected


@pytest.mark.parametrize("domain", ["condition", "observation", "substance"])
def test_spaces_stay_as_one_space_outside_units(domain: ConceptDomain) -> None:
    assert normalize_term("a  b", domain) == "a b"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mg / dL", "mg/dl"),
        ("mm Hg", "mmhg"),
        ("MMHG", "mmhg"),
        ("x10^9 /L", "x10^9/l"),
        ("µg/L", "μg/l"),  # the micro sign becomes the Greek mu, so both spellings meet
        ("μg/L", "μg/l"),
    ],
)
def test_a_unit_loses_all_its_spaces(text: str, expected: str) -> None:
    assert normalize_term(text, "unit") == expected


def test_nothing_is_stemmed_translated_or_abbreviated() -> None:
    assert normalize_term("hypertensive", "condition") != normalize_term(
        "hypertension", "condition"
    )
    assert normalize_term("HTN", "condition") != normalize_term("hypertension", "condition")
    assert normalize_term("diabetes", "condition") != normalize_term("type 2 diabetes", "condition")


def test_blank_text_has_an_empty_form() -> None:
    assert normalize_term("   \n", "condition") == ""
    assert normalize_term("   ", "unit") == ""
