"""Choosing what the model reads: deterministic groups, labelled, with headings as context."""

import pytest

from medatlas.document.type.segment import Segment
from medatlas.extraction.service import selector
from medatlas.extraction.service.selector import ExtractionLimitError, select_groups
from tests.extraction_support import segment


def test_a_short_document_is_one_group_with_each_entry_labelled_by_its_path() -> None:
    first, second = segment("p1", "First paragraph."), segment("p2", "Second paragraph.")
    (group,) = select_groups([first, second])
    assert group.note == "[p1] First paragraph.\n\n[p2] Second paragraph."
    assert group.segment_ids == (first.id, second.id)
    assert group.labels == {"p1": first, "p2": second}


def test_a_document_without_segments_has_no_groups() -> None:
    assert select_groups([]) == []


def test_a_long_document_is_split_in_reading_order_and_nothing_is_lost_or_repeated() -> None:
    text = "x" * 2_000
    segments = [segment(f"p{i}", text, ordinal=i) for i in range(1, 8)]
    groups = select_groups(segments)
    assert len(groups) > 1
    assert [s.path for group in groups for s in group.segments] == [s.path for s in segments]
    for group in groups:
        assert len(group.note) <= selector.GROUP_CHARS + 100


def test_a_group_that_starts_inside_a_section_shows_the_headings_above_it_once() -> None:
    top = segment("s1", "Past history", kind="section")
    sub = segment("s1/s1", "Cardiac", kind="section", parent=top)
    body = [segment(f"s1/s1/p{i}", "y" * 2_500, parent=sub, ordinal=i) for i in range(1, 5)]
    groups = select_groups([top, sub, *body])
    assert len(groups) > 1
    later = groups[1]
    assert [s.path for s in later.segments[:2]] == ["s1", "s1/s1"]  # the context, in order
    assert later.note.startswith("[s1] Past history\n\n[s1/s1] Cardiac\n\n")
    # The context is only context: within a group each path is still unique.
    assert len(later.labels) == len(later.segments)


def test_a_segment_too_large_to_send_whole_is_refused_not_cut() -> None:
    with pytest.raises(ExtractionLimitError):
        select_groups([segment("p1", "z" * (selector.MAX_SEGMENT_CHARS + 1))])


def test_a_segment_of_exactly_the_limit_is_accepted() -> None:
    (group,) = select_groups([segment("p1", "z" * selector.MAX_SEGMENT_CHARS)])
    assert len(group.segments) == 1


def test_a_document_needing_too_many_calls_is_refused_not_truncated() -> None:
    big = "w" * selector.MAX_SEGMENT_CHARS
    segments: list[Segment] = [
        segment(f"p{i}", big, ordinal=i) for i in range(1, selector.MAX_GROUPS + 2)
    ]
    with pytest.raises(ExtractionLimitError):
        select_groups(segments)
