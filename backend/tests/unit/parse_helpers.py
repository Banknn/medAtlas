"""Checks that hold for the output of every parser, whatever the document."""

import re

from medatlas.document.service.source_text import normalize_source
from medatlas.document.type.segment import ParsedSegment

# The same shape the database accepts for a path (migrations/0007_segment.sql).
PATH = re.compile(r"^([sp][1-9][0-9]*/)*[sp][1-9][0-9]*$")


def assert_faithful(source: bytes, segments: list[ParsedSegment]) -> None:
    """The structure rules of docs/PARSING.md: nothing invented, in order, well-formed.

    - every segment's text is an exact piece of the normalised source, in reading order, so a parser
      can neither invent text nor reorder it;
    - ordinals are 1, 2, 3, ... and paths are unique and well formed;
    - a segment's parent is an earlier *section* and its path extends the parent's by one step.
    """
    text = normalize_source(source)
    position = 0
    by_ordinal: dict[int, ParsedSegment] = {}
    paths: set[str] = set()
    for expected_ordinal, segment in enumerate(segments, start=1):
        assert segment.ordinal == expected_ordinal
        assert segment.text, "a segment is never empty"
        assert segment.text == segment.text.strip()
        found = text.find(segment.text, position)
        assert found >= 0, f"segment {segment.path} is not an in-order piece of the source"
        position = found + len(segment.text)

        assert PATH.fullmatch(segment.path), segment.path
        assert segment.path not in paths, f"duplicate path {segment.path}"
        paths.add(segment.path)
        assert segment.path.split("/")[-1].startswith("s" if segment.kind == "section" else "p")

        if segment.parent_ordinal is None:
            assert "/" not in segment.path
        else:
            parent = by_ordinal[segment.parent_ordinal]  # KeyError: the parent came later
            assert parent.kind == "section"
            assert segment.path.startswith(parent.path + "/")
            assert segment.path.count("/") == parent.path.count("/") + 1
        by_ordinal[segment.ordinal] = segment


def outline(segments: list[ParsedSegment]) -> list[tuple[str, str, str]]:
    """(kind, path, text) for each segment: the shape a test usually wants to compare."""
    return [(segment.kind, segment.path, segment.text) for segment in segments]
