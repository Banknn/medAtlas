"""The Markdown parser: headings become sections, everything else becomes paragraphs.

Only the structure Markdown declares is used, and nothing is rendered or interpreted:

- An ATX heading (`#` to `######`, followed by a space and text) starts a section. A heading nests
  inside the nearest earlier heading with fewer `#`. Its text is what follows the marker, without
  the optional closing `#`s.
- Any other run of lines between blank lines is a paragraph, with its Markdown left as written: a
  list, a table, a quotation, and inline markers such as `**bold**` stay in the paragraph's text.
- A fenced code block (``` or ~~~) is one paragraph, blank lines and `#` lines included.
- Not recognised, and therefore ordinary paragraph text: underlined (setext) headings, indented
  code, HTML, and a heading marker with no text.

Every segment's text is an exact piece of the normalised source (docs/PARSING.md).
"""

import re

from medatlas.document.service.segment_builder import SegmentBuilder
from medatlas.document.service.source_text import normalize_source
from medatlas.document.type.segment import ParsedSegment

NAME = "markdown"
VERSION = "1"

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$")
_CLOSING_MARKS = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")


def _opens_fence(line: str) -> tuple[str, int] | None:
    """The fence character and length if `line` opens a fenced block."""
    match = _FENCE.match(line)
    if match is None:
        return None
    marker = match.group(1)
    if marker[0] == "`" and "`" in line[match.end() :]:
        return None  # backticks after a backtick fence are inline code, not a fence
    return marker[0], len(marker)


def _closes_fence(line: str, fence: tuple[str, int]) -> bool:
    match = _FENCE.match(line)
    if match is None:
        return False
    marker = match.group(1)
    return marker[0] == fence[0] and len(marker) >= fence[1] and not line[match.end() :].strip()


def _heading(line: str) -> tuple[int, str] | None:
    """The level and text of an ATX heading line, or None if it is not one."""
    match = _HEADING.match(line)
    if match is None:
        return None
    text = _CLOSING_MARKS.sub("", (match.group(2) or "").strip()).strip()
    return (len(match.group(1)), text) if text else None


def parse(data: bytes) -> list[ParsedSegment]:
    builder = SegmentBuilder()
    lines: list[str] = []  # the paragraph being collected
    fence: tuple[str, int] | None = None  # set while inside a fenced block

    def end_paragraph() -> None:
        text = "\n".join(lines).strip()
        lines.clear()
        if text:
            builder.add_paragraph(text)

    for line in normalize_source(data).split("\n"):
        if fence is not None:
            lines.append(line)
            if _closes_fence(line, fence):
                end_paragraph()
                fence = None
            continue
        opened = _opens_fence(line)
        if opened is not None:
            end_paragraph()
            lines.append(line)
            fence = opened
            continue
        if not line.strip():
            end_paragraph()
            continue
        heading = _heading(line)
        if heading is not None:
            end_paragraph()
            builder.open_section(*heading)
            continue
        lines.append(line)
    end_paragraph()
    return builder.segments()
