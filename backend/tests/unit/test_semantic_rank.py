"""Similarity and order of a semantic scan (ADR-0025 D6; P-09, P-14, P-16). No database.

The rows are built by hand, or from the fake embedder's vectors, and handed over in batches as the
scan's cursor would hand them over.
"""

import math
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings
from medatlas.search.service.semantic_rank import StoredVectorError, cosine, rank
from medatlas.search.type.embedding import SCAN_BATCH_SIZE, SIMILARITY_DECIMALS
from medatlas.search.type.semantic import ScanRow

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def uid(n: int) -> UUID:
    return UUID(int=n)


def row(
    n: int,
    vector: tuple[float, ...] = (1.0, 0.0),
    *,
    created: int = 0,
    version: int = 1,
    ordinal: int = 0,
    start: int = 0,
    digest: str = "a" * 64,
) -> ScanRow:
    return ScanRow(
        chunk_id=uid(n),
        vector=vector,
        created_at=T0 + timedelta(days=created),
        version_number=version,
        segment_ordinal=ordinal,
        start_offset=start,
        content_hash=digest,
    )


def ranked(
    query: tuple[float, ...], rows: list[ScanRow], size: int = 500
) -> list[tuple[int, float]]:
    batches = [rows[i : i + size] for i in range(0, len(rows), size)]
    return [(result.chunk_id.int, result.similarity) for result in rank(query, batches)]


# --- the similarity -------------------------------------------------------------------------------


def test_the_cosine_of_known_vectors() -> None:
    assert ranked((1.0, 0.0), [row(1, (1.0, 0.0))]) == [(1, 1.0)]
    assert ranked((1.0, 0.0), [row(1, (-2.0, 0.0))]) == [(1, -1.0)]
    assert ranked((1.0, 0.0), [row(1, (0.0, 5.0))]) == [(1, 0.0)]
    assert ranked((3.0, 4.0), [row(1, (4.0, 3.0))]) == [(1, 0.96)]


def test_the_similarity_is_rounded_to_six_decimals_with_pythons_round() -> None:
    assert SIMILARITY_DECIMALS == 6
    expected = round(1 / math.sqrt(2), 6)
    assert expected == 0.707107
    assert ranked((1.0, 0.0), [row(1, (1.0, 1.0))]) == [(1, expected)]


def test_the_cosine_uses_fsum_and_sqrt_of_fsum() -> None:
    query, vector = (0.1, 0.2, 0.3), (0.4, 0.5, 0.6)
    norm = math.sqrt(math.fsum(x * x for x in query))
    other = math.sqrt(math.fsum(x * x for x in vector))
    expected = math.fsum(a * b for a, b in zip(query, vector, strict=True)) / (norm * other)
    assert cosine(query, norm, vector) == expected


def test_a_tiny_negative_cosine_rounds_to_negative_zero_and_equals_zero() -> None:
    # round() does that; the value is not altered and takes part in the order as zero.
    result = ranked((1.0, 0.0), [row(1, (-1e-9, 1.0)), row(2, (0.0, 1.0))])
    assert [similarity for _, similarity in result] == [0.0, 0.0]
    assert [n for n, _ in result] == [1, 2]  # equal, so ordered by the keys, then by chunk id


def test_vectors_at_the_edges_of_the_band_compare_without_overflow() -> None:
    high, low = 1e100, 1e-100
    assert ranked((high, 0.0), [row(1, (high, 0.0)), row(2, (0.0, high))]) == [(1, 1.0), (2, 0.0)]
    assert ranked((low, 0.0), [row(1, (low, 0.0)), row(2, (low, low))]) == [(1, 1.0), (2, 0.707107)]


# --- the order ------------------------------------------------------------------------------------


def test_the_higher_similarity_comes_first() -> None:
    rows = [row(1, (0.0, 1.0)), row(2, (1.0, 1.0)), row(3, (1.0, 0.0)), row(4, (-1.0, 0.0))]
    assert [n for n, _ in ranked((1.0, 0.0), rows)] == [3, 2, 1, 4]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ({"created": 1}, {"created": 2}),
        ({"version": 1}, {"version": 2}),
        ({"ordinal": 1}, {"ordinal": 2}),
        ({"start": 5}, {"start": 9}),
        ({"digest": "0" * 64}, {"digest": "f" * 64}),
        ({}, {}),  # equal keys: the chunk id
    ],
    ids=["created_at", "version_number", "ordinal", "start_offset", "content_hash", "chunk id"],
)
def test_equal_similarities_are_ordered_by_the_keys_ascending_one_at_a_time(
    first: dict[str, object], second: dict[str, object]
) -> None:
    low = row(1, **first)  # type: ignore[arg-type]
    high = row(2, **second)  # type: ignore[arg-type]
    for rows in ([low, high], [high, low]):
        assert [n for n, _ in ranked((1.0, 0.0), rows)] == [1, 2]


# Each key, in the order of ADR-0024 D5 as amended, with a smaller and a larger value.
KEYS: list[tuple[str, object, object]] = [
    ("created", 0, 9),
    ("version", 1, 9),
    ("ordinal", 0, 9),
    ("start", 0, 99),
    ("digest", "0" * 64, "f" * 64),
]


@pytest.mark.parametrize("position", range(len(KEYS)))
def test_an_earlier_key_decides_before_every_later_key(position: int) -> None:
    # `first` is smaller in key `position` and larger in every later key, so it must still win.
    name, small, large = KEYS[position]
    first: dict[str, object] = {name: small}
    second: dict[str, object] = {name: large}
    for later, _, bigger in KEYS[position + 1 :]:
        first[later] = bigger
    # keys before `position` are equal in both rows (the defaults of `row`)
    for rows in ([row(2, **second), row(1, **first)], [row(1, **first), row(2, **second)]):  # type: ignore[arg-type]
        assert [n for n, _ in ranked((1.0, 0.0), rows)] == [1, 2]


def test_the_similarity_decides_before_every_key() -> None:
    worse_with_better_keys = row(1, (0.0, 1.0), created=0)
    better_with_worse_keys = row(2, (1.0, 0.0), created=99)
    assert [n for n, _ in ranked((1.0, 0.0), [worse_with_better_keys, better_with_worse_keys])] == [
        2,
        1,
    ]


def test_a_difference_below_the_sixth_decimal_is_a_tie_decided_by_the_keys() -> None:
    near, nearer = row(1, (1.0, 1e-8), created=5), row(2, (1.0, 1e-9), created=1)
    result = ranked((1.0, 0.0), [near, nearer])
    assert [similarity for _, similarity in result] == [1.0, 1.0]
    assert [n for n, _ in result] == [2, 1]


def test_an_empty_scan_ranks_nothing() -> None:
    assert rank((1.0, 0.0), []) == []
    assert rank((1.0, 0.0), [[]]) == []


# --- the batch size changes nothing (P-16) ----------------------------------------------------


def test_the_scan_batch_size_is_a_fixed_positive_number() -> None:
    assert isinstance(SCAN_BATCH_SIZE, int)
    assert SCAN_BATCH_SIZE > 0


def test_the_order_is_the_same_for_every_way_of_splitting_the_rows_into_batches() -> None:
    embedder = FakeEmbedder()
    texts = [f"passage {n} about fever and cough" for n in range(40)] + ["chest pain", "oedema"]
    reply = embedder.embed(EmbeddingRequest(texts=tuple(texts)))
    assert isinstance(reply, Embeddings)
    vectors = reply.vectors
    rows = [
        row(n + 1, vector, created=n % 3, version=n % 2, ordinal=n % 5, start=n)
        for n, vector in enumerate(vectors)
    ]
    rows = rows[::2] + rows[1::2]  # not the order of the keys
    query = vectors[-2]
    baseline = ranked(query, rows, size=SCAN_BATCH_SIZE)
    assert len(baseline) == len(texts)
    for size in (1, 2, 3, 7, 41, 42, 43, 1000):
        assert ranked(query, rows, size=size) == baseline, size
    # the same rows in another order give the same answer: the order is a property of the data
    assert ranked(query, list(reversed(rows))) == baseline


# --- a stored vector that cannot be compared fails the scan (D6, P-14) -----------------------


@pytest.mark.parametrize(
    ("vector", "check"),
    [
        ((1.0,), "dimension"),
        ((1.0, 0.0, 0.0), "dimension"),
        ((), "dimension"),
        ((0.0, 0.0), "norm"),
        ((1e-101, 0.0), "norm"),
        ((1e101, 0.0), "norm"),
        ((float("nan"), 1.0), "norm"),
        ((float("inf"), 1.0), "norm"),
    ],
)
def test_a_stored_vector_that_fails_a_check_fails_the_whole_scan(
    vector: tuple[float, ...], check: str
) -> None:
    rows = [row(1, (1.0, 0.0)), row(2, vector), row(3, (0.0, 1.0))]
    with pytest.raises(StoredVectorError) as error:
        rank((1.0, 0.0), [rows])
    assert error.value.check == check
    assert error.value.chunk_id == uid(2)
    # the message names the chunk and the check, and carries no value of the vector
    assert str(error.value) == f"a stored vector failed the {check} check (chunk {uid(2)})"


def test_a_bad_vector_in_a_later_batch_still_fails_and_nothing_is_returned() -> None:
    batches = [[row(1, (1.0, 0.0))], [row(2, (0.0, 0.0))]]
    with pytest.raises(StoredVectorError):
        rank((1.0, 0.0), batches)


@pytest.mark.parametrize("query", [(0.0, 0.0), (1e-101, 0.0), (1e101, 0.0), (float("nan"), 1.0)])
def test_a_query_vector_outside_the_band_is_a_mistake_of_the_caller(
    query: tuple[float, ...],
) -> None:
    with pytest.raises(ValueError, match="norm band"):
        rank(query, [[row(1)]])
