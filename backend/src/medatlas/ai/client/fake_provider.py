"""The fake provider: scripted answers, for tests.

It answers from a script written in the test, keyed by the SHA-256 of the rendered input. A script
may give several answers for one input, handed out in order, which is how a test makes a model fail
once and then succeed. An input with no script (or whose answers are used up) gets
`ProviderFailure("no_recorded_response")`, so a test never silently depends on an answer it did not
write down. It makes no network call and needs no configuration.
"""

from collections.abc import Mapping, Sequence

from medatlas.ai.type.provider import (
    GenerationRequest,
    ProviderCapabilities,
    ProviderFailure,
    ProviderResult,
)

DEFAULT_CAPABILITIES = ProviderCapabilities(structured_output=True, embeddings=False)


class FakeProvider:
    def __init__(
        self,
        scripted: Mapping[str, Sequence[ProviderResult]] | None = None,
        *,
        name: str = "fake",
        capabilities: ProviderCapabilities = DEFAULT_CAPABILITIES,
    ) -> None:
        self._name = name
        self._capabilities = capabilities
        self._remaining = {key: list(results) for key, results in (scripted or {}).items()}
        self.requests: list[GenerationRequest] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        self.requests.append(request)
        answers = self._remaining.get(request.input_hash)
        if not answers:
            return ProviderFailure("no_recorded_response")
        return answers.pop(0)
