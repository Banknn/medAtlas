"""The M12 comparison over a real database: the frozen set is asked of the three methods.

It generates a dataset's batch, prepares and embeds it with the real stages and the test-only
embedder, and runs `comparison.compare` with the frozen queries and a small number of permutations
(the production count is the CLI's). What is checked is the wiring: the frozen resolution is what
the database holds, the values are those of `retrieval_eval`'s own scoring, the run is the same
every time, and the report holds no words. What the numbers mean is not checked here, and is not
claimed.
"""

from pathlib import Path

import pytest

from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.document.client.blob_store import BlobStore
from medatlas.evaluation.service import chance, comparison, retrieval_eval
from medatlas.evaluation.service.comparison import FROZEN_FILES, METHODS, Frozen
from medatlas.evaluation.type.comparison import METRICS, ComparisonError, ComparisonReport
from medatlas.evaluation.type.retrieval import LabelledQuery, Place
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenFile
from medatlas.fact.service.proposal_key import normalise
from medatlas.platform.actor import get_actor
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.search.service import preparation
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.type.generator import parameters_of_dataset
from tests.db.test_retrieval_eval import _subjects_of

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
DATASETS = ("synthetic-seed1-6x4-noise0", "synthetic-seed1-6x4-noise3")
DRAWS = 40  # the frozen count is 10,000; the wiring does not need it


def prepared(name: str, db: Database, store: BlobStore) -> tuple[GoldenFile, list]:  # type: ignore[type-arg]
    golden = golden_eval.read_golden_file(EVALUATION_DIR / f"{name}.json")
    parameters = parameters_of_dataset(golden.name, purpose="evaluation")
    assert parameters is not None
    made = batch_service.generate_batch(
        db, store, get_actor(), parameters, max_bytes=Settings.from_env().max_upload_bytes
    )
    subjects = _subjects_of(db, made.batch.id)
    preparation.prepare(db, store, subjects, embedder=FakeEmbedder())
    return golden, subjects


def run(
    name: str, db: Database, store: BlobStore, frozen: Frozen
) -> tuple[ComparisonReport, GoldenFile, list]:  # type: ignore[type-arg]
    golden, subjects = prepared(name, db, store)
    digest = frozen.check_dataset(golden, EVALUATION_DIR / f"{name}.json")
    report = comparison.compare(
        db,
        subjects,
        golden,
        frozen,
        dataset_sha256=digest,
        embedder=FakeEmbedder(),
        draws=DRAWS,
        escalate=False,
    )
    return report, golden, subjects


@pytest.mark.parametrize("name", DATASETS)
def test_the_frozen_set_is_asked_and_the_frozen_resolution_is_what_the_database_holds(
    name: str, db: Database, store: BlobStore
) -> None:
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    report, _, _ = run(name, db, store, frozen)
    resolved = frozen.resolution_of(name)
    scored = [q["id"] for q in frozen.queries if q["class"] != "absent_concept"]
    assert report.passages == next(
        d["passages"] for d in frozen.resolution["datasets"] if d["dataset"] == name
    )
    assert set(report.dropped) == {i for i in scored if resolved[i]["dropped"]}
    assert [q.ident for q in report.queries] == [i for i in scored if i not in report.dropped]
    for row in report.queries:
        assert (row.places, row.relevant_passages) == (
            resolved[row.ident]["places"],
            resolved[row.ident]["relevant_passages"],
        )
    assert [a.ident for a in report.absent] == [
        q["id"] for q in frozen.queries if q["class"] == "absent_concept"
    ]
    assert report.draws == DRAWS
    assert report.escalated is False
    assert report.frozen == frozen.hashes


@pytest.mark.parametrize("name", DATASETS)
def test_every_cell_has_the_three_methods_a_band_and_a_position_for_each(
    name: str, db: Database, store: BlobStore
) -> None:
    report, _, _ = run(name, db, store, Frozen(EVALUATION_DIR / FROZEN_FILES[0]))
    assert report.classes
    by_id = {q.ident: q for q in report.queries}
    for row in report.classes:
        for cell in row.cells:
            assert [c.metric for c in row.cells] == list(METRICS)
            # the chance value of a cell is the mean of its queries' exact expected values
            exact = [by_id[i].exact for i in row.queries]
            expected = {
                "recall@1": [e.recall[1] for e in exact],
                "recall@5": [e.recall[5] for e in exact],
                "recall@10": [e.recall[10] for e in exact],
                "mrr": [e.mrr for e in exact],
            }[cell.metric]
            assert cell.chance == sum(expected) / len(expected)
            assert set(cell.values) == set(cell.positions) == set(METHODS)
            assert 0 <= cell.band.lower <= cell.band.upper <= 1
            assert 0 <= cell.chance <= 1
            for method in METHODS:
                assert 0 <= cell.values[method] <= 1
                assert cell.positions[method] == chance.position(cell.values[method], cell.band)
            for a, b in cell.beats:
                assert chance.beats(cell.values[a], cell.values[b], cell.band)
        assert set(row.no_hit) == set(METHODS)
        assert all(0 <= n <= len(row.queries) for n in row.no_hit.values())
        assert row.expected_no_hit == pytest.approx(
            sum(float(by_id[i].exact.no_hit) for i in row.queries)
        )


@pytest.mark.parametrize("name", DATASETS[:1])
def test_a_methods_values_are_those_of_the_retrieval_evaluations_own_scoring(
    name: str, db: Database, store: BlobStore
) -> None:
    """The comparison scores a ranked list with `chance.metrics_of_order`; this asks the same
    method again and scores the same list with `retrieval_eval.score_query`: they must agree."""
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    report, golden, subjects = run(name, db, store, frozen)
    key_of = retrieval_eval.documents_by_key(db, subjects, golden)
    statements = comparison.statements_of(golden)
    queries = {q["id"]: q for q in frozen.queries}
    checked = 0
    for row in report.queries[:8]:
        query = queries[row.ident]
        quotes = statements[normalise(query["target"]["term"])]
        relevant = {Place(doc, path): tuple(ranges) for (doc, path), ranges in quotes.items()}
        labelled = LabelledQuery(kind="conditions", words=query["text"], relevant=relevant)
        for method in METHODS:
            hits = retrieval_eval.ask(db, subjects, query["text"], method, FakeEmbedder())
            score = retrieval_eval.score_query(
                labelled,
                [
                    (
                        Place(key_of[h.document.version_id], h.segment_path),
                        h.start_offset,
                        h.end_offset,
                    )
                    for h in hits
                ],
            )
            for k in (1, 5, 10):
                assert float(row.values[method][f"recall@{k}"]) == pytest.approx(
                    score.found_at[k] / min(len(relevant), k)
                )
            assert float(row.values[method]["mrr"]) == pytest.approx(
                1 / score.first_rank if score.first_rank else 0.0
            )
            assert row.first_rank[method] == score.first_rank
            checked += 1
    assert checked == 8 * len(METHODS)


@pytest.mark.parametrize("name", DATASETS[:1])
def test_the_same_database_gives_the_same_report_every_time(
    name: str, db: Database, store: BlobStore
) -> None:
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    first, golden, subjects = run(name, db, store, frozen)
    again = comparison.compare(
        db,
        subjects,
        golden,
        frozen,
        dataset_sha256=first.dataset_sha256,
        embedder=FakeEmbedder(),
        draws=DRAWS,
        escalate=False,
    )
    assert again == first
    assert comparison.format_comparison(again) == comparison.format_comparison(first)


@pytest.mark.parametrize("name", DATASETS[:1])
def test_the_report_holds_counts_rates_and_identifiers_and_no_words(
    name: str, db: Database, store: BlobStore
) -> None:
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    report, golden, _ = run(name, db, store, frozen)
    text = "\n".join(comparison.format_comparison(report)).lower()
    for query in frozen.queries:
        for words in (query["text"], (query["target"] or {}).get("term", "")):
            if len(words) >= 6:  # short ones ("htn", "uti") can sit inside any other token
                assert words.lower() not in text, words
    for document in golden.documents:
        for item in golden_eval.keyed_items(document):
            if len(item.words) >= 8:
                assert item.words.lower() not in text
    assert "strata: unavailable" in text
    assert "never relevance" in text


def test_a_frozen_resolution_that_the_database_does_not_hold_stops_the_run(
    db: Database, store: BlobStore
) -> None:
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    golden, subjects = prepared(DATASETS[0], db, store)
    digest = frozen.check_dataset(golden, EVALUATION_DIR / f"{DATASETS[0]}.json")
    entry = next(d for d in frozen.resolution["datasets"] if d["dataset"] == DATASETS[0])
    first = next(q for q in entry["queries"] if q["relevant_in_each_place"])
    first["relevant_in_each_place"][0][2] += 1  # one more relevant passage than the database has
    with pytest.raises(ComparisonError, match="not what the database holds"):
        comparison.compare(
            db,
            subjects,
            golden,
            frozen,
            dataset_sha256=digest,
            embedder=FakeEmbedder(),
            draws=DRAWS,
        )
