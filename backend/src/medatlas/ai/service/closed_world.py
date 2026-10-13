"""Closed-world checking of ids a model cites.

A model may cite only the ids that were put in its prompt (ADR-0003). Anything else is invented,
however plausible it looks, and the proposal that cites it must be rejected. This is the one check,
so that every module that lets a model cite ids applies the same rule.
"""

from collections.abc import Collection, Iterable


def find_unknown_ids(cited: Iterable[str], supplied: Collection[str]) -> list[str]:
    """The cited ids that were not supplied, each once, in the order first cited.

    Ids are compared exactly as they were given to the model: no case folding, trimming, or
    normalisation, because a near match is a fabricated id, not a typo to be forgiven.
    """
    supplied_ids = set(supplied)
    unknown: list[str] = []
    for cited_id in cited:
        if cited_id not in supplied_ids and cited_id not in unknown:
            unknown.append(cited_id)
    return unknown
