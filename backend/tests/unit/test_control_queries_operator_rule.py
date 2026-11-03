"""The M11 control queries under the operator rule of semantic and hybrid mode (ADR-0025 D13).

D13 says the control runs on the words-mode forms only in semantic and hybrid mode: the phrase-mode
forms are wrapped in double quotes, which the operator rule refuses (D9, step 3a), and no words-mode
form is refused. This pins that for the queries the evaluation really builds from the two committed
datasets, with no database and no model. It reads each dataset's own labelled queries and compares
nothing against the text of any document, so it is not probe T7.
"""

from pathlib import Path

import pytest

from medatlas.evaluation.service.retrieval_eval import labelled_queries
from medatlas.extraction.service import golden_eval
from medatlas.search.service import operator_rule

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"

# The dataset, and the number of queries EVALUATION.md reports for it (a count of zero would make
# every assertion below pass with nothing to check).
DATASETS = [
    ("synthetic-seed1-6x4-noise0.json", 41),
    ("synthetic-seed1-6x4-noise3.json", 55),
]


@pytest.mark.parametrize(("name", "count"), DATASETS)
def test_no_control_query_in_words_form_holds_an_operator(name: str, count: int) -> None:
    queries = labelled_queries(golden_eval.read_golden_file(EVALUATION_DIR / name).documents)
    assert len(queries) == count
    refused = [q.kind for q in queries if operator_rule.contains_operator(q.text("words"))]
    assert refused == []


@pytest.mark.parametrize(("name", "count"), DATASETS)
def test_every_control_query_in_phrase_form_is_refused(name: str, count: int) -> None:
    queries = labelled_queries(golden_eval.read_golden_file(EVALUATION_DIR / name).documents)
    assert len(queries) == count
    allowed = [q.kind for q in queries if not operator_rule.contains_operator(q.text("phrase"))]
    assert allowed == []


@pytest.mark.parametrize(("name", "count"), DATASETS)
def test_control_queries_with_a_hyphen_inside_a_word_are_not_refused(name: str, count: int) -> None:
    """D13: three queries of each dataset contain a hyphen inside a word, which the rule allows."""
    queries = labelled_queries(golden_eval.read_golden_file(EVALUATION_DIR / name).documents)
    assert len(queries) == count
    hyphenated = [q for q in queries if "-" in q.text("words")]
    assert len(hyphenated) == 3
    assert not any(operator_rule.contains_operator(q.text("words")) for q in hyphenated)
