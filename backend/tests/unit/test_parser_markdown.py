import pytest

from medatlas.document.service import parser_markdown
from medatlas.document.type.segment import SourceTextError
from tests.unit.parse_helpers import assert_faithful, outline


def parse(text: str) -> list[tuple[str, str, str]]:
    segments = parser_markdown.parse(text.encode())
    assert_faithful(text.encode(), segments)
    return outline(segments)


def test_headings_become_sections_that_hold_the_paragraphs_after_them() -> None:
    text = "# Visit\n\nFirst.\n\nSecond.\n\n## Plan\n\nReview."
    assert parse(text) == [
        ("section", "s1", "Visit"),
        ("paragraph", "s1/p1", "First."),
        ("paragraph", "s1/p2", "Second."),
        ("section", "s1/s1", "Plan"),
        ("paragraph", "s1/s1/p1", "Review."),
    ]


def test_text_before_the_first_heading_is_at_the_top_level() -> None:
    assert parse("Preamble.\n\n# Title\n\nBody.") == [
        ("paragraph", "p1", "Preamble."),
        ("section", "s1", "Title"),
        ("paragraph", "s1/p1", "Body."),
    ]


def test_a_heading_ends_the_paragraph_above_it_even_without_a_blank_line() -> None:
    assert parse("Some text\n## Next\nMore text") == [
        ("paragraph", "p1", "Some text"),
        ("section", "s1", "Next"),
        ("paragraph", "s1/p1", "More text"),
    ]


def test_a_heading_at_the_same_or_outer_level_closes_the_section() -> None:
    text = "# A\n\n## A1\n\ntext\n\n## A2\n\n# B\n\nlast"
    assert [(kind, path) for kind, path, _ in parse(text)] == [
        ("section", "s1"),
        ("section", "s1/s1"),
        ("paragraph", "s1/s1/p1"),
        ("section", "s1/s2"),
        ("section", "s2"),
        ("paragraph", "s2/p1"),
    ]


def test_the_closing_hashes_of_a_heading_are_not_part_of_its_text() -> None:
    assert parse("## Title ##\n\n### C# language #") == [
        ("section", "s1", "Title"),
        ("section", "s1/s1", "C# language"),
    ]


@pytest.mark.parametrize(
    "line",
    [
        "#hashtag",  # no space after the marker
        "####### seven marks",
        "    # indented four spaces",
        "\\# escaped",
        "##",  # no text
        "# ",
    ],
)
def test_a_line_that_is_not_an_atx_heading_stays_ordinary_text(line: str) -> None:
    result = parse(f"Before\n\n{line}\n\nAfter")
    assert [kind for kind, _, _ in result] == ["paragraph"] * 3
    assert result[1][2] == line.strip()


def test_up_to_three_spaces_of_indentation_before_a_heading_are_allowed() -> None:
    assert parse("   ### Indented") == [("section", "s1", "Indented")]


def test_setext_underlined_headings_are_not_recognised() -> None:
    assert parse("Title\n=====\n\nBody") == [
        ("paragraph", "p1", "Title\n====="),
        ("paragraph", "p2", "Body"),
    ]


def test_lists_tables_quotes_and_inline_markup_stay_as_written() -> None:
    text = (
        "- one\n- two\n\n"
        "| Measure | Value |\n|---|---|\n| Weight | 94 kg |\n\n"
        "> **SYNTHETIC** quote\n\n"
        "Some *emphasis* and `code`."
    )
    assert parse(text) == [
        ("paragraph", "p1", "- one\n- two"),
        ("paragraph", "p2", "| Measure | Value |\n|---|---|\n| Weight | 94 kg |"),
        ("paragraph", "p3", "> **SYNTHETIC** quote"),
        ("paragraph", "p4", "Some *emphasis* and `code`."),
    ]


def test_html_is_kept_as_text_and_never_interpreted() -> None:
    assert parse("<script>alert(1)</script>\n\n<b>bold</b>") == [
        ("paragraph", "p1", "<script>alert(1)</script>"),
        ("paragraph", "p2", "<b>bold</b>"),
    ]


def test_a_fenced_block_is_one_paragraph_and_its_hash_lines_are_not_headings() -> None:
    text = "Before\n\n```\n# not a heading\n\nstill code\n```\n\n# Real heading"
    assert parse(text) == [
        ("paragraph", "p1", "Before"),
        ("paragraph", "p2", "```\n# not a heading\n\nstill code\n```"),
        ("section", "s1", "Real heading"),
    ]


def test_a_fence_interrupts_a_paragraph_and_ends_with_a_matching_closer() -> None:
    text = "Intro\n~~~~\ncode\n~~~\nstill code\n~~~~\nOutro"
    assert parse(text) == [
        ("paragraph", "p1", "Intro"),
        ("paragraph", "p2", "~~~~\ncode\n~~~\nstill code\n~~~~"),
        ("paragraph", "p3", "Outro"),
    ]


def test_a_fence_that_is_never_closed_runs_to_the_end() -> None:
    text = "```\nopen\n\n# inside\nend"
    assert parse(text) == [("paragraph", "p1", "```\nopen\n\n# inside\nend")]


def test_backticks_after_a_backtick_fence_make_it_inline_code_not_a_fence() -> None:
    assert parse("```inline``` text\n\n# Heading") == [
        ("paragraph", "p1", "```inline``` text"),
        ("section", "s1", "Heading"),
    ]


def test_windows_line_endings_and_a_byte_order_mark_are_handled() -> None:
    segments = parser_markdown.parse("\ufeff# Title\r\n\r\nBody\r\nline".encode())
    assert outline(segments) == [("section", "s1", "Title"), ("paragraph", "s1/p1", "Body\nline")]


def test_a_document_with_no_text_has_no_segments() -> None:
    assert parse("") == []
    assert parse("\n \n") == []


def test_bytes_that_are_not_utf8_cannot_be_read() -> None:
    with pytest.raises(SourceTextError):
        parser_markdown.parse(b"# caf\xe9")


def test_the_same_bytes_always_give_the_same_segments() -> None:
    data = b"# A\n\ntext\n\n## B\n\nmore"
    assert parser_markdown.parse(data) == parser_markdown.parse(data)
