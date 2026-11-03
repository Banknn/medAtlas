"""The accepted checks of an embedder's reply (ADR-0014 amendment, item 3), one failure at a time.

A reply is untrusted: these tests build replies that an adapter could give, and expect the first
accepted check that each fails. The bounds of the dimension (P-08) are not checked, and a test
says so. The norm band is P-14, decided by the owner on 2026-11-02.
"""

from typing import Any, cast

import pytest

from medatlas.ai.service.embedding_check import NORM_HIGH, NORM_LOW, check_reply, norm_in_band
from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings, ReplyCheck

REQUEST = EmbeddingRequest(texts=("first", "second"))
MODEL = "test-model@1"
GOOD: tuple[tuple[float, ...], ...] = ((1.0, 2.0), (3.0, 0.0))


def reply(
    vectors: Any = GOOD, *, model: str = MODEL, dimension: Any = 2, tokens: int | None = None
) -> Embeddings:
    """A reply, with whatever types the test wants: an adapter is not trusted to keep them."""
    return Embeddings(
        vectors=cast(Any, vectors), model=model, dimension=cast(Any, dimension), input_tokens=tokens
    )


def check(embeddings: Embeddings, *, dimension: int | None = None) -> ReplyCheck | None:
    return check_reply(REQUEST, embeddings, model=MODEL, dimension=dimension)


def test_a_reply_that_follows_every_accepted_check_passes() -> None:
    assert check(reply()) is None
    assert check(reply(), dimension=2) is None  # the same dimension as the run's earlier reply


def test_a_reply_may_report_tokens_or_not_and_it_makes_no_difference() -> None:
    assert check(reply(tokens=7)) is None


# --- (a) one vector for each text ---------------------------------------------------------------


@pytest.mark.parametrize("vectors", [(), ((1.0, 2.0),), ((1.0, 2.0),) * 3])
def test_a_reply_with_another_number_of_vectors_than_texts_fails(vectors: Any) -> None:
    assert check(reply(vectors)) == "count"


def test_no_texts_and_no_vectors_is_a_reply_that_passes() -> None:
    empty = EmbeddingRequest(texts=())
    assert check_reply(empty, reply(()), model=MODEL) is None


# --- (b) the model --------------------------------------------------------------------------------


def test_a_reply_that_names_another_model_fails() -> None:
    assert check(reply(model="another-model@1")) == "model"
    assert check(reply(model="")) == "model"


# --- (c) every vector has the reported dimension, and it is at least 1 --------------------------


@pytest.mark.parametrize("dimension", [0, -1, True, 2.0, "2", None])
def test_a_reported_dimension_that_is_not_a_whole_number_of_at_least_one_fails(
    dimension: Any,
) -> None:
    assert check(reply(dimension=dimension)) == "dimension"


@pytest.mark.parametrize(
    "vectors",
    [
        ((1.0, 2.0), (3.0,)),  # one is shorter than the dimension
        ((1.0, 2.0), (3.0, 4.0, 5.0)),  # one is longer
        ((1.0, 2.0), "ab"),  # not a vector at all
        ((1.0, 2.0), 7),
        ((1.0, 2.0), None),
    ],
)
def test_a_vector_that_does_not_have_the_reported_dimension_fails(vectors: Any) -> None:
    assert check(reply(vectors)) == "dimension"


def test_the_bounds_of_the_dimension_are_not_checked_here() -> None:
    # P-08 (1 to 4,096) is Proposed, so a very large dimension passes. The database accepts it too.
    big = tuple(float(n) for n in range(1, 5001))
    request = EmbeddingRequest(texts=("a",))
    big_reply = Embeddings(vectors=(big,), model=MODEL, dimension=5000)
    assert check_reply(request, big_reply, model=MODEL) is None


# --- (g) one dimension for the whole run ---------------------------------------------------------


def test_a_reply_with_another_dimension_than_the_runs_earlier_one_fails() -> None:
    assert check(reply(), dimension=3) == "consistency"
    assert check(reply(), dimension=1) == "consistency"


# --- (d) every element is a finite number ---------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        None,
        "1.0",
        True,
        10**400,  # an integer too large to be a double
        1j,
    ],
    ids=["nan", "inf", "-inf", "None", "str", "bool", "huge int", "complex"],
)
def test_a_vector_with_an_element_that_is_not_a_finite_number_fails(bad: Any) -> None:
    assert check(reply(((1.0, bad), (3.0, 4.0)))) == "element"


def test_whole_numbers_and_extreme_numbers_are_finite_numbers() -> None:
    # Finite, so not an "element" failure; the second vector is outside the norm band (f).
    assert check(reply(((1, 2), (5e-324, 1.7976931348623157e308)))) == "norm"
    assert check(reply(((1, 2), (5e-324, 1.0)))) is None


# --- (e) no vector is all zero ------------------------------------------------------------------


@pytest.mark.parametrize(
    "zero",
    [(0.0, 0.0), (-0.0, 0.0), (-0.0, -0.0), (0, 0)],
    ids=["zeros", "zero and negative zero", "negative zeros", "integer zeros"],
)
def test_a_vector_that_is_all_zero_fails_whichever_zero_it_is(zero: Any) -> None:
    assert check(reply((zero, (3.0, 4.0)))) == "zero_vector"
    assert check(reply(((3.0, 4.0), zero))) == "zero_vector"


def test_a_subnormal_number_is_not_zero() -> None:
    # Not zero, so not named "zero_vector"; its norm is below the band, so (f) refuses it.
    assert check(reply(((5e-324, 0.0), (3.0, 4.0)))) == "norm"
    assert check(reply(((5e-324, 1.0), (3.0, 4.0)))) is None


# --- (f) the norm lies in the band (P-14) -------------------------------------------------------


def test_the_band_is_the_closed_interval_the_owner_chose() -> None:
    assert (NORM_LOW, NORM_HIGH) == (1e-100, 1e100)


@pytest.mark.parametrize(
    "inside",
    [(NORM_LOW,), (NORM_HIGH,), (-NORM_LOW,), (1.0,), (3.0, 4.0), (1e50, 1e50), (1e-70, 1e-70)],
    ids=["low", "high", "negative low", "one", "3-4-5", "large", "small"],
)
def test_a_vector_with_a_norm_in_the_band_passes(inside: Any) -> None:
    assert norm_in_band(inside)
    assert (
        check_reply(
            EmbeddingRequest(texts=("t",)), reply((inside,), dimension=len(inside)), model=MODEL
        )
        is None
    )


@pytest.mark.parametrize(
    "outside",
    [
        (1e-101,),
        (5e-324,),
        (1.0000000000000002e100,),
        (1e101,),
        (1e200, 1e200),
        (1.7e308, 1.7e308),  # the norm overflows
        (1e-101, 1e-101, 1e-101),  # each element and the norm (1.7e-101) are below the band
    ],
    ids=["below", "smallest", "just above", "above", "two large", "overflow", "many small"],
)
def test_a_vector_with_a_norm_outside_the_band_fails(outside: Any) -> None:
    assert not norm_in_band(outside)
    assert (
        check_reply(
            EmbeddingRequest(texts=("t",)), reply((outside,), dimension=len(outside)), model=MODEL
        )
        == "norm"
    )


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), 10**400, None, "1"])
def test_a_vector_with_an_element_that_is_not_a_finite_number_is_not_in_the_band(bad: Any) -> None:
    assert not norm_in_band((1.0, bad))


def test_the_band_is_not_the_property_of_one_embedder() -> None:
    # A vector that a provider other than the fake could return, and the fake never does.
    assert check(reply(((1e60, 2e60), (3.0, 4.0)))) is None
    assert check(reply(((1e-80, 2e-80), (3.0, 4.0)))) is None
    assert check(reply(((1e120, 2e120), (3.0, 4.0)))) == "norm"


# --- the order of the checks ---------------------------------------------------------------------


def test_the_first_check_that_fails_is_the_one_named() -> None:
    # wrong count, wrong model, and a zero vector at once: the count is named first
    assert check(reply(((0.0, 0.0),), model="x")) == "count"
    # right count, wrong model, and a zero vector: the model
    assert check(reply(((0.0, 0.0), (0.0, 0.0)), model="x")) == "model"
    # right model, a short vector, and a NaN: the dimension
    assert check(reply(((1.0,), (float("nan"), 1.0)))) == "dimension"
    # all right but a NaN and a zero vector: the element
    assert check(reply(((float("nan"), 1.0), (0.0, 0.0)))) == "element"
    # a zero vector and a vector outside the band: the zero vector, since (e) comes before (f)
    assert check(reply(((0.0, 0.0), (1e200, 1e200)))) == "zero_vector"
