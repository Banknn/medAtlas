"""The plain-text parser: a document is a sequence of paragraphs.

Plain text declares no structure, so none is guessed. A paragraph is a run of lines between blank
lines; a heading-like line (all capitals, a trailing colon) is just part of its paragraph. Every
segment is a top-level paragraph whose text is an exact piece of the normalised source.
"""

from medatlas.document.service.segment_builder import SegmentBuilder
from medatlas.document.service.source_text import normalize_source
from medatlas.document.type.segment import ParsedSegment

NAME = "plain_text"
VERSION = "1"


def parse(data: bytes) -> list[ParsedSegment]:
    builder = SegmentBuilder()
    lines: list[str] = []
    for line in [*normalize_source(data).split("\n"), ""]:  # the final "" ends the last paragraph
        if line.strip():
            lines.append(line)
        elif lines:
            builder.add_paragraph("\n".join(lines).strip())
            lines.clear()
    return builder.segments()
