"""Constants and types for embedding chunks (DATA-MODEL 3.16, ADR-0025 D3)."""

from dataclasses import dataclass
from uuid import UUID

# The component an `embed` run is queued for (ADR-0025 P-06, built as adopted for drafting). Under
# P-21b (accepted 2026-11-02) the version records provenance only: a change of it never causes a
# new run or a re-embedding. What does is a new parent chunk run or a new model identifier.
EMBED_COMPONENT = "embed_chunks"
EMBED_VERSION = "1"

# At most this many texts go to the embedder in one request (ADR-0025 P-07, accepted 2026-11-02: a
# ceiling, not a measured value). The stage calls its heartbeat before each batch.
EMBED_BATCH_SIZE = 64

# The semantic scan reads vectors through a named server-side cursor, this many rows at a time
# (ADR-0025 P-16). **A fixed value defined in implementation, on the owner's instruction of
# 2026-11-02; it is not measured** (probe T4 was not run and is not authorised). It bounds how many
# vectors are in memory at once and how many round trips a scan makes. It never changes a result:
# the ranking is the same for every batch size (a test pins that).
SCAN_BATCH_SIZE = 500

# A similarity is rounded to this many decimals with Python's `round` (ADR-0025 P-09, accepted
# 2026-11-02, method of CD-2).
SIMILARITY_DECIMALS = 6


@dataclass(frozen=True)
class ChunkText:
    """A chunk of the run being embedded: its id and the text to embed."""

    id: UUID
    text: str


@dataclass(frozen=True)
class EmbeddingRow:
    """A vector ready to store, for one chunk."""

    text_chunk_id: UUID
    vector: tuple[float, ...]
