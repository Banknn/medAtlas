"""The retrieval evaluation over a real database, and the recorded baseline (ADR-0024, D6).

The baseline test is the regression gate of M11: it generates the two committed datasets' batches,
parses and chunks them with the real stages, runs every labelled query through the real search, and
requires the numbers recorded in docs/EVALUATION.md. A change to the chunker, the index, or the
ranking that moves them must come with a deliberate update of both.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit
from uuid import UUID

import pytest

from medatlas.__main__ import main
from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.evaluation.service import retrieval_eval
from medatlas.evaluation.type.retrieval import Method, RetrievalEvalError
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenFile
from medatlas.platform import write_guard
from medatlas.platform.actor import get_actor
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.search.repo import semantic_multi_repo
from medatlas.search.service import embed_stage, multi_subject_search, preparation
from medatlas.subject.service import subject_service
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.type.generator import parameters_of_dataset
from tests.db.helpers import (
    new_chunk,
    new_chunk_run,
    new_embed_run,
    new_embedding,
    new_segment,
    new_subject,
)
from tests.db.processing_helpers import upload
from tests.db.search_helpers import make_subject
from tests.db.semantic_helpers import add_version, embed_in_another_session
from tests.db.test_hybrid_service import FixedQuery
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
    # The command writes, so it asks the write guard first (ADR-0025 D14). The guard accepts only
    # `medatlas_eval_*` databases and this harness makes `medatlas_test_<hex>`, so the test names
    # its own namespace; the denied list, the exact confirmation, and the storage rule stay.
    monkeypatch.setattr(write_guard, "EVALUATION_NAMESPACE", "medatlas_test_")
    monkeypatch.setenv(
        "MEDATLAS_CONFIRM_WRITE_TO_DATABASE", urlsplit(writable_database_url).path.lstrip("/")
    )
    # an absolute path inside the temporary directory, which is where pytest puts `tmp_path`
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


# --- semantic and hybrid search over the same data (S6, AR-3; planning records 6.38 and 6.39) -----

METHODS: tuple[Method, ...] = ("keyword", "semantic", "hybrid")
ASKED: list[tuple[Method, ...]] = [("semantic",), ("hybrid",), METHODS]


class OtherModel:
    """An embedder of another model: what it embeds is not what the fake's model is asked for."""

    name = "fake-embedding"
    model = "other-model@1"
    test_only = True

    def embed(self, request: EmbeddingRequest) -> Embeddings:
        return Embeddings(
            vectors=tuple((1.0, 0.0, 0.0) for _ in request.texts), model=self.model, dimension=3
        )


def _two_documents(db: Database, store: BlobStore) -> tuple[UUID, list[Document]]:
    """The two invented notes A and B of the scoring tests, uploaded for one subject."""
    subject = make_subject(db)
    documents = [
        upload(db, store, A.text.encode(), filename="a.txt", subject_id=subject),
        upload(db, store, B.text.encode(), filename="b.txt", subject_id=subject),
    ]
    return subject, documents


def _count(db: Database, sql: str) -> int:
    with db.transaction() as conn:
        row = conn.execute(sql).fetchone()
    assert row is not None
    return int(row["n"])


def _embed_runs(db: Database, version_id: UUID) -> list[tuple[str, str | None]]:
    """The status and the error code of each `embed` run of a version, oldest first."""
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT status, error_code FROM processing_run
            WHERE stage = 'embed' AND document_version_id = %s ORDER BY queued_at, id
            """,
            (version_id,),
        ).fetchall()
    return [(row["status"], row["error_code"]) for row in rows]


def _chunk_again(db: Database, version_id: UUID, texts: tuple[str, ...]) -> None:
    """A later succeeded chunk run of a version, embedded by the fake's model: its latest chunks."""
    with db.transaction() as conn:
        parse = conn.execute(
            "SELECT id FROM processing_run WHERE stage = 'parse' AND status = 'succeeded' "
            "AND document_version_id = %s",
            (version_id,),
        ).fetchone()
        assert parse is not None
        finished = datetime.now(UTC) + timedelta(days=1)
        run = new_chunk_run(
            conn,
            version_id,
            parse["id"],
            status="succeeded",
            component_version="2",
            started_at=finished - timedelta(minutes=1),
            finished_at=finished,
        )
        embed = new_embed_run(conn, version_id, run, status="succeeded")
        for index, text in enumerate(texts):
            segment = new_segment(
                conn,
                version_id,
                parse["id"],
                ordinal=100 + index,
                path=f"p{100 + index}",
                text=text,
            )
            chunk = new_chunk(conn, run, version_id, parse["id"], segment, text=text)
            vector: list[float | None] = [1.0, *([0.0] * 255)]
            new_embedding(conn, embed, chunk, run, vector=vector, model=FakeEmbedder().model)


def test_three_methods_are_asked_of_the_same_prepared_passages_and_keyword_is_unchanged(
    db: Database, store: BlobStore
) -> None:
    subject, _ = _two_documents(db, store)
    preparation.prepare(db, store, [subject], embedder=FakeEmbedder())
    keyword_only = retrieval_eval.evaluate(db, [subject], _golden(A, B))
    three = retrieval_eval.evaluate(
        db, [subject], _golden(A, B), methods=METHODS, embedder=FakeEmbedder()
    )
    assert [(m.method, m.mode) for m in three.modes] == [
        ("keyword", "phrase"),
        ("keyword", "words"),
        ("semantic", "words"),
        ("hybrid", "words"),
    ]
    assert [m for m in three.modes if m.method == "keyword"] == list(keyword_only.modes)
    assert all(m.overall.queries == 2 for m in three.modes)
    assert three.passages == three.embedded_passages == keyword_only.passages == 4
    assert three.embedder_model == FakeEmbedder().model


def test_preparing_with_an_embedder_embeds_every_passage_once_and_a_second_call_queues_nothing(
    db: Database, store: BlobStore
) -> None:
    subject, documents = _two_documents(db, store)
    preparation.prepare(db, store, [subject], embedder=FakeEmbedder())
    coverage = multi_subject_search.coverage_of(db, [subject], FakeEmbedder())
    assert (coverage.embedded, coverage.not_embedded) == (4, 0)
    for document in documents:  # a fresh database: nothing older, so no run is failed
        assert _embed_runs(db, document.latest_version.id) == [("succeeded", None)]
    runs = _count(db, "SELECT count(*) AS n FROM processing_run")
    preparation.prepare(db, store, [subject], embedder=FakeEmbedder())
    assert _count(db, "SELECT count(*) AS n FROM processing_run") == runs


def test_semantic_and_hybrid_runs_are_refused_when_a_passage_is_not_embedded_by_the_model(
    db: Database, store: BlobStore
) -> None:
    subject, _ = _two_documents(db, store)
    preparation.prepare(db, store, [subject])  # keyword search needs nothing more
    for methods in ASKED:
        with pytest.raises(RetrievalEvalError, match="not all embedded"):
            retrieval_eval.evaluate(
                db, [subject], _golden(A, B), methods=methods, embedder=FakeEmbedder()
            )
    assert retrieval_eval.evaluate(db, [subject], _golden(A, B)).passages == 4  # keyword still runs
    preparation.prepare(db, store, [subject], embedder=OtherModel())  # embedded, by another model
    with pytest.raises(RetrievalEvalError, match="not all embedded"):
        retrieval_eval.evaluate(
            db, [subject], _golden(A, B), methods=("semantic",), embedder=FakeEmbedder()
        )


def test_the_count_the_coverage_and_the_scan_are_one_population_until_a_version_is_chunked_twice(
    db: Database, store: BlobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    subject, documents = _two_documents(db, store)
    preparation.prepare(db, store, [subject], embedder=FakeEmbedder())
    versions = [document.latest_version.id for document in documents]
    latest_chunks = """
        SELECT count(*) AS n FROM text_chunk AS c
        WHERE c.processing_run_id IN (
            SELECT DISTINCT ON (r.document_version_id) r.id FROM processing_run AS r
            WHERE r.stage = 'chunk' AND r.status = 'succeeded'
            ORDER BY r.document_version_id, r.finished_at DESC, r.id DESC
        )
    """

    def population() -> tuple[int, int, int, int]:
        coverage = multi_subject_search.coverage_of(db, [subject], FakeEmbedder())
        with db.transaction() as conn:
            scanned = sum(
                len(batch)
                for batch in semantic_multi_repo.scan_subjects(
                    conn,
                    subject_ids=[subject],
                    model=FakeEmbedder().model,
                    document_types=None,
                    date_from=None,
                    date_to=None,
                )
            )
        assert coverage.not_embedded == 0
        return (
            retrieval_eval._passage_count(db, versions),
            coverage.embedded,
            scanned,
            _count(db, latest_chunks),
        )

    assert population() == (4, 4, 4, 4)  # one chunk run per version: one population

    _chunk_again(db, versions[0], ("again one", "again two"))
    counted, embedded, scanned, latest = population()
    assert (embedded, scanned, latest) == (4, 4, 4)  # what the methods are asked about
    assert counted == 6  # what the report counts: the first run's chunks too

    asked: list[str] = []

    def spy(*_args: object) -> list[object]:
        asked.append("a query was asked")
        return []

    monkeypatch.setattr(retrieval_eval, "_passages", spy)
    for methods in ASKED:
        with pytest.raises(RetrievalEvalError, match="not the passages"):
            retrieval_eval.evaluate(
                db, [subject], _golden(A, B), methods=methods, embedder=FakeEmbedder()
            )
    assert asked == []  # refused before any query, and nothing fell back to keyword search
    monkeypatch.undo()
    assert retrieval_eval.evaluate(db, [subject], _golden(A, B)).passages == 6  # keyword runs


def test_a_drain_with_no_embed_handler_fails_an_older_queued_embed_run_and_the_next_replaces_it(
    db: Database, store: BlobStore
) -> None:
    """The worker's behaviour, which is kept (planning records 6.38): `run_next` claims the oldest
    queued run of any stage, and a run whose stage has no handler is failed `component_unavailable`
    and not retried. The embed run an interrupted command left is therefore failed by the first
    drain of the next one, and `start_embed` queues a new run, which the last drain runs."""
    subject, documents = _two_documents(db, store)
    preparation.prepare(db, store, [subject])  # parse and chunk; nothing is embedded
    older, other = documents
    embed_stage.start_embed(db, older.id, older.latest_version.id, FakeEmbedder())
    assert _embed_runs(db, older.latest_version.id) == [("queued", None)]  # nothing drains it

    preparation.prepare(db, store, [subject], embedder=FakeEmbedder())

    assert _embed_runs(db, older.latest_version.id) == [
        ("failed", "component_unavailable"),  # not retried: the error is not retryable
        ("succeeded", None),  # the one `start_embed` queued, since a failed run does not count
    ]
    assert _embed_runs(db, other.latest_version.id) == [("succeeded", None)]
    coverage = multi_subject_search.coverage_of(db, [subject], FakeEmbedder())
    assert (coverage.embedded, coverage.not_embedded) == (4, 0)
    not_once = """
        SELECT count(*) AS n FROM text_chunk AS c WHERE (
            SELECT count(*) FROM embedding AS e
            JOIN processing_run AS r ON r.id = e.processing_run_id
            WHERE e.text_chunk_id = c.id AND r.status = 'succeeded'
        ) <> 1
    """
    assert _count(db, not_once) == 0  # every chunk has one embedding, from a succeeded run
    retrieval_eval.evaluate(
        db, [subject], _golden(A, B), methods=METHODS, embedder=FakeEmbedder()
    )  # and the evaluation is accepted


def test_the_coverage_and_a_later_search_do_not_share_a_snapshot(
    db: Database, writable_database_url: str
) -> None:
    """This documents a limitation of the design and is not a guard (planning record 6.39): the
    coverage check and each search read in transactions of their own, so a writer that commits
    between them is seen by the search and was not seen by the coverage. The evaluation therefore
    runs against a database that no one else writes to, which the operator guarantees. (What one
    search reads once it has begun its consistent read is tested in test_multi_subject_search.)"""
    with db.transaction() as conn:
        subject = new_subject(conn)
        waiting = add_version(
            conn, subject, texts=("waiting",), vectors=([1.0, 0.0, 0.0],), embed=None
        )
    embedder = FixedQuery()
    before = multi_subject_search.coverage_of(db, [subject], embedder)
    embed_in_another_session(
        writable_database_url, waiting.version_id, waiting.chunk_run_id, waiting.chunk_ids[0]
    )
    found = multi_subject_search.search_subjects_by_meaning(
        db, [subject], "waiting", limit=10, embedder=embedder
    )
    assert (before.embedded, before.not_embedded) == (0, 1)
    assert [hit.chunk_id for hit in found.items] == [waiting.chunk_ids[0]]
