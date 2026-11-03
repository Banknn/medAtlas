"""Semantic and hybrid search across subjects, against a real database (ADR-0025 D9; 6.38, 6.39).

`multi_subject_search` is for the retrieval evaluation, and it must answer, for the subjects of a
batch, what the one-subject services answer for each of them. The passages are built by hand, in
documents created on known days, with the vector and the text a test chooses, and the phrase is
embedded by a stand-in that always gives the same vector, so every rank is known. The tests compare
the two services on the same data (the parity property), check the merge and the fusion of several
subjects against plain fractions, and check what the one-subject tests already check of the
snapshot, the failure of a bad vector, and the ties.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from psycopg import Connection as PsycopgConnection
from psycopg.rows import DictRow

from medatlas.platform.db import Database
from medatlas.search.repo import passage_search_repo
from medatlas.search.service import (
    hybrid_service,
    multi_subject_search,
    search_service,
    semantic_service,
)
from medatlas.search.service.semantic_rank import StoredVectorError
from medatlas.search.type.hybrid import FUSION_DEPTH, HybridHit
from medatlas.search.type.search import PassageHit, SearchFilters
from tests.conftest import temporary_database
from tests.db.helpers import new_subject
from tests.db.semantic_helpers import Added, add_version
from tests.db.test_hybrid_service import FixedQuery, oracle

Spec = tuple[str, tuple[float, float, float]]

# The phrase "alpha" is in three of the six passages. The query vector is (1, 0, 0), so the
# similarities are 1.0, 0.894427, 0.707107, 0.447214, 0.0, and -1.0, in the order of the comments.
SPECS: list[tuple[int, str, tuple[float, float, float]]] = [
    (0, "alpha one", (0.0, 1.0, 0.0)),  # keyword 1; similarity 0.0
    (1, "alpha two", (1.0, 1.0, 0.0)),  # keyword 2; similarity 0.707107
    (0, "beta three", (1.0, 0.0, 0.0)),  # similarity 1.0
    (1, "alpha four", (-1.0, 0.0, 0.0)),  # keyword 3; similarity -1.0
    (0, "gamma five", (1.0, 0.5, 0.0)),  # similarity 0.894427
    (1, "delta six", (0.5, 1.0, 0.0)),  # similarity 0.447214
]
BY_MEANING = ["beta three", "gamma five", "alpha two", "delta six", "alpha one", "alpha four"]


@pytest.fixture
def world(db: Database) -> tuple[list[UUID], list[Added]]:
    """Two subjects and six documents, one passage each, created one day after the last."""
    with db.transaction() as conn:
        subjects = [new_subject(conn), new_subject(conn)]
        made = [
            add_version(
                conn, subjects[which], texts=(text,), vectors=(list(vector),), document_created=day
            )
            for day, (which, text, vector) in enumerate(SPECS)
        ]
    return subjects, made


def flat(hit: PassageHit) -> tuple[Any, ...]:
    return (
        hit.chunk_id,
        hit.score,
        hit.text,
        hit.segment_path,
        hit.start_offset,
        hit.end_offset,
        hit.highlights,
        hit.matched_terms,
    )


def flat_hybrid(hit: HybridHit) -> tuple[Any, ...]:
    return (*flat(hit.passage), hit.score, hit.contributions)


def meaning(db: Database, subjects: list[UUID], phrase: str = "alpha") -> list[PassageHit]:
    found = multi_subject_search.search_subjects_by_meaning(
        db, subjects, phrase, limit=FUSION_DEPTH, embedder=FixedQuery()
    )
    return found.items


# --- parity with the one-subject services ---------------------------------------------------------


def test_a_list_of_one_subject_answers_as_the_one_subject_semantic_search(
    db: Database, world: tuple[list[UUID], list[Added]]
) -> None:
    subjects, _ = world
    for subject in subjects:
        one = semantic_service.search_subject_by_meaning(
            db, subject, "alpha", filters=SearchFilters(), limit=10, embedder=FixedQuery()
        )
        many = multi_subject_search.search_subjects_by_meaning(
            db, [subject], "alpha", limit=10, embedder=FixedQuery()
        )
        assert [flat(h) for h in many.items] == [flat(h) for h in one.passages.items]
        assert many.total == one.passages.total == 3


def test_a_list_of_one_subject_answers_as_the_one_subject_hybrid_search(
    db: Database, world: tuple[list[UUID], list[Added]]
) -> None:
    subjects, _ = world
    for subject in subjects:
        one = hybrid_service.search_subject_hybrid(
            db, subject, "alpha", filters=SearchFilters(), limit=10, embedder=FixedQuery()
        )
        many = multi_subject_search.search_subjects_hybrid(
            db, [subject], "alpha", limit=10, embedder=FixedQuery()
        )
        assert [flat_hybrid(h) for h in many.items] == [flat_hybrid(h) for h in one.items]
        assert many.total == one.total


# --- several subjects: the merge, and the fusion --------------------------------------------------


def test_the_semantic_order_of_several_subjects_is_the_merge_of_their_one_subject_rankings(
    db: Database, world: tuple[list[UUID], list[Added]]
) -> None:
    subjects, _ = world
    alone = [
        hit
        for subject in subjects
        for hit in semantic_service.search_subject_by_meaning(
            db, subject, "alpha", filters=SearchFilters(), limit=10, embedder=FixedQuery()
        ).passages.items
    ]
    merged = sorted(alone, key=lambda hit: -hit.score)  # the similarities are all different
    together = multi_subject_search.search_subjects_by_meaning(
        db, subjects, "alpha", limit=10, embedder=FixedQuery()
    )
    assert [h.chunk_id for h in together.items] == [h.chunk_id for h in merged]
    assert [h.text for h in together.items] == BY_MEANING
    assert together.total == 6


def test_the_hybrid_answer_of_several_subjects_is_the_fusion_of_their_two_lists(
    db: Database, world: tuple[list[UUID], list[Added]]
) -> None:
    subjects, made = world
    keyword = [
        (h.chunk_id, h.score)
        for h in search_service.search_passages(db, subjects, "alpha", limit=FUSION_DEPTH).items
    ]
    ranked = [(h.chunk_id, h.score) for h in meaning(db, subjects)]
    expected = oracle(keyword, ranked, [a.chunk_ids[0] for a in made])
    found = multi_subject_search.search_subjects_hybrid(
        db, subjects, "alpha", limit=10, embedder=FixedQuery()
    )
    assert [(h.passage.chunk_id, h.score) for h in found.items] == [
        (chunk, float(total)) for chunk, total in expected
    ]
    assert found.total == len(expected) == 6
    assert len(keyword) == 3
    assert [c.method for c in found.items[0].contributions] == ["keyword", "semantic"]


# --- the embedder is called once per query, outside any transaction (ADR-0014) --------------------


@pytest.mark.parametrize("which", ["semantic", "hybrid"])
def test_the_embedder_is_called_once_per_query_and_outside_every_transaction(
    db: Database, world: tuple[list[UUID], list[Added]], which: str
) -> None:
    subjects, _ = world
    search: Callable[..., Any] = (
        multi_subject_search.search_subjects_by_meaning
        if which == "semantic"
        else multi_subject_search.search_subjects_hybrid
    )
    embedder = FixedQuery()
    search(db, subjects, "alpha", limit=10, embedder=embedder)
    assert embedder.calls == [("alpha",)]
    assert embedder.open_transactions == [0]


# --- the consistent read -------------------------------------------------------------------------


def test_the_two_halves_of_the_hybrid_search_read_one_snapshot_while_another_session_commits(
    db: Database,
    world: tuple[list[UUID], list[Added]],
    conn: PsycopgConnection[DictRow],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subjects, _ = world
    real_search = passage_search_repo.search
    committed: list[Added] = []

    def search_then_commit(*args: Any, **kwargs: Any) -> Any:
        rows = real_search(*args, **kwargs)
        # After the keyword half and before the semantic scan, another session commits a passage
        # that matches the words and is embedded. One snapshot sees it in neither half.
        committed.append(
            add_version(
                conn,
                subjects[0],
                texts=("alpha late",),
                vectors=([1.0, 0.0, 0.0],),
                document_created=50,
            )
        )
        return rows

    monkeypatch.setattr(passage_search_repo, "search", search_then_commit)
    during = multi_subject_search.search_subjects_hybrid(
        db, subjects, "alpha", limit=10, embedder=FixedQuery()
    )
    monkeypatch.undo()
    late_chunk = committed[0].chunk_ids[0]
    assert late_chunk not in {h.passage.chunk_id for h in during.items}
    assert during.total == 6
    after = multi_subject_search.search_subjects_hybrid(
        db, subjects, "alpha", limit=10, embedder=FixedQuery()
    )
    assert late_chunk in {h.passage.chunk_id for h in after.items}  # a new request sees it
    assert after.total == 7


# --- a stored vector that cannot be compared fails the request ------------------------------------


@pytest.mark.parametrize("which", ["semantic", "hybrid"])
def test_a_stored_vector_that_cannot_be_compared_fails_the_request_with_no_partial_answer(
    db: Database, which: str
) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        add_version(conn, subject, texts=("alpha fine",), vectors=([1.0, 0.0, 0.0],))
        bad = add_version(conn, subject, texts=("alpha short",), vectors=([1.0, 2.0],))
    search: Callable[..., Any] = (
        multi_subject_search.search_subjects_by_meaning
        if which == "semantic"
        else multi_subject_search.search_subjects_hybrid
    )
    with pytest.raises(StoredVectorError) as error:
        search(db, [subject], "alpha", limit=10, embedder=FixedQuery())
    assert (error.value.check, error.value.chunk_id) == ("dimension", bad.chunk_ids[0])


# --- ties: inside one database, and across two ---------------------------------------------------

# Six documents; `twin x` and `twin y` have the same vector, the same creation day, and the same
# bytes (so the same content hash), so they tie on every key before their own chunk id.
Tied = tuple[str, tuple[float, float, float], int, int, bytes | None]
TIED: list[Tied] = [
    ("alpha one", (0.0, 1.0, 0.0), 0, 0, None),
    ("alpha two", (1.0, 1.0, 0.0), 1, 1, None),
    ("beta three", (1.0, 0.0, 0.0), 0, 2, None),
    ("gamma five", (1.0, 0.5, 0.0), 0, 4, None),
    ("twin x", (0.5, 1.0, 0.0), 0, 6, b"the same bytes"),
    ("twin y", (0.5, 1.0, 0.0), 1, 6, b"the same bytes"),
]
APART = ["beta three", "gamma five", "alpha two", "alpha one"]  # the passages that do not tie


def load(db: Database, *, reverse: bool) -> list[UUID]:
    """The documents of TIED in a database, in the order given or the reverse of it."""
    with db.transaction() as conn:
        subjects = [new_subject(conn), new_subject(conn)]
        for text, vector, which, day, content in reversed(TIED) if reverse else TIED:
            add_version(
                conn,
                subjects[which],
                texts=(text,),
                vectors=(list(vector),),
                document_created=day,
                content=content,
            )
    return subjects


def answer(db: Database, subjects: list[UUID]) -> tuple[list[str], list[UUID]]:
    found = meaning(db, subjects)
    return [hit.text for hit in found], [hit.chunk_id for hit in found]


def test_a_complete_tie_is_decided_by_the_chunk_id_inside_one_database(db: Database) -> None:
    subjects = load(db, reverse=False)
    labels, ids = answer(db, subjects)
    assert [label for label in labels if not label.startswith("twin")] == APART
    assert {labels[3], labels[4]} == {"twin x", "twin y"}  # after the three that rank higher
    assert ids[3:5] == sorted(ids[3:5])  # the chunk id, ascending, and nothing else
    assert answer(db, subjects) == (labels, ids)  # the same query again, the same answer
    hybrid = multi_subject_search.search_subjects_hybrid(
        db, subjects, "alpha", limit=10, embedder=FixedQuery()
    )
    twins = [h.passage.chunk_id for h in hybrid.items if h.passage.text.startswith("twin")]
    assert twins == ids[3:5]


def test_across_two_databases_only_the_complete_tie_can_come_out_the_other_way_round(
    db: Database, migrated_template_name: str
) -> None:
    first_subjects = load(db, reverse=False)
    first, _ = answer(db, first_subjects)
    with temporary_database(template=migrated_template_name) as url:
        second_db = Database(url, max_size=4)
        second_db.open()
        try:
            second, _ = answer(second_db, load(second_db, reverse=True))
        finally:
            second_db.close()
    alone = [label for label in first if not label.startswith("twin")]
    assert alone == [label for label in second if not label.startswith("twin")] == APART
    assert {first[3], first[4]} == {second[3], second[4]} == {"twin x", "twin y"}
