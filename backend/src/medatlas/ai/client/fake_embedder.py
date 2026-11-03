"""The fake embedder: deterministic, test-only, and a comparison of patterns of characters.

It does not understand words, languages, or medicine. Two texts get similar vectors when they share
runs of three characters, which relates a spelling variant, another form of a word, or a misspelling
to the original, and nothing else: a synonym, an abbreviation, or a lay restatement shares no
characters with its term and is not related to it (ADR-0025 D2). Whatever it produces is labelled
test-only wherever it is shown. It makes no network call and needs no configuration.

The algorithm, as ADR-0025 D2 words it (P-01 to P-04, CD-1 to CD-5):

1. Normalise the text: NFC, then `casefold` (and no second NFC after it), then fold white space to
   single spaces, then pad one space at each end.
2. Take every overlapping window of three code points of the result, so that n normalised
   characters give n windows.
3. Hash each window (its UTF-8 bytes, nothing added) with SHA-256. The first 8 bytes read
   big-endian, modulo the dimension, give the bucket; the lowest bit of the ninth byte gives the
   sign, +1 when it is clear and -1 when it is set.
4. A bucket's element is the sum of the signs of the windows that hash to it. The vector is not
   scaled or normalised, so its elements are whole numbers and their absolute values add up to at
   most n.

A text whose signs cancel in every bucket gives the all-zero vector, and the fake returns it as it
is: it invents no vector. Rejecting a zero vector is the caller's check (ADR-0014 amendment).

The model identifier changes whenever the algorithm or a constant here changes (`@2`, and so on),
which makes it a new model: a new run and new rows, and no rebuild of the old.
"""

import hashlib
import unicodedata

from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings

PROVIDER_NAME = "fake-embedding"
MODEL = "fake-char-pattern@1"
DIMENSION = 256
_WINDOW = 3


def _normalise(text: str) -> str:
    folded = unicodedata.normalize("NFC", text).casefold()
    return " " + " ".join(folded.split()) + " "


def _vector(text: str) -> tuple[float, ...]:
    padded = _normalise(text)
    elements = [0] * DIMENSION
    for start in range(len(padded) - _WINDOW + 1):
        digest = hashlib.sha256(padded[start : start + _WINDOW].encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:8], "big") % DIMENSION
        elements[bucket] += -1 if digest[8] & 1 else 1
    return tuple(float(element) for element in elements)


class FakeEmbedder:
    @property
    def name(self) -> str:
        return PROVIDER_NAME

    @property
    def model(self) -> str:
        return MODEL

    @property
    def test_only(self) -> bool:
        return True

    def embed(self, request: EmbeddingRequest) -> Embeddings:
        return Embeddings(
            vectors=tuple(_vector(text) for text in request.texts),
            model=MODEL,
            dimension=DIMENSION,
        )
