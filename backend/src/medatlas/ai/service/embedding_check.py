"""Checking an embedder's reply before any vector is used or stored (ADR-0014 amendment, item 3).

A reply is untrusted data (AGENTS.md section 8). These are the checks the owner accepted on
2026-11-02, and (f), which the owner decided on the same day by choosing P-14:

- (a) there is one vector for each text asked;
- (b) the reply names the model the embedder and the run name;
- (c) every vector has exactly as many elements as the dimension the reply reports, and that
  dimension is at least 1;
- (d) every element is a finite number;
- (e) no vector is all zero (a negative zero counts as zero; a subnormal number does not);
- (f) the norm of every vector, by `math.hypot` of its elements, lies in [`NORM_LOW`, `NORM_HIGH`]
  (P-14). N-1 is evidence for the choice and not the choice (planning record 6.27);
- (g) a run has one dimension, across its batches (and one model, which (b) checks on every batch).

Not here, because it is not accepted: the bounds of the dimension (P-08). The database repeats (c),
(d), and (e) as a backstop (migration 0020); it does not repeat (f). The same band is checked again
when a stored vector is read (`norm_in_band`, used by the scan of ADR-0025 D6).
"""

import math
from collections.abc import Sequence

from medatlas.ai.type.embedding import EmbeddingRequest, Embeddings, ReplyCheck

# P-14, decided by the owner on 2026-11-02: a vector is acceptable only if the `math.hypot` of its
# elements is finite and lies in this closed interval. Not limited to any one embedder.
NORM_LOW = 1e-100
NORM_HIGH = 1e100


def _is_finite_number(value: object) -> bool:
    if not isinstance(value, int | float) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # an integer too large to be a double
        return False


def norm_in_band(vector: Sequence[float]) -> bool:
    """True if the `math.hypot` of the elements is finite and in [`NORM_LOW`, `NORM_HIGH`].

    A NaN or an infinity among the elements gives a norm that fails the comparison, so a vector
    that passes has only finite elements. Why `hypot` and this band: planning record 6.27 and
    ADR-0025, the P-14 row.
    """
    try:
        norm = math.hypot(*vector)
    except (OverflowError, TypeError, ValueError):  # an integer too large, or not a number
        return False
    return NORM_LOW <= norm <= NORM_HIGH


def check_reply(
    request: EmbeddingRequest,
    reply: Embeddings,
    *,
    model: str,
    dimension: int | None = None,
) -> ReplyCheck | None:
    """The first accepted check that the reply fails, or None if it passes them all.

    `model` is the model that the embedder and the run name. `dimension` is the dimension that an
    earlier reply of the same run reported, or None for the first reply of a run.
    """
    vectors = reply.vectors
    if len(vectors) != len(request.texts):
        return "count"
    if reply.model != model:
        return "model"
    reported = reply.dimension
    if type(reported) is not int or reported < 1:
        return "dimension"
    if any(not isinstance(vector, tuple | list) or len(vector) != reported for vector in vectors):
        return "dimension"
    if dimension is not None and reported != dimension:
        return "consistency"
    if not all(_is_finite_number(element) for vector in vectors for element in vector):
        return "element"
    if any(all(element == 0 for element in vector) for vector in vectors):
        return "zero_vector"
    if not all(norm_in_band(vector) for vector in vectors):
        return "norm"
    return None
