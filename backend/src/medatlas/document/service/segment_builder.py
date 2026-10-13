"""Collecting segments in reading order, and giving each its ordinal, path, and parent.

Every parser feeds this builder, so the path conventions in docs/PARSING.md are implemented once.
A path is a chain of steps: `s` for a section and `p` for a paragraph, each followed by its 1-based
position among the siblings of that kind under the same parent (`s2/p3` is the third paragraph of
the second section). Paths hold positions only, never text.
"""

from dataclasses import dataclass

from medatlas.document.type.segment import ParsedSegment, SegmentKind, SegmentLimitError

# A parse writes at most this many segments. Documents are untrusted input and a small file can hold
# millions of one-character paragraphs; this keeps one upload from filling the database.
MAX_SEGMENTS = 50_000

_STEP_PREFIX: dict[SegmentKind, str] = {"section": "s", "paragraph": "p"}


@dataclass(frozen=True)
class _OpenSection:
    level: int
    ordinal: int
    path: str


class SegmentBuilder:
    """Builds the segments of one document. Add them in the order they appear."""

    def __init__(self, limit: int = MAX_SEGMENTS) -> None:
        self._limit = limit
        self._segments: list[ParsedSegment] = []
        self._open: list[_OpenSection] = []  # the sections that contain the current position
        self._steps: dict[tuple[int | None, SegmentKind], int] = {}  # siblings counted so far

    def open_section(self, level: int, text: str) -> None:
        """Start a section, closing every open section of the same or a deeper `level`.

        A smaller `level` is further out, as a Markdown `#` is outside a `##`. Whatever is added
        next belongs to this section until another section closes it.
        """
        while self._open and self._open[-1].level >= level:
            self._open.pop()
        segment = self._add("section", text)
        self._open.append(_OpenSection(level=level, ordinal=segment.ordinal, path=segment.path))

    def add_paragraph(self, text: str) -> None:
        """Add a paragraph to the innermost open section, or at the top level if none is open."""
        self._add("paragraph", text)

    def segments(self) -> list[ParsedSegment]:
        return list(self._segments)

    def _add(self, kind: SegmentKind, text: str) -> ParsedSegment:
        if len(self._segments) >= self._limit:
            raise SegmentLimitError
        parent = self._open[-1] if self._open else None
        parent_ordinal = parent.ordinal if parent else None
        position = self._steps.get((parent_ordinal, kind), 0) + 1
        self._steps[(parent_ordinal, kind)] = position
        step = f"{_STEP_PREFIX[kind]}{position}"
        segment = ParsedSegment(
            kind=kind,
            ordinal=len(self._segments) + 1,
            path=f"{parent.path}/{step}" if parent else step,
            parent_ordinal=parent_ordinal,
            text=text,
        )
        self._segments.append(segment)
        return segment
