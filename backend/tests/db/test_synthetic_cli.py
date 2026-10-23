"""The developer commands for synthetic data: `synthetic generate`, `synthetic dataset`, and
`eval extraction --oracle`.

They run `main()` in this process against a private, freshly migrated database.
"""

from pathlib import Path

import pytest

from medatlas.__main__ import main
from medatlas.extraction.service import golden_eval
from medatlas.platform.db import Database
from medatlas.subject.service import subject_service
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.type.generator import GenerationParameters

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, writable_database_url: str, tmp_path: Path) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)
    monkeypatch.setenv("MEDATLAS_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("MEDATLAS_AI_PROVIDER", "replay")


def _subjects(url: str, purpose: str) -> int:
    database = Database(url, max_size=2)
    database.open()
    try:
        return len(subject_service.list_subjects(database, 100, None, purpose=purpose).items)
    finally:
        database.close()


GENERATE = [
    "synthetic",
    "generate",
    "--seed",
    "3",
    "--subjects",
    "2",
    "--documents-per-subject",
    "3",
]


def test_generate_makes_a_batch_and_says_how_much(
    cli_env: None, writable_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([*GENERATE, "--purpose", "evaluation"]) == 0
    out = capsys.readouterr().out
    assert "generated-template-v1-seed3-2x3-noise1-evaluation" in out
    assert "this call made 2 subject(s) and 6 document(s)" in out
    assert "now 2 subject(s) and 6 document(s)" in out
    assert "INCOMPLETE" not in out
    assert _subjects(writable_database_url, "evaluation") == 2
    assert _subjects(writable_database_url, "research") == 0


def test_generate_again_changes_nothing_and_says_so(
    cli_env: None, writable_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(GENERATE) == 0
    capsys.readouterr()
    assert main(GENERATE) == 0
    out = capsys.readouterr().out
    assert "already complete; nothing changed" in out
    assert "this call made 0 subject(s) and 0 document(s)" in out
    assert _subjects(writable_database_url, "all") == 2


def test_generate_prints_labels_counts_and_a_hash_and_no_word_of_a_document(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([*GENERATE, "--noise", "3"]) == 0
    out = capsys.readouterr().out
    generated = generate(GenerationParameters(3, 2, 3, 3, "research"))
    assert generated.dataset_hash in out
    for document in generated.documents:
        for line in document.golden.text.split("\n"):
            if len(line) > 25:
                assert line not in out


@pytest.mark.parametrize(
    "bad",
    [["--subjects", "0"], ["--subjects", "1001"], ["--documents-per-subject", "51"]],
)
def test_generate_refuses_numbers_out_of_range_and_writes_nothing(
    cli_env: None,
    writable_database_url: str,
    capsys: pytest.CaptureFixture[str],
    bad: list[str],
) -> None:
    arguments = ["synthetic", "generate", "--seed", "3", "--subjects", "2", *bad]
    try:
        code = main(arguments)
    except SystemExit as stop:  # argparse refuses a non-positive number itself
        code = int(stop.code or 0)
    assert code != 0
    assert _subjects(writable_database_url, "all") == 0


def test_dataset_writes_a_golden_file_that_reads_back_and_never_overwrites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MEDATLAS_DATABASE_URL", raising=False)  # it needs no database
    target = tmp_path / "key.json"
    arguments = [
        "synthetic",
        "dataset",
        "--seed",
        "3",
        "--subjects",
        "2",
        "--documents-per-subject",
        "3",
        "--noise",
        "2",
        "--output",
        str(target),
    ]
    assert main(arguments) == 0
    out = capsys.readouterr().out
    generated = generate(GenerationParameters(3, 2, 3, 2, "research"))
    assert generated.dataset_hash in out
    assert target.read_text(encoding="utf-8") == generated.dataset_json()
    assert golden_eval.read_golden_file(target).name == "synthetic-seed3-2x3-noise2"

    before = target.read_bytes()
    assert main(arguments) == 1
    assert "never overwrites" in capsys.readouterr().err
    assert target.read_bytes() == before


def test_the_oracle_scores_a_generated_dataset_perfectly_and_says_what_that_means(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    path = EVALUATION_DIR / "synthetic-seed1-6x4-noise3.json"
    assert main(["eval", "extraction", "--golden-file", str(path), "--oracle"]) == 0
    out = capsys.readouterr().out
    assert "golden set: synthetic-seed1-6x4-noise3 v1 (24 notes)" in out
    assert "provider: oracle" in out
    assert "notes with no usable reply: 0" in out
    assert "rejected: none" in out
    assert "precision 1.000  recall 1.000  f1 1.000" in out
    assert "measure no model" in out


def test_the_oracle_is_refused_with_a_live_provider(
    cli_env: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MEDATLAS_AI_PROVIDER", "anthropic")
    path = EVALUATION_DIR / "synthetic-seed1-6x4-noise0.json"
    assert main(["eval", "extraction", "--golden-file", str(path), "--oracle"]) == 1
    assert "cannot be used with a live provider" in capsys.readouterr().err
