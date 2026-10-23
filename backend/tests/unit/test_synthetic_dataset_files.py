"""The committed generated datasets are what the generator makes, and the key reader accepts them.

Like the committed OpenAPI contract, a generated golden file is a derived artifact: this test fails
if the generator no longer makes the file, so a change to the generator without a new version (and
a regenerated file) is caught. To regenerate (after a deliberate change, with a new
`GENERATOR_VERSION`), delete the file and run the command printed by the failing test.
"""

from pathlib import Path

import pytest

from medatlas.extraction.service import golden_eval
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GENERATOR_VERSION, GenerationParameters

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
DATASETS = [
    ("synthetic-seed1-6x4-noise0.json", GenerationParameters(1, 6, 4, 0, "evaluation")),
    ("synthetic-seed1-6x4-noise3.json", GenerationParameters(1, 6, 4, 3, "evaluation")),
]


@pytest.mark.parametrize(("name", "parameters"), DATASETS)
def test_the_committed_dataset_is_what_the_generator_makes(
    name: str, parameters: GenerationParameters
) -> None:
    generated = generate(parameters)
    committed = (EVALUATION_DIR / name).read_text(encoding="utf-8")
    command = (
        f"python -m medatlas synthetic dataset --seed {parameters.seed} "
        f"--subjects {parameters.subjects} --documents-per-subject "
        f"{parameters.documents_per_subject} --noise {parameters.noise_level} --output {name}"
    )
    assert committed == generated.dataset_json(), f"regenerate with: {command}"


@pytest.mark.parametrize(("name", "parameters"), DATASETS)
def test_the_committed_dataset_reads_as_a_golden_file(
    name: str, parameters: GenerationParameters
) -> None:
    golden = golden_eval.read_golden_file(EVALUATION_DIR / name)
    assert golden.synthetic is True
    assert golden.version == GENERATOR_VERSION
    assert golden.name == name.removesuffix(".json")
    assert len(golden.documents) == parameters.subjects * parameters.documents_per_subject
    for document in golden.documents:
        stated = (
            len(document.expected)
            + len(document.expected_observations)
            + len(document.expected_medications)
            + len(document.expected_procedures)
            + len(document.expected_events)
        )
        assert stated > 0, document.key
