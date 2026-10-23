"""Splitting a segment's text into chunks: pure, deterministic, and exact (ADR-0024, D3).

A segment is one paragraph or heading of a parsed document, and most are short. Its text is one
chunk. A longer text is cut into pieces no longer than `MAX_CHUNK_CHARS`, so that every piece can
be indexed and every hit shows a passage a person can read. The cuts never overlap and never leave
out a word: each piece is the text at its range, character for character, and a piece that holds
only whitespace is not kept (it has nothing to find).

Where to cut, in order of preference, looking only at the last quarter of the window: after the
last line break, after the last sentence end followed by a space, after the last space. A text with
none of these is cut at the limit. The same text always gives the same pieces; a change here is a
new `CHUNK_VERSION`.
"""

from medatlas.search.type.chunking import MAX_CHUNK_CHARS, Piece

_SENTENCE_ENDS = (". ", "? ", "! ", ".\t", "?\t", "!\t")


def split(text: str, *, limit: int = MAX_CHUNK_CHARS) -> list[Piece]:
    """The ranges of `text` to store as chunks, in order. Empty for a text of only whitespace."""
    pieces: list[Piece] = []
    start = 0
    size = len(text)
    while start < size:
        end = size if size - start <= limit else _cut(text, start, start + limit, limit)
        if text[start:end].strip():
            pieces.append(Piece(start, end))
        start = end
    return pieces


def _cut(text: str, start: int, window_end: int, limit: int) -> int:
    """Where to end the piece that starts at `start`; `window_end` is the farthest it may go."""
    from_here = start + limit - limit // 4
    newline = text.rfind("\n", from_here, window_end)
    if newline != -1:
        return newline + 1
    best = -1
    for mark in _SENTENCE_ENDS:
        found = text.rfind(mark, from_here, window_end)
        best = max(best, found + len(mark) if found != -1 else -1)
    if best != -1:
        return best
    space = max(text.rfind(" ", from_here, window_end), text.rfind("\t", from_here, window_end))
    if space != -1:
        return space + 1
    return window_end
