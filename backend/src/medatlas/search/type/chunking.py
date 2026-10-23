"""Constants and types for chunking and keyword search (DATA-MODEL 3.16, ADR-0024).

Everything a search result is built on is written down here once: which full-text configuration
the indexes use, how long a chunk may be, and what the chunker is called, so that a change to any
of them is a visible change (a new chunker version, or a new migration for the configuration).
"""

from dataclasses import dataclass
from uuid import UUID

# The full-text configuration of every index and query: words are lower-cased and kept as written
# (no stemming, no stop words), so no language is assumed (PROJECT.md, assumption 4). The migration
# that created the indexes (0019) names the same configuration; changing it is a new migration.
FTS_CONFIG = "simple"

# A segment longer than this is split into pieces (at a line break, a sentence end, or a space, in
# that order of preference, near the end of the window). Well below what one full-text vector can
# hold, and below the table's own limit of 4,000 characters.
MAX_CHUNK_CHARS = 2000

# The component a `chunk` run is queued for. The version changes with anything that changes which
# chunks a text makes (the limit, the break rules): a test pins the chunks of fixed texts, so a
# change cannot slip through without a new version.
CHUNK_COMPONENT = "chunk_text"
CHUNK_VERSION = "1"


@dataclass(frozen=True)
class Piece:
    """A range of one segment's text, counted in characters (Unicode code points) from 0."""

    start: int
    end: int


@dataclass(frozen=True)
class ChunkRow:
    """A chunk ready to store: the segment it is in, the range it covers, and its text."""

    segment_id: UUID
    start: int
    end: int
    text: str
