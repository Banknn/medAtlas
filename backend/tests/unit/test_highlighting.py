"""Reading a marked-up text back into ranges of the original (ADR-0024, D5)."""

from medatlas.search.service.highlighting import MARKS, highlights_of, marks_for, terms_of
from medatlas.search.type.search import Highlight

S, E = MARKS[0]


def test_marked_words_become_ranges_of_the_original() -> None:
    original = "Chest pain on exertion."
    marked = f"{S}Chest{E} {S}pain{E} on exertion."
    assert highlights_of(original, marked, S, E) == (Highlight(0, 5), Highlight(6, 10))


def test_a_text_with_no_match_has_no_ranges() -> None:
    assert highlights_of("No match here.", "No match here.", S, E) == ()


def test_ranges_count_characters_not_bytes_or_utf16_units() -> None:
    original = "สวัสดี 😀 fever"
    marked = f"สวัสดี 😀 {S}fever{E}"
    (found,) = highlights_of(original, marked, S, E) or ()
    assert original[found.start : found.end] == "fever"


def test_a_marked_text_that_is_not_the_original_gives_no_ranges() -> None:
    assert highlights_of("Chest pain", f"{S}Chest{E} PAIN", S, E) is None
    assert highlights_of("Chest pain", None, S, E) is None


def test_markers_that_do_not_pair_up_give_no_ranges() -> None:
    assert highlights_of("ab", f"{S}a{S}b{E}", S, E) is None  # nested
    assert highlights_of("ab", f"a{E}b", S, E) is None  # a stop with no start
    assert highlights_of("ab", f"{S}ab", S, E) is None  # a start with no stop
    assert highlights_of("ab", f"a{S}{E}b", S, E) is None  # an empty range


def test_the_matched_words_are_lower_cased_once_each_in_order_of_appearance() -> None:
    original = "Pain, pain and FEVER; Pain."
    ranges = (Highlight(0, 4), Highlight(6, 10), Highlight(15, 20), Highlight(22, 26))
    assert terms_of(original, ranges) == ("pain", "fever")


def test_the_first_pair_of_markers_that_occurs_in_no_text_is_used() -> None:
    seen: list[tuple[str, str]] = []

    def run(start: str, stop: str) -> list[str]:
        seen.append((start, stop))
        return ["plain", f"has {MARKS[0][0]} in it"]

    rows, pair = marks_for(run, lambda rows: rows)
    assert pair == MARKS[1]
    assert seen == [MARKS[0], MARKS[1]]
    assert rows == ["plain", f"has {MARKS[0][0]} in it"]


def test_when_every_pair_clashes_there_is_no_pair() -> None:
    everything = "".join(char for pair in MARKS for char in pair)
    _, pair = marks_for(lambda a, b: [everything], lambda rows: rows)
    assert pair is None


def test_the_markers_are_single_private_use_characters() -> None:
    for start, stop in MARKS:
        assert len(start) == len(stop) == 1
        assert start != stop
        assert all(0xE000 <= ord(char) <= 0xF8FF for char in (start, stop))
