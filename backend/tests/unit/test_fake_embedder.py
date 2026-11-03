"""The fake embedder: what `fake-char-pattern@1` means (ADR-0025 D2, P-01 to P-05, CD-1 to CD-5).

The expected vectors below are literals, worked out with a separate implementation of the algorithm
in a scratch script, so these tests do not repeat the code they check. A change to the algorithm or
to a constant changes them, and then it is a new model (`@2`), not an edit of these numbers.
"""

import math

import pytest

from medatlas.ai.client.fake_embedder import DIMENSION, MODEL, PROVIDER_NAME, FakeEmbedder
from medatlas.ai.service.embedding_check import norm_in_band
from medatlas.ai.type.embedding import EmbeddingRequest

fake = FakeEmbedder()


def vector_of(text: str) -> tuple[float, ...]:
    result = fake.embed(EmbeddingRequest(texts=(text,)))
    return result.vectors[0]


def nonzero(text: str) -> dict[int, int]:
    """The non-zero elements by bucket. Each must be a whole number (CD-1: not scaled)."""
    elements = vector_of(text)
    assert all(element == int(element) for element in elements)
    return {bucket: int(element) for bucket, element in enumerate(elements) if element}


def cosine(a: str, b: str) -> float:
    x, y = vector_of(a), vector_of(b)
    dot = math.fsum(i * j for i, j in zip(x, y, strict=True))
    return dot / (math.sqrt(math.fsum(i * i for i in x)) * math.sqrt(math.fsum(j * j for j in y)))


def test_the_identity_of_the_model() -> None:
    assert PROVIDER_NAME == "fake-embedding"
    assert MODEL == "fake-char-pattern@1"
    assert DIMENSION == 256
    assert fake.test_only is True
    result = fake.embed(EmbeddingRequest(texts=("fever",)))
    assert (result.model, result.dimension, len(result.vectors[0])) == (MODEL, DIMENSION, DIMENSION)
    assert result.input_tokens is None


# --- the vectors of fixed texts are pinned ------------------------------------------------------

PINNED = [
    ("a", {124: 1}),
    ("ab", {92: -1, 238: -1}),
    ("abc", {92: -1, 152: -1, 234: -1}),
    ("fever", {21: 1, 33: 1, 187: 1, 237: -1, 241: 1}),
    ("feverish", {21: 1, 66: -1, 128: -1, 132: 1, 184: 1, 187: 1, 237: -1, 241: 1}),
    ("edema", {98: 1, 124: 1, 159: 1, 223: -1, 252: -1}),
    ("oedema", {16: 1, 98: 1, 124: 1, 148: -1, 223: -1, 252: -1}),
    (
        "chest pain",
        {29: -1, 31: -1, 64: 1, 67: -1, 77: -1, 102: -1, 109: -1, 124: 1, 132: 1, 252: -1},
    ),
    ("\u0e44\u0e02\u0e49", {46: -1, 123: 1, 233: -1}),  # a Thai word
]


@pytest.mark.parametrize(("text", "expected"), PINNED)
def test_the_vectors_of_fixed_texts_are_pinned(text: str, expected: dict[int, int]) -> None:
    assert nonzero(text) == expected


# --- the text is normalised before it is read ---------------------------------------------------


def test_case_does_not_matter() -> None:
    assert vector_of("Fever") == vector_of("FEVER") == vector_of("fever")


def test_white_space_is_folded_and_the_ends_are_trimmed() -> None:
    assert vector_of("chest   pain") == vector_of("chest pain") == vector_of("  chest\tpain\n")


def test_canonically_equivalent_texts_get_the_same_vector() -> None:
    assert len("caf\u00e9") != len("cafe\u0301")
    assert vector_of("caf\u00e9") == vector_of("cafe\u0301")


def test_casefold_is_not_followed_by_a_second_nfc() -> None:
    # U+0390 case-folds to three code points that are not in NFC. They are read as three, so the
    # text gives three windows; a second NFC would put them back into one and give one (CD-5).
    assert "\u0390".casefold() == "\u03b9\u0308\u0301"
    assert nonzero("\u0390") == {45: 1, 104: 1, 167: 1}


def test_a_combining_mark_that_case_folds_to_a_letter_does_so_here() -> None:
    # The edge of the operator rule (CD-5a): U+0345 is a combining mark, and `casefold` turns it
    # into the letter U+03B9. The operator rule looks at the phrase before this, the fake after.
    assert vector_of("fever -\u0345") == vector_of("fever -\u03b9")


# --- what the vectors are (CD-1) ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "windows"),
    [("a", 1), ("fever", 5), ("chest   pain", 10), ("caf\u00e9", 4), ("\u0390", 3)],
)
def test_n_normalised_characters_give_n_signed_units(text: str, windows: int) -> None:
    elements = nonzero(text).values()
    assert sum(abs(element) for element in elements) <= windows
    assert sum(elements) % 2 == windows % 2  # each window adds one unit of +1 or -1


def test_the_elements_are_not_scaled_so_a_long_text_has_large_ones() -> None:
    # 4,000 characters is the longest chunk (migration 0019): all but two windows are one trigram.
    elements = nonzero("a" * 4000)
    assert sorted(abs(element) for element in elements.values()) == [1, 1, 3998]


def test_a_vector_of_the_fake_is_never_outside_the_norm_band_unless_it_is_zero() -> None:
    # The elements are whole numbers, so a vector that is not zero has a norm of at least 1; the
    # norm is at most the number of windows (a text of 4,000 characters has 4,002), far inside
    # the band of P-14 (1e-100 to 1e100).
    texts = ["a", "fever", "chest pain", "a" * 4000, "\u0e44\u0e02\u0e49", "caf\u00e9 " * 500]
    for text in texts:
        vector = vector_of(text)
        assert norm_in_band(vector), text[:10]
        assert 1.0 <= math.hypot(*vector) <= 4002.0, text[:10]


# --- a text whose signs cancel (CD-3) -----------------------------------------------------------


@pytest.mark.parametrize("text", ["l6", "m8", "0t"])
def test_a_text_whose_signs_cancel_in_every_bucket_gets_the_zero_vector(text: str) -> None:
    # The fake returns it as it is and invents no vector; rejecting it is the caller's check.
    assert vector_of(text) == (0.0,) * DIMENSION


@pytest.mark.parametrize("text", ["a", "7", "abc", "fever", "chest pain", "\u0390"])
def test_a_text_of_an_odd_length_cannot_cancel(text: str) -> None:
    # An odd number of units of +1 or -1 never adds up to zero in every bucket.
    assert any(vector_of(text))


# --- what it can and cannot relate --------------------------------------------------------------


def test_a_spelling_variant_is_nearer_than_an_unrelated_word() -> None:
    assert cosine("edema", "oedema") > cosine("edema", "headache")
    assert cosine("pain", "painful") > cosine("pain", "headache")
    assert cosine("edema", "edema") == pytest.approx(1.0)
