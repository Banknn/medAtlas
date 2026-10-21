"""The replay provider: answers from a file of recorded synthetic interactions.

Used for evaluation and regression in normal CI, which must never call a live model
(docs/AI-ARCHITECTURE.md section 4). An answer is found by the SHA-256 of the rendered input, so a
changed prompt or input finds no recording and fails loudly instead of replaying a stale answer.
The same input always gets the same answer.

Each recording keeps the rendered input in full, so a person can read what was asked next to what
was answered. The file must declare itself synthetic. Format: docs/EVALUATION.md.
"""

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from medatlas.ai.type.provider import (
    MODEL_ID_PATTERN,
    Completion,
    GenerationRequest,
    ProviderCapabilities,
    ProviderFailure,
    ProviderFailureCode,
    ProviderResult,
    Refusal,
)


class RecordingFileError(Exception):
    """The recordings file is missing, malformed, or contradicts itself."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class CompletionRecording(_Strict):
    kind: Literal["completion"]
    input: str = Field(min_length=1)
    model: str = Field(pattern=f"^{MODEL_ID_PATTERN}$")
    output: str


class RefusalRecording(_Strict):
    kind: Literal["refusal"]
    input: str = Field(min_length=1)
    model: str = Field(pattern=f"^{MODEL_ID_PATTERN}$")
    output: str | None = None


class FailureRecording(_Strict):
    kind: Literal["failure"]
    input: str = Field(min_length=1)
    code: ProviderFailureCode


Recording = Annotated[
    CompletionRecording | RefusalRecording | FailureRecording, Field(discriminator="kind")
]


class RecordingFile(_Strict):
    synthetic: Literal[True]
    description: str = Field(min_length=1, max_length=500)
    interactions: list[Recording]


def _result_of(
    recording: CompletionRecording | RefusalRecording | FailureRecording,
) -> ProviderResult:
    match recording:
        case CompletionRecording():
            return Completion(text=recording.output, model=recording.model)
        case RefusalRecording():
            return Refusal(model=recording.model, text=recording.output)
        case FailureRecording():
            return ProviderFailure(recording.code)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ReplayProvider:
    name = "replay"
    capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

    def __init__(self, interactions: Sequence[Recording]) -> None:
        self._answers: dict[str, ProviderResult] = {}
        self._used: set[str] = set()
        for recording in interactions:
            key = _hash(recording.input)
            if key in self._answers:
                raise RecordingFileError("two recordings have the same input")
            self._answers[key] = _result_of(recording)

    @classmethod
    def from_file(cls, path: Path) -> "ReplayProvider":
        return cls.from_files([path])

    @classmethod
    def from_files(cls, paths: Sequence[Path]) -> "ReplayProvider":
        """The recordings of several files, as one. An input recorded twice is refused."""
        interactions: list[Recording] = []
        for path in paths:
            try:
                parsed = RecordingFile.model_validate_json(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, ValidationError) as error:
                # The message is deliberately dropped: it could quote the file.
                raise RecordingFileError(f"cannot read recordings file {path.name}") from error
            interactions.extend(parsed.interactions)
        return cls(interactions)

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        key = request.input_hash
        answer = self._answers.get(key)
        if answer is None:
            return ProviderFailure("no_recorded_response")
        self._used.add(key)
        return answer

    @property
    def unused_recordings(self) -> int:
        """How many recordings no request has asked for yet (a stale recording shows up here)."""
        return len(self._answers) - len(self._used)
