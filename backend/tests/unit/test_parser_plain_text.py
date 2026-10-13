import pytest

from medatlas.document.service import parser_plain_text
from medatlas.document.type.segment import SourceTextError
from tests.unit.parse_helpers import assert_faithful, outline


def parse(text: str) -> list[tuple[str, str, str]]:
    segments = parser_plain_text.parse(text.encode())
    assert_faithful(text.encode(), segments)
    return outline(segments)


def test_blank_lines_separate_paragraphs() -> None:
    assert parse("First paragraph.\n\nSecond paragraph.\n\n\n\nThird.") == [
        ("paragraph", "p1", "First paragraph."),
        ("paragraph", "p2", "Second paragraph."),
        ("paragraph", "p3", "Third."),
    ]


def test_line_breaks_inside_a_paragraph_are_kept() -> None:
    assert parse("Line one\nline two\nline three") == [
        ("paragraph", "p1", "Line one\nline two\nline three")
    ]


def test_surrounding_whitespace_is_trimmed_but_inner_spacing_is_not() -> None:
    assert parse("\n\n   Indented  text   \n  more\n\n\n") == [
        ("paragraph", "p1", "Indented  text   \n  more")
    ]


def test_a_line_of_only_whitespace_counts_as_blank() -> None:
    assert parse("One\n \t \nTwo") == [("paragraph", "p1", "One"), ("paragraph", "p2", "Two")]


def test_a_document_with_no_text_has_no_segments() -> None:
    assert parse("") == []
    assert parse(" \n\n \t\n") == []


def test_no_headings_are_guessed_from_capital_letters_or_colons() -> None:
    """Plain text declares no structure, so a heading-like line stays part of its paragraph."""
    assert parse("DIAGNOSES\n1. Example condition.\n\nPLAN:\nReview in four weeks.") == [
        ("paragraph", "p1", "DIAGNOSES\n1. Example condition."),
        ("paragraph", "p2", "PLAN:\nReview in four weeks."),
    ]


def test_every_kind_of_line_ending_is_treated_the_same() -> None:
    expected = [("paragraph", "p1", "A\nB"), ("paragraph", "p2", "C")]
    assert parse("A\r\nB\r\n\r\nC") == expected
    assert parse("A\rB\r\rC") == expected
    assert parse("A\nB\n\nC") == expected


def test_a_leading_byte_order_mark_is_not_part_of_the_text() -> None:
    segments = parser_plain_text.parse("\ufeffFirst.".encode())
    assert outline(segments) == [("paragraph", "p1", "First.")]


def test_text_in_any_script_is_kept_exactly() -> None:
    text = "ผู้ป่วยสังเคราะห์ มีไข้เล็กน้อย\n\nNaïve café — 38.5 °C"
    assert parse(text) == [
        ("paragraph", "p1", "ผู้ป่วยสังเคราะห์ มีไข้เล็กน้อย"),
        ("paragraph", "p2", "Naïve café — 38.5 °C"),
    ]


def test_text_that_looks_like_markup_is_just_text() -> None:
    text = "# not a heading here\n\n<script>alert(1)</script>"
    assert parse(text) == [
        ("paragraph", "p1", "# not a heading here"),
        ("paragraph", "p2", "<script>alert(1)</script>"),
    ]


def test_bytes_that_are_not_utf8_cannot_be_read() -> None:
    with pytest.raises(SourceTextError):
        parser_plain_text.parse(b"caf\xe9")


def test_the_same_bytes_always_give_the_same_segments() -> None:
    data = b"One.\n\nTwo.\nStill two."
    assert parser_plain_text.parse(data) == parser_plain_text.parse(data)
