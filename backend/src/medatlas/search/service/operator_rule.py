"""The operator rule of semantic and hybrid search (ADR-0025 D9, step 3a; planning record 6.11).

Keyword search reads a phrase with PostgreSQL's grammar, where a quotation mark, `or`, and a minus
sign before a word are operators. A search by meaning has no such grammar, and the keyword half of
a hybrid search would read the same phrase differently from the embedder. So these modes **refuse**
a phrase that holds a supported operator, and never remove, rewrite, or normalise one.

The rule is lexical, runs in Python on the phrase after `clean_query`, and uses no database. It
describes MedAtlas's own rule and makes no claim about how PostgreSQL reads any input (that parity
is unverified). A phrase contains an operator if:

1. it contains an ASCII double quote (`"`) anywhere; or
2. a white-space-separated token is `or` in any letter case; or
3. a token begins with one or more hyphen-minus characters and the first character after that run
   is a letter, a Unicode `L*` character in the data of the running interpreter (the project pins
   Python 3.13).

Everything else passes, among it a hyphen inside a word, a spaced hyphen, a hyphen before a digit,
a combining mark or nothing, `or` joined to punctuation, and Unicode quotation marks.
"""

import unicodedata

from medatlas.platform.errors import AppError

_LETTER_CATEGORIES = frozenset({"Lu", "Ll", "Lt", "Lm", "Lo"})


def _is_or(token: str) -> bool:
    return len(token) == 2 and token[0] in "oO" and token[1] in "rR"


def _hyphen_before_a_letter(token: str) -> bool:
    rest = token.lstrip("-")
    return (
        len(rest) < len(token)
        and bool(rest)
        and unicodedata.category(rest[0]) in _LETTER_CATEGORIES
    )


def contains_operator(phrase: str) -> bool:
    """True if the phrase holds an operator of keyword search, by the rule above."""
    if '"' in phrase:
        return True
    return any(_is_or(token) or _hyphen_before_a_letter(token) for token in phrase.split())


def require_no_operator(phrase: str) -> None:
    """Raise `operators_not_supported` (422, P-13e) for a phrase that holds an operator.

    The message names the kinds of operator in general words and never repeats the phrase.
    """
    if contains_operator(phrase):
        raise AppError(
            "operators_not_supported",
            "Search by meaning does not support search operators",
            status_code=422,
        )
