"""Turning a database's marked-up text into ranges of the original (ADR-0024, D5).

`ts_headline` returns a text with the words that matched wrapped in two marker characters. The
markers are single characters from the private-use area, chosen so that they occur in none of the
texts being marked; the marked text is then read back into ranges of the original, counted in
characters. Nothing here produces markup: the answer holds ranges, and the screen draws them.

If the text cannot be read back exactly (the markers occur in a text, or the database changed it),
that hit has no highlights rather than wrong ones.
"""

from collections.abc import Callable, Iterable, Sequence

from medatlas.search.type.search import Highlight

# Pairs of (start, stop) to try, in order. Private-use characters do not occur in documents that are
# not about them, and a pair that does occur in a text is skipped for the next.
MARKS: tuple[tuple[str, str], ...] = tuple(
    (chr(0xE000 + 2 * n), chr(0xE001 + 2 * n)) for n in range(8)
)


def marks_for[T](
    run: Callable[[str, str], Sequence[T]], texts: Callable[[Sequence[T]], Iterable[str]]
) -> tuple[Sequence[T], tuple[str, str] | None]:
    """Run a marking query with the first pair of markers that occurs in none of the texts it read.

    `run(start, stop)` does the query; `texts(rows)` gives the original texts in its rows. Returns
    the rows and the pair used, or the last rows and `None` if every pair clashed (nothing in them
    can then be trusted to carry markers).
    """
    rows: Sequence[T] = []
    for start, stop in MARKS:
        rows = run(start, stop)
        if not any(start in text or stop in text for text in texts(rows)):
            return rows, (start, stop)
    return rows, None


def highlights_of(
    original: str, marked: str | None, start: str, stop: str
) -> tuple[Highlight, ...] | None:
    """The ranges of `original` that `marked` wraps in the markers, or None if it cannot be read.

    Reading back must give `original` exactly once the markers are removed, markers must pair up,
    and a range is never empty.
    """
    if marked is None:
        return None
    ranges: list[Highlight] = []
    position = 0
    begin: int | None = None
    plain: list[str] = []
    for char in marked:
        if char == start:
            if begin is not None:
                return None
            begin = position
        elif char == stop:
            if begin is None or position == begin:
                return None
            ranges.append(Highlight(begin, position))
            begin = None
        else:
            plain.append(char)
            position += 1
    if begin is not None or "".join(plain) != original:
        return None
    return tuple(ranges)


def terms_of(original: str, highlights: Iterable[Highlight]) -> tuple[str, ...]:
    """The words that matched, lower-cased, each once, in the order they first appear."""
    seen: dict[str, None] = {}
    for highlight in highlights:
        seen.setdefault(original[highlight.start : highlight.end].lower(), None)
    return tuple(seen)
