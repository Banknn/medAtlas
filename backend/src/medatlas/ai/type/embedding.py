"""The embedding interface: what the system may ask of an embedder, and what it gets back.

A protocol of its own, beside `Provider` and not an addition to it (the M12 amendment of ADR-0014):
embedding is not requested through a generation provider, and `ProviderCapabilities.embeddings`
stays false for all of them. Everything here is a plain, provider-neutral type. No SDK type crosses
this boundary.

What an embedder returns is **untrusted data**, as a completion's text is: it is checked before a
vector is used or stored, never trusted to the adapter.
"""

from dataclasses import dataclass
from typing import Literal, Protocol

from medatlas.ai.type.provider import ProviderFailure

# Which of the accepted checks of a reply failed (ADR-0014 amendment, item 3), as a name and never
# a value: `count` (a), `model` (b), `dimension` (c), `element` (d), `zero_vector` (e), `norm` (f),
# and `consistency` (g).
ReplyCheck = Literal["count", "model", "dimension", "element", "zero_vector", "norm", "consistency"]


@dataclass(frozen=True)
class EmbeddingRequest:
    """The texts to embed, in order. The model is not a field: one embedder serves one model."""

    texts: tuple[str, ...]


@dataclass(frozen=True)
class Embeddings:
    """The embedder answered: one vector per text, in the order asked. Untrusted.

    `model` and `dimension` are what the embedder reports about its own reply.
    """

    vectors: tuple[tuple[float, ...], ...]
    model: str
    dimension: int
    input_tokens: int | None = None


class EmbeddingProvider(Protocol):
    """A source of embeddings. Adapters implement this; services depend only on it."""

    @property
    def name(self) -> str:
        """A short lowercase name, recorded on the run."""
        ...

    @property
    def model(self) -> str:
        """The versioned model identifier. It matches `MODEL_ID_PATTERN`."""
        ...

    @property
    def test_only(self) -> bool:
        """True when what it produces is labelled test-only wherever it is shown."""
        ...

    def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure:
        """Embed the texts. Expected problems are returned as results, not raised."""
        ...
