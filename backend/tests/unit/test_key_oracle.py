"""The key oracle: a perfect reader of a golden file, checked here without a database.

For every group of every generated document, what the oracle answers is a reply the real schema
accepts and the real proposal validator accepts in full: no rejection, and as many facts accepted as
the key lists. That is the strongest statement the key and the pipeline can make about each other
before a database is involved; `tests/db/test_synthetic_end_to_end.py` repeats it through the
stages.
"""

from pathlib import Path
from uuid import UUID

import pytest

from medatlas.ai.service import prompt_service
from medatlas.ai.type.provider import Completion, GenerationRequest, ProviderFailure
from medatlas.extraction.service import golden_eval
from medatlas.extraction.service.oracle_model import KeyOracle
from medatlas.extraction.service.prompt import EXTRACT_FACTS_V2
from medatlas.extraction.service.selector import select_groups
from medatlas.extraction.service.validation import ProposalValidator
from medatlas.extraction.type.extraction import FactExtraction
from medatlas.extraction.type.golden import GoldenDocument, GoldenFile

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
SUBJECT = UUID(int=1)


def _expected(document: GoldenDocument) -> int:
    return (
        len(document.expected)
        + len(document.expected_observations)
        + len(document.expected_medications)
        + len(document.expected_procedures)
        + len(document.expected_events)
    )


def _request(group_note: str) -> GenerationRequest:
    prompt = prompt_service.render(EXTRACT_FACTS_V2, {"note": group_note})
    return GenerationRequest(prompt=prompt, output_schema={})


@pytest.mark.parametrize(
    "name", ["synthetic-seed1-6x4-noise0.json", "synthetic-seed1-6x4-noise3.json"]
)
def test_the_oracle_gives_every_group_a_reply_the_validator_accepts_in_full(name: str) -> None:
    golden: GoldenFile = golden_eval.read_golden_file(EVALUATION_DIR / name)
    oracle = KeyOracle(golden)
    for document in golden.documents:
        segments = golden_eval._segments_of(document)
        groups = select_groups(segments)
        assert len(groups) == 1  # a generated document is one call
        answer = oracle.generate_structured(_request(groups[0].note))
        assert isinstance(answer, Completion)
        reply = FactExtraction.model_validate_json(answer.text)
        validator = ProposalValidator(SUBJECT, groups[0], set(), golden_eval._anchor_of(document))
        assert validator.check(reply) == [], document.key
        assert len(validator.accepted) == _expected(document), document.key


def test_the_oracle_does_not_answer_a_note_it_was_not_given_a_key_for() -> None:
    golden = golden_eval.read_golden_file(EVALUATION_DIR / "synthetic-seed1-6x4-noise0.json")
    oracle = KeyOracle(golden)
    answer = oracle.generate_structured(_request("[p1] A paragraph no key has."))
    assert answer == ProviderFailure("no_recorded_response")


def test_the_oracle_does_not_answer_a_prompt_with_no_note() -> None:
    golden = golden_eval.read_golden_file(EVALUATION_DIR / "synthetic-seed1-6x4-noise0.json")
    answer = KeyOracle(golden).generate_structured(
        GenerationRequest(prompt="nothing here", output_schema={})
    )
    assert answer == ProviderFailure("no_recorded_response")


def test_a_reply_names_only_the_segments_of_the_group_it_was_shown() -> None:
    golden = golden_eval.read_golden_file(EVALUATION_DIR / "synthetic-seed1-6x4-noise3.json")
    oracle = KeyOracle(golden)
    document = golden.documents[0]
    segments = golden_eval._segments_of(document)
    group = select_groups(segments)[0]
    half = group.note.split("\n\n")[: len(segments) // 2]
    answer = oracle.generate_structured(_request("\n\n".join(half)))
    if isinstance(answer, Completion):
        reply = FactExtraction.model_validate_json(answer.text)
        shown = {line.split("]")[0].lstrip("[") for line in half}
        named = {item.segment for item in reply.conditions} | {
            item.segment for item in reply.observations
        }
        assert named <= shown
