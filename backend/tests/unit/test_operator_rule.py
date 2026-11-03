"""The operator rule of semantic and hybrid search (ADR-0025 D9 step 3a, planning record 6.11).

A lexical rule, no database. Non-ASCII characters are built with `chr`, so that no invisible mark
sits in this file, and every case of the ADR's list is here: the phrases it must refuse and the
phrases it must not.
"""

import pytest

from medatlas.platform.errors import AppError
from medatlas.search.service.operator_rule import contains_operator, require_no_operator

THAI_FEVER = chr(0x0E44) + chr(0x0E02) + chr(0x0E49)  # a Thai word whose first letter is Lo
E_ACUTE = chr(0x00E9)
COMBINING_ACUTE = chr(0x0301)  # Mn
COMBINING_YPOGEGRAMMENI = chr(0x0345)  # Mn; its casefold is a letter (CD-5a)
THAI_DIGIT_FIVE = chr(0x0E55)  # Nd
THAI_MAI_HAN_AKAT = chr(0x0E31)  # Mn, a vowel mark
THAI_MAI_EK = chr(0x0E48)  # Mn, a tone mark
DEVANAGARI_VISARGA = chr(0x0903)  # Mc
COMBINING_ENCLOSING_CIRCLE = chr(0x20DD)  # Me
MODIFIER_LETTER_H = chr(0x02B0)  # Lm
TITLECASE_DZ = chr(0x01C5)  # Lt
LEFT_QUOTE, RIGHT_QUOTE = chr(0x201C), chr(0x201D)
EN_DASH, EM_DASH, MINUS_SIGN = chr(0x2013), chr(0x2014), chr(0x2212)


@pytest.mark.parametrize(
    "phrase",
    [
        '"chest pain"',
        'fever "',
        '"',
        "fever or cough",
        "fever OR cough",
        "fever Or cough",
        "fever oR cough",
        "OR",
        "or fever",
        "fever or",
        "-fever",
        "--fever",
        "---fever",
        "fever -cough",
        "-or",
        "-" + THAI_FEVER,
        "-" + E_ACUTE,
        "--" + E_ACUTE + "levation",
        "-" + MODIFIER_LETTER_H + "fever",
        "-" + TITLECASE_DZ,
    ],
)
def test_a_phrase_with_an_operator_is_refused(phrase: str) -> None:
    assert contains_operator(phrase)
    with pytest.raises(AppError) as error:
        require_no_operator(phrase)
    assert (error.value.code, error.value.status_code) == ("operators_not_supported", 422)


@pytest.mark.parametrize(
    "phrase",
    [
        "fever",
        "chest pain",
        "C-reactive protein",
        "chest X-ray",
        "Amoxicillin-clavulanate",
        "pain - fever",
        "4.0 - 11.0",
        "-5",
        "--5",
        "-",
        "--",
        "-(fever)",
        "or,",
        "(or)",
        "orange",
        "fever ore",
        "color",
        "fever & cough | pain ! (x) a<->b c:*",
        "fever <-> cough",
        LEFT_QUOTE + "chest pain" + RIGHT_QUOTE,
        EN_DASH + "fever",
        EM_DASH + "fever",
        MINUS_SIGN + "fever",
        "-" + COMBINING_ACUTE + "fever",
        "-" + THAI_DIGIT_FIVE,
        "-" + THAI_MAI_HAN_AKAT,
        "-" + THAI_MAI_EK,
        "-" + DEVANAGARI_VISARGA,
        "-" + COMBINING_ENCLOSING_CIRCLE,
        THAI_FEVER,
        "cafe" + E_ACUTE + " au lait",
    ],
)
def test_a_phrase_without_an_operator_passes(phrase: str) -> None:
    assert not contains_operator(phrase)
    require_no_operator(phrase)  # raises nothing


def test_the_known_edge_of_the_rule_is_documented_and_pinned() -> None:
    # CD-5a, option A: the rule examines the phrase as received. A hyphen followed by U+0345 (not
    # a letter) is not refused, although the fake's casefold turns U+0345 into a letter.
    assert not contains_operator("fever -" + COMBINING_YPOGEGRAMMENI)
    assert COMBINING_YPOGEGRAMMENI.casefold().isalpha()


def test_a_hyphen_is_only_the_ascii_hyphen_minus() -> None:
    for other in (EN_DASH, EM_DASH, MINUS_SIGN, chr(0x2010), chr(0x2011)):
        assert not contains_operator(other + "fever")


def test_only_a_token_of_exactly_or_is_the_operator() -> None:
    assert not contains_operator("fever orr")
    assert not contains_operator("fever o r")
    assert not contains_operator("fever 0r")


def test_an_operator_inside_a_word_that_is_not_a_leading_hyphen_passes() -> None:
    assert not contains_operator("anti-inflammatory")
    assert not contains_operator("x--y")


def test_the_error_never_repeats_the_phrase() -> None:
    phrase = 'secret-diagnosis -hidden "quoted"'
    with pytest.raises(AppError) as error:
        require_no_operator(phrase)
    shown = f"{error.value.title} {error.value.code} {error.value}"
    for fragment in ("secret", "hidden", "quoted", "diagnosis"):
        assert fragment not in shown


def test_the_rule_does_not_change_the_phrase_it_examines() -> None:
    phrase = "fever -cough"
    contains_operator(phrase)
    assert phrase == "fever -cough"
