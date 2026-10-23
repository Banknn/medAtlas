"""The retrieval evaluation over a real database, and the recorded baseline (ADR-0024, D6).

The baseline test is the regression gate of M11: it generates the two committed datasets' batches,
parses and chunks them with the real stages, runs every labelled query through the real search, and
requires the numbers recorded in docs/EVALUATION.md. A change to the chunker, the index, or the
ranking that moves them must come with a deliberate update of both.
"""

from pathlib import Path
from typing import TypedDict
from uuid import UUID

import pytest

from medatlas.__main__ import main
from medatlas.document.client.blob_store import BlobStore
from medatlas.evaluation.service import retrieval_eval
from medatlas.evaluation.type.retrieval import RetrievalEvalError
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenFile
from medatlas.platform.actor import get_actor
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.search.service import preparation
from medatlas.subject.service import subject_service
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.type.generator import parameters_of_dataset
from tests.db.processing_helpers import upload
from tests.db.search_helpers import make_subject
from tests.unit.test_retrieval_scoring import A, B

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
DATASETS = ("synthetic-seed1-6x4-noise0", "synthetic-seed1-6x4-noise3")


def _golden(*documents) -> GoldenFile:  # type: ignore[no-untyped-def]
    return GoldenFile.model_validate(
        {
            "synthetic": True,
            "name": "small-test",
            "version": 1,
            "description": "two invented notes",
            "documents": [d.model_dump(mode="json") for d in documents],
        }
    )


def _subjects_of(db: Database, batch_id: UUID) -> list[UUID]:
    return [
        s.id
        for s in subject_service.list_subjects(
            db, 100, None, purpose="all", synthetic_batch_id=batch_id
        ).items
    ]


# --- a small dataset, by hand -------------------------------------------------------------------


def test_queries_from_a_key_are_answered_by_the_passages_the_key_names(
    db: Database, store: BlobStore
) -> None:
    subject = make_subject(db)
    upload(db, store, A.text.encode(), filename="a.txt", subject_id=subject)
    upload(db, store, B.text.encode(), filename="b.txt", subject_id=subject)
    assert preparation.prepare(db, store, [subject]) == 2
    report = retrieval_eval.evaluate(db, [subject], _golden(A, B))
    assert (report.documents, report.passages, report.queries) == (2, 4, 2)
    phrase = report.modes[0]
    assert phrase.mode == "phrase"
    assert phrase.overall.recall == {1: 1.0, 5: 1.0, 10: 1.0}
    assert (phrase.overall.mrr, phrase.overall.no_hit) == (1.0, 0)


def test_a_second_preparation_changes_nothing(db: Database, store: BlobStore) -> None:
    subject = make_subject(db)
    upload(db, store, A.text.encode(), filename="a.txt", subject_id=subject)
    preparation.prepare(db, store, [subject])
    before = retrieval_eval.evaluate(db, [subject], _golden(A))
    preparation.prepare(db, store, [subject])
    assert retrieval_eval.evaluate(db, [subject], _golden(A)) == before


def test_a_dataset_is_never_scored_against_a_database_that_lacks_a_document_of_it(
    db: Database, store: BlobStore
) -> None:
    subject = make_subject(db)
    upload(db, store, A.text.encode(), filename="a.txt", subject_id=subject)
    preparation.prepare(db, store, [subject])
    with pytest.raises(RetrievalEvalError):
        retrieval_eval.evaluate(db, [subject], _golden(A, B))


# --- the recorded baseline ----------------------------------------------------------------------


# docs/EVALUATION.md, "Retrieval baseline". Rates are of an exact-keyword search over invented text
# whose queries are the key's own words; see the module docstring of retrieval_eval for what that
# does and does not show.
class Recorded(TypedDict):
    documents: int
    passages: int
    queries: int
    recall: dict[int, float]
    mrr: float
    no_hit: int
    observations: dict[int, float]


BASELINE: dict[str, Recorded] = {
    "synthetic-seed1-6x4-noise0": {
        "documents": 24,
        "passages": 140,
        "queries": 41,
        "recall": {1: 1.0, 5: 0.9951, 10: 1.0},
        "mrr": 1.0,
        "no_hit": 0,
        "observations": {5: 0.9846},
    },
    "synthetic-seed1-6x4-noise3": {
        "documents": 24,
        "passages": 197,
        "queries": 55,
        "recall": {1: 1.0, 5: 0.9964, 10: 1.0},
        "mrr": 1.0,
        "no_hit": 0,
        "observations": {5: 0.9867},
    },
}


@pytest.mark.parametrize("name", DATASETS)
def test_the_recorded_baseline_still_holds(name: str, db: Database, store: BlobStore) -> None:
    golden = golden_eval.read_golden_file(EVALUATION_DIR / f"{name}.json")
    parameters = parameters_of_dataset(golden.name, purpose="evaluation")
    assert parameters is not None
    made = batch_service.generate_batch(
        db, store, get_actor(), parameters, max_bytes=Settings.from_env().max_upload_bytes
    )
    subjects = _subjects_of(db, made.batch.id)
    preparation.prepare(db, store, subjects)
    report = retrieval_eval.evaluate(db, subjects, golden)

    recorded = BASELINE[name]
    assert (report.documents, report.passages, report.queries) == (
        recorded["documents"],
        recorded["passages"],
        recorded["queries"],
    )
    # the two ways of asking give the same numbers on this dataset: every key is a short phrase
    assert [m.mode for m in report.modes] == ["phrase", "words"]
    for mode in report.modes:
        overall = mode.overall
        assert {k: round(v, 4) for k, v in overall.recall.items()} == recorded["recall"]
        assert (round(overall.mrr, 4), overall.no_hit) == (recorded["mrr"], recorded["no_hit"])
        assert round(mode.by_kind["observations"].recall[5], 4) == recorded["observations"][5]
        for kind, metrics in mode.by_kind.items():
            if kind != "observations":
                assert metrics.recall == {1: 1.0, 5: 1.0, 10: 1.0}, kind


# --- the command --------------------------------------------------------------------------------


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, writable_database_url: str, tmp_path: Path) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)
    monkeypatch.setenv("MEDATLAS_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("MEDATLAS_AI_PROVIDER", "replay")


def test_the_command_prints_counts_and_rates_and_no_words(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    golden_path = EVALUATION_DIR / "synthetic-seed1-6x4-noise0.json"
    assert main(["eval", "retrieval", "--golden-file", str(golden_path)]) == 0
    out = capsys.readouterr().out
    assert "retrieval baseline: synthetic-seed1-6x4-noise0 v1 (24 documents, 140 passages" in out
    assert "mode phrase" in out
    assert "mode words" in out
    assert "recall@5 0.995" in out
    golden = golden_eval.read_golden_file(golden_path)
    words = {w for d in golden.documents for item in d.expected for w in item.condition.split()}
    leaked = {w for w in words if len(w) > 6 and w.lower() in out.lower()}
    assert not leaked, "the report must hold counts and rates, never the words of a note"
    # asking again finds the batch and changes nothing
    assert main(["eval", "retrieval", "--golden-file", str(golden_path)]) == 0
    assert capsys.readouterr().out == out


def test_the_command_refuses_a_dataset_that_is_not_a_generated_one(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["eval", "retrieval", "--golden-file", str(golden_eval.GOLDEN_FILE)]) == 1
    assert "not a generated one" in capsys.readouterr().err
