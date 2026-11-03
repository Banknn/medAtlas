"""The provider interface: what the system may ask of a model provider, and what it gets back.

Everything here is a plain, provider-neutral type. No SDK type crosses this boundary, and no domain
module imports a provider SDK (docs/AI-ARCHITECTURE.md section 4, ADR-0014). An adapter turns these
requests into whatever its provider needs and turns the reply back into these results.

What a provider returns is **untrusted text**. Parsing it and checking it against a schema is done
by the structured-output helper, never trusted to the adapter.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol

# A model identifier as providers report them, such as `claude-opus-5-5` or `models/some-model`.
# Checked before one is recorded, so that nothing but a name can be stored in its place.
MODEL_ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}"

# Why a provider could not answer. A closed set, because the code is all that is recorded about the
# failure. `no_recorded_response` is what the offline providers say when they have no answer for an
# input. The others are what a hosted provider's adapter reports: `unavailable` (the service or the
# network failed), `timeout`, `rate_limited`, `unauthorized` (the credential was refused), and
# `rejected_request` (the provider found the request itself invalid, which no retry will fix).
ProviderFailureCode = Literal[
    "unavailable",
    "no_recorded_response",
    "timeout",
    "rate_limited",
    "unauthorized",
    "rejected_request",
]


class UnsupportedCapabilityError(Exception):
    """A provider was asked for something it does not declare support for."""


@dataclass(frozen=True)
class GenerationParameters:
    """Sampling settings. None means "the provider's default"."""

    temperature: float | None = None
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if self.temperature is not None and self.temperature < 0:
            raise ValueError("temperature must not be negative")
        if self.max_output_tokens is not None and self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be at least 1")


@dataclass(frozen=True)
class GenerationRequest:
    """One request for structured output.

    `prompt` is the whole rendered input. `output_schema` is the JSON Schema the output must follow;
    an adapter may use it to ask the provider for structured output, but the answer is checked
    again.
    """

    prompt: str
    output_schema: Mapping[str, Any]
    parameters: GenerationParameters = GenerationParameters()

    @property
    def input_hash(self) -> str:
        """SHA-256 of the rendered input. It identifies the input without keeping its text."""
        return hashlib.sha256(self.prompt.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Completion:
    """The model answered. `text` is whatever it said, untrusted."""

    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class Refusal:
    """The model declined to answer. `text` is its explanation, if it gave one, untrusted."""

    model: str
    text: str | None = None


@dataclass(frozen=True)
class ProviderFailure:
    """No answer could be obtained. Only a code: nothing about the input travels with it."""

    code: ProviderFailureCode


ProviderResult = Completion | Refusal | ProviderFailure


@dataclass(frozen=True)
class ProviderCapabilities:
    """What a provider says it can do. Services ask for a capability, not for a vendor."""

    structured_output: bool
    # Whether this generation provider can also embed. Embedding is not requested through
    # `Provider`: it has its own protocol, `EmbeddingProvider` (ai/type/embedding.py), so this
    # stays false for every provider and there is no method here to call it.
    embeddings: bool


class Provider(Protocol):
    """A source of model output. Adapters implement this; services depend only on it."""

    @property
    def name(self) -> str:
        """A short lowercase name, such as `fake` or `replay`, recorded on every invocation."""
        ...

    @property
    def capabilities(self) -> ProviderCapabilities: ...

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        """Answer one request. Expected problems are returned as results, not raised."""
        ...
