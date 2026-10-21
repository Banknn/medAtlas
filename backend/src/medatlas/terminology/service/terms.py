"""How a wording is compared with the words of a concept. Pure: no database, no clock.

Matching is only ever "the same words, written in the same way": text is put in Unicode
compatibility form, case-folded, and its runs of whitespace collapsed to one space. For a unit all
whitespace goes, because a unit has no meaningful space (`mm Hg` and `mmHg` are the same unit).
Nothing is stemmed, translated, abbreviated, or guessed at: an abbreviation matches only if the
terminology file lists it as a synonym of one concept. The same function writes the stored form of
a term (when a file is loaded) and the form a wording is looked up by, so the two cannot differ.

If these rules ever change, the stored forms of loaded terminology no longer match: the effect is a
wording that finds nothing (never a wrong match), and the fix is to load the system again as a new
version. `tests/unit/test_terms.py` pins the rules.
"""

import unicodedata

from medatlas.terminology.type.terminology import ConceptDomain

MAX_TERM_LENGTH = 200


def normalize_term(text: str, domain: ConceptDomain) -> str:
    """The form of `text` in which it is compared (possibly empty, or longer than a term may be)."""
    words = unicodedata.normalize("NFKC", text).casefold().split()
    return "".join(words) if domain == "unit" else " ".join(words)
