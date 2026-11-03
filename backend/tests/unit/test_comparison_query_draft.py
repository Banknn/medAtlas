"""The draft of the M12 comparison queries: its shape, not its merit (planning record 6.35).

The draft is for the Owner's review and is not frozen, so nothing here pins a hash or a final
count. These tests keep it well formed while it is reviewed: every query can be asked in semantic
and hybrid mode, every target is a term of the generator's own lists, and the absent concepts are
words the generator never writes. They read the draft, the generator's vocabulary, and the
generator's source; they do not read a dataset, a database, or a model.
"""

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from medatlas.search.service import operator_rule
from medatlas.synthetic.service import vocabulary

BACKEND = Path(__file__).resolve().parents[2]
DRAFT = BACKEND / "fixtures" / "evaluation" / "m12-comparison-queries-v0-draft.json"
GENERATOR_SOURCE = BACKEND / "src" / "medatlas" / "synthetic" / "service"

CLASSES = {
    "spelling_variant",
    "morphology",
    "misspelling",
    "abbreviation",
    "lay_restatement",
    "absent_concept",
}


def _draft() -> dict[str, Any]:
    loaded = json.loads(DRAFT.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _queries() -> list[dict[str, Any]]:
    queries = _draft()["queries"]
    assert isinstance(queries, list)
    return queries


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def _terms() -> dict[str, set[str]]:
    """The generator's own terms by kind, case-folded."""
    return {
        "condition": {c.name.casefold() for c in vocabulary.CONDITIONS},
        "observation": {m.name.casefold() for m in vocabulary.LABS}
        | {v.name.casefold() for v in vocabulary.VITALS},
        "medication": {d.name.casefold() for d in vocabulary.DRUGS},
        "procedure": {p.name.casefold() for p in vocabulary.PROCEDURES},
    }


def _abbreviations() -> dict[str, str]:
    """Abbreviation (case-folded) to the full term it stands for."""
    found = {c.abbreviation.casefold(): c.name for c in vocabulary.CONDITIONS if c.abbreviation}
    found.update({m.abbreviation.casefold(): m.name for m in vocabulary.LABS if m.abbreviation})
    return found


def test_the_draft_says_what_it_is() -> None:
    draft = _draft()
    assert draft["synthetic"] is True
    assert draft["version"] == 0
    assert "DRAFT" in draft["status"]
    assert "Not reviewed, not frozen, not approved" in draft["status"]
    assert set(draft["classes"]) == CLASSES
    # no hash and no approval is written into it: those belong to a freeze manifest, later
    assert not {"sha256", "hash", "frozen", "approved", "approved_by"} & set(draft)


def test_every_query_has_an_id_a_class_and_words_and_the_ids_are_unique() -> None:
    queries = _queries()
    ids = [q["id"] for q in queries]
    assert len(set(ids)) == len(ids)
    assert all(re.fullmatch(r"m12-q[0-9]{3}", i) for i in ids)
    assert {q["class"] for q in queries} == CLASSES
    assert all(isinstance(q["text"], str) and q["text"].strip() == q["text"] for q in queries)
    assert all(_words(q["text"]) for q in queries)


def test_the_draft_has_the_counts_it_was_written_with() -> None:
    """A guard against a silent edit while the draft is reviewed, not a count anyone approved."""
    assert Counter(q["class"] for q in _queries()) == {
        "spelling_variant": 4,
        "morphology": 5,
        "misspelling": 5,
        "abbreviation": 4,
        "lay_restatement": 3,
        "absent_concept": 3,
    }


@pytest.mark.parametrize("query", _queries(), ids=lambda q: q["id"])
def test_every_query_can_be_asked_in_semantic_and_hybrid_mode(query: dict[str, Any]) -> None:
    """Words form only: no quote, no operator (D9 step 3a would refuse it with a 422)."""
    text = query["text"]
    assert '"' not in text
    assert not operator_rule.contains_operator(text)
    operator_rule.require_no_operator(text)


@pytest.mark.parametrize(
    "query", [q for q in _queries() if q["class"] != "absent_concept"], ids=lambda q: q["id"]
)
def test_every_target_is_a_term_of_the_generators_own_lists(query: dict[str, Any]) -> None:
    kind, term = query["target"]["kind"], query["target"]["term"]
    assert term.casefold() in _terms()[kind]


@pytest.mark.parametrize(
    "query", [q for q in _queries() if q["class"] != "absent_concept"], ids=lambda q: q["id"]
)
def test_a_query_other_than_the_control_is_not_the_targets_own_words(query: dict[str, Any]) -> None:
    """The M11 queries are the `exact` control; a query of the comparison set must differ."""
    assert query["text"].casefold() != query["target"]["term"].casefold()


def test_an_abbreviation_query_is_the_generators_abbreviation_of_its_target() -> None:
    abbreviations = _abbreviations()
    for query in (q for q in _queries() if q["class"] == "abbreviation"):
        full = abbreviations[query["text"].casefold()]
        assert full.casefold() == query["target"]["term"].casefold()


def test_a_lay_restatement_shares_no_word_with_its_target() -> None:
    for query in (q for q in _queries() if q["class"] == "lay_restatement"):
        shared = set(_words(query["text"])) & set(_words(query["target"]["term"]))
        assert shared == set(), query["id"]


def test_the_absent_concepts_have_no_target_and_are_words_the_generator_never_writes() -> None:
    written: set[str] = set()
    for path in GENERATOR_SOURCE.glob("*.py"):
        written.update(_words(path.read_text(encoding="utf-8")))
    assert {"hypertension", "metformin"} <= written  # the source was found and read
    absent = [q for q in _queries() if q["class"] == "absent_concept"]
    assert len(absent) >= 1
    for query in absent:
        assert query["target"] is None
        assert not (set(_words(query["text"])) & written), query["id"]
