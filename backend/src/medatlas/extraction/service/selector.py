"""Choosing what the model reads: groups of segments, each small enough for one call.

Deterministic and independent of the model. A group is a run of consecutive segments of one parse
that fits in `GROUP_CHARS`. Each segment is shown with its path as a label, so the model can name
the segment a quote is in and deterministic code can check that name against what it was given.
If a group would start in the middle of a section, the headings above it are shown first, as
context.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.document.type.segment import Segment

# About a page and a half of text. Small enough for a careful answer, large enough for few calls.
GROUP_CHARS = 6_000
# A single segment is sent whole (a quote must lie within one segment), so a larger one is refused.
MAX_SEGMENT_CHARS = 20_000
# A document that needs more calls than this is refused rather than silently truncated.
MAX_GROUPS = 40


class ExtractionLimitError(Exception):
    """The document is too large to extract in one run."""


@dataclass(frozen=True)
class InputGroup:
    """The segments sent in one call, and the note that shows them to the model."""

    segments: tuple[Segment, ...]
    note: str

    @property
    def labels(self) -> dict[str, Segment]:
        return {segment.path: segment for segment in self.segments}

    @property
    def segment_ids(self) -> tuple[UUID, ...]:
        return tuple(segment.id for segment in self.segments)


def _line(segment: Segment) -> str:
    return f"[{segment.path}] {segment.text}"


def _headings_above(segment: Segment, by_id: dict[UUID, Segment]) -> list[Segment]:
    chain: list[Segment] = []
    parent_id = segment.parent_id
    while parent_id is not None:
        parent = by_id[parent_id]
        chain.append(parent)
        parent_id = parent.parent_id
    chain.reverse()
    return chain


def select_groups(segments: Sequence[Segment]) -> list[InputGroup]:
    """Split a parse into groups in reading order. Raises `ExtractionLimitError` if too large."""
    if any(len(segment.text) > MAX_SEGMENT_CHARS for segment in segments):
        raise ExtractionLimitError
    by_id = {segment.id: segment for segment in segments}
    groups: list[list[Segment]] = []
    current: list[Segment] = []
    size = 0
    for segment in segments:
        cost = len(_line(segment)) + 2
        if current and size + cost > GROUP_CHARS:
            groups.append(current)
            current, size = [], 0
        if not current:
            # Context for a group that starts inside a section: the headings above its first entry.
            for heading in _headings_above(segment, by_id):
                current.append(heading)
                size += len(_line(heading)) + 2
        current.append(segment)
        size += cost
    if current:
        groups.append(current)
    if len(groups) > MAX_GROUPS:
        raise ExtractionLimitError
    return [
        InputGroup(segments=tuple(group), note="\n\n".join(_line(s) for s in group))
        for group in groups
    ]
