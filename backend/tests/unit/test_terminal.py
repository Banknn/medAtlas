"""Untrusted text must be shown, not acted on, when it is printed to a terminal."""

import pytest

from medatlas.platform.terminal import escape_for_terminal

# Built with chr() so the file itself holds no invisible or ambiguous characters.
LINE_SEPARATOR = chr(0x2028)
PARAGRAPH_SEPARATOR = chr(0x2029)


def test_ordinary_text_is_unchanged_including_other_scripts_and_emoji() -> None:
    text = 'plain {"a": 1} ภาษาไทย ünï 日本語 ✓ 😀\nsecond line\twith a tab'
    assert escape_for_terminal(text) == text


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        ("\x1b[31mred\x1b[0m", "\\x1b[31mred\\x1b[0m"),  # a colour change
        ("\x1b[2J\x1b[H", "\\x1b[2J\\x1b[H"),  # clear the screen
        ("\x1b]0;a title\x07", "\\x1b]0;a title\\x07"),  # set the window title, ended by BEL
        ("line\rovertyped", "line\\x0dovertyped"),  # a carriage return would overwrite the line
        ("a\x00b", "a\\x00b"),
        ("a\x7fb", "a\\x7fb"),  # DEL
        ("\x9b31m", "\\x9b31m"),  # the one-character form of ESC [ (a C1 control)
        ("safe\u202eevil", "safe\\u202eevil"),  # a right-to-left override reverses what follows
        ("zero\u200bwidth", "zero\\u200bwidth"),
        (
            f"a{LINE_SEPARATOR}b{PARAGRAPH_SEPARATOR}c",
            "a\\u2028b\\u2029c",
        ),  # line/paragraph separators
        ("\U000e0041", "\\U000e0041"),  # a tag character, which is invisible
    ],
)
def test_control_and_invisible_characters_are_shown_as_escapes(raw: str, shown: str) -> None:
    assert escape_for_terminal(raw) == shown


def test_newlines_and_tabs_are_kept_as_layout() -> None:
    assert escape_for_terminal("a\nb\tc") == "a\nb\tc"


def test_no_escape_character_survives_in_the_output() -> None:
    hostile = "".join(chr(code) for code in [*range(0x00, 0xA0), 0x200B, 0x202E, 0x2028])
    shown = escape_for_terminal(hostile)
    assert all(char in "\n\t" or char.isprintable() for char in shown)
