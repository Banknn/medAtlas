"""Finding a quote in a segment: the one place where evidence gets its location.

The model gives words; this code finds them. A quote is accepted only if it occurs **exactly once**
in the segment text, with the single tolerance of ADR-0003: runs of whitespace may differ (a
hard-wrapped line and a quote that joins it with a space are the same words). Nothing else is
forgiven: not case, not punctuation, not a changed word. A quote that occurs more than once is
rejected as ambiguous, because choosing one occurrence would be inventing a location.

The span it returns is a range of the *source* text, so the stored quote is the source's own
words, not the model's copy of them.
"""

import re
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Located:
    start: int
    end: int


Verdict = Located | Literal["not_found", "ambiguous"]


def _pattern(quote: str) -> re.Pattern[str] | None:
    words = quote.split()
    if not words:
        return None
    # A lookahead finds overlapping occurrences too, so "aa" in "aaa" is two, not one.
    return re.compile("(?=(" + r"\s+".join(re.escape(word) for word in words) + "))")


def locate_quote(quote: str, text: str) -> Verdict:
    """Where `quote` is in `text`, or why it cannot be said: `not_found` or `ambiguous`."""
    pattern = _pattern(quote)
    if pattern is None:
        return "not_found"
    found = [match.span(1) for match in pattern.finditer(text)]
    if not found:
        return "not_found"
    if len(found) > 1:
        return "ambiguous"
    start, end = found[0]
    return Located(start=start, end=end)
