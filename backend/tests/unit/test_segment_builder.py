import random

import pytest

from medatlas.document.service.segment_builder import MAX_SEGMENTS, SegmentBuilder
from medatlas.document.type.segment import SegmentLimitError
from tests.unit.parse_helpers import PATH, outline


def test_paragraphs_with_no_section_are_numbered_at_the_top_level() -> None:
    builder = SegmentBuilder()
    builder.add_paragraph("one")
    builder.add_paragraph("two")
    segments = builder.segments()
    assert outline(segments) == [("paragraph", "p1", "one"), ("paragraph", "p2", "two")]
    assert [s.ordinal for s in segments] == [1, 2]
    assert [s.parent_ordinal for s in segments] == [None, None]


def test_a_section_holds_the_paragraphs_that_follow_it() -> None:
    builder = SegmentBuilder()
    builder.open_section(1, "Plan")
    builder.add_paragraph("first")
    builder.add_paragraph("second")
    segments = builder.segments()
    assert outline(segments) == [
        ("section", "s1", "Plan"),
        ("paragraph", "s1/p1", "first"),
        ("paragraph", "s1/p2", "second"),
    ]
    assert [s.parent_ordinal for s in segments] == [None, 1, 1]


def test_paragraphs_are_counted_separately_inside_each_section() -> None:
    builder = SegmentBuilder()
    builder.add_paragraph("before any section")
    builder.open_section(1, "A")
    builder.add_paragraph("in A")
    builder.open_section(1, "B")
    builder.add_paragraph("in B")
    assert [s.path for s in builder.segments()] == ["p1", "s1", "s1/p1", "s2", "s2/p1"]


def test_a_deeper_section_nests_and_a_later_shallower_one_closes_it() -> None:
    builder = SegmentBuilder()
    builder.open_section(1, "A")
    builder.open_section(2, "A.1")
    builder.add_paragraph("deep")
    builder.open_section(2, "A.2")
    builder.open_section(1, "B")
    builder.add_paragraph("in B")
    assert outline(builder.segments()) == [
        ("section", "s1", "A"),
        ("section", "s1/s1", "A.1"),
        ("paragraph", "s1/s1/p1", "deep"),
        ("section", "s1/s2", "A.2"),
        ("section", "s2", "B"),
        ("paragraph", "s2/p1", "in B"),
    ]


def test_a_skipped_level_still_nests_under_the_nearest_outer_section() -> None:
    builder = SegmentBuilder()
    builder.open_section(1, "A")
    builder.open_section(3, "A.1.1")
    assert [s.path for s in builder.segments()] == ["s1", "s1/s1"]


def test_a_section_at_the_same_level_closes_the_previous_one() -> None:
    builder = SegmentBuilder()
    builder.open_section(2, "First")
    builder.open_section(2, "Second")
    segments = builder.segments()
    assert [s.path for s in segments] == ["s1", "s2"]
    assert [s.parent_ordinal for s in segments] == [None, None]


def test_a_parse_stops_at_the_segment_limit() -> None:
    builder = SegmentBuilder(limit=3)
    for index in range(3):
        builder.add_paragraph(f"paragraph {index}")
    with pytest.raises(SegmentLimitError):
        builder.add_paragraph("one too many")
    with pytest.raises(SegmentLimitError):
        builder.open_section(1, "also too many")


def test_the_default_limit_is_large_but_bounded() -> None:
    assert 1_000 <= MAX_SEGMENTS <= 1_000_000


def test_any_sequence_of_additions_gives_well_formed_unique_paths() -> None:
    """A property check: random documents never produce a path the database would refuse."""
    rng = random.Random(20261013)  # noqa: S311  (fixed seed: the same test documents every run)
    for _ in range(200):
        builder = SegmentBuilder()
        for _ in range(rng.randint(1, 40)):
            if rng.random() < 0.3:
                builder.open_section(rng.randint(1, 6), "heading")
            else:
                builder.add_paragraph("text")
        segments = builder.segments()
        paths = [s.path for s in segments]
        assert len(set(paths)) == len(paths)
        assert all(PATH.fullmatch(path) for path in paths)
        by_ordinal = {s.ordinal: s for s in segments}
        for segment in segments:
            if segment.parent_ordinal is not None:
                parent = by_ordinal[segment.parent_ordinal]
                assert parent.ordinal < segment.ordinal
                assert parent.kind == "section"
