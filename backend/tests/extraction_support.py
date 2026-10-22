"""Shared by the extraction tests: segments to read, a scripted model, and the replies it gives.

Everything here is synthetic. `ScriptedModel` answers from a function of the request, so a test says
what the model "returns" for the note it is shown without computing input hashes.
"""

import json
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from medatlas.ai.type.provider import (
    Completion,
    GenerationRequest,
    ProviderCapabilities,
    ProviderResult,
)
from medatlas.document.type.segment import Segment, SegmentKind

MODEL = "scripted-model-1"


def segment(
    path: str,
    text: str,
    *,
    kind: SegmentKind = "paragraph",
    parent: Segment | None = None,
    ordinal: int = 1,
) -> Segment:
    return Segment(
        id=uuid4(),
        document_version_id=uuid4(),
        parse_run_id=uuid4(),
        kind=kind,
        ordinal=ordinal,
        path=path,
        parent_id=parent.id if parent else None,
        text=text,
    )


def proposal(
    segment: str,
    quote: str,
    condition: str | None = None,
    *,
    polarity: str = "affirmed",
    experiencer: str = "subject",
    modality: str = "actual",
    certainty: str = "stated",
) -> dict[str, str]:
    """One proposal as a model would write it. Overrides are raw so a test can send bad values."""
    return {
        "segment": segment,
        "quote": quote,
        "condition": condition if condition is not None else quote,
        "polarity": polarity,
        "experiencer": experiencer,
        "modality": modality,
        "certainty": certainty,
    }


def time_proposal(
    segment: str,
    quote: str,
    expression: str | None = None,
    *,
    certainty: str = "stated",
) -> dict[str, str]:
    """The time of any kind but a condition, as a model would write it."""
    return {
        "segment": segment,
        "quote": quote,
        "expression": expression if expression is not None else quote,
        "certainty": certainty,
    }


def observation_proposal(
    segment: str,
    quote: str,
    name: str,
    value: str,
    *,
    unit: str | None = None,
    reference_range: str | None = None,
    flag: str | None = None,
    polarity: str = "affirmed",
    experiencer: str = "subject",
    modality: str = "actual",
    certainty: str = "stated",
    time: dict[str, str] | None = None,
) -> dict[str, Any]:
    """One observation as a model would write it. Overrides are raw, for bad values."""
    return {
        "segment": segment,
        "quote": quote,
        "name": name,
        "value": value,
        "unit": unit,
        "reference_range": reference_range,
        "flag": flag,
        "polarity": polarity,
        "experiencer": experiencer,
        "modality": modality,
        "certainty": certainty,
        "time": time,
    }


def medication_proposal(
    segment: str,
    quote: str,
    substance: str,
    *,
    dose: str | None = None,
    route: str | None = None,
    frequency: str | None = None,
    status: str | None = None,
    status_words: str | None = None,
    polarity: str = "affirmed",
    experiencer: str = "subject",
    modality: str = "actual",
    certainty: str = "stated",
    time: dict[str, str] | None = None,
) -> dict[str, Any]:
    """One medication statement as a model would write it. Overrides are raw."""
    return {
        "segment": segment,
        "quote": quote,
        "substance": substance,
        "dose": dose,
        "route": route,
        "frequency": frequency,
        "status": status,
        "status_words": status_words,
        "polarity": polarity,
        "experiencer": experiencer,
        "modality": modality,
        "certainty": certainty,
        "time": time,
    }


def procedure_proposal(
    segment: str,
    quote: str,
    procedure: str | None = None,
    *,
    polarity: str = "affirmed",
    experiencer: str = "subject",
    modality: str = "actual",
    certainty: str = "stated",
    time: dict[str, str] | None = None,
) -> dict[str, Any]:
    """One procedure as a model would write it. Overrides are raw, for bad values."""
    return {
        "segment": segment,
        "quote": quote,
        "procedure": procedure if procedure is not None else quote,
        "polarity": polarity,
        "experiencer": experiencer,
        "modality": modality,
        "certainty": certainty,
        "time": time,
    }


def event_proposal(
    segment: str,
    quote: str,
    event: str | None = None,
    *,
    polarity: str = "affirmed",
    experiencer: str = "subject",
    modality: str = "actual",
    certainty: str = "stated",
    time: dict[str, str] | None = None,
) -> dict[str, Any]:
    """One event as a model would write it. Overrides are raw, for bad values."""
    return {
        "segment": segment,
        "quote": quote,
        "event": event if event is not None else quote,
        "polarity": polarity,
        "experiencer": experiencer,
        "modality": modality,
        "certainty": certainty,
        "time": time,
    }


def reply(
    *conditions: dict[str, Any],
    observations: tuple[dict[str, Any], ...] = (),
    medications: tuple[dict[str, Any], ...] = (),
    procedures: tuple[dict[str, Any], ...] = (),
    events: tuple[dict[str, Any], ...] = (),
) -> str:
    """A whole reply: conditions positionally, the other four kinds by name (each may be empty)."""
    return json.dumps(
        {
            "conditions": list(conditions),
            "observations": list(observations),
            "medications": list(medications),
            "procedures": list(procedures),
            "events": list(events),
        }
    )


class ScriptedModel:
    """A provider whose answer is a function of the request. It records what it was asked."""

    capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

    def __init__(
        self,
        respond: Callable[[GenerationRequest], ProviderResult | str],
        model: str = MODEL,
        name: str = "fake",
    ) -> None:
        self.name = name
        self._respond = respond
        self._model = model
        self.requests: list[GenerationRequest] = []

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        self.requests.append(request)
        answer = self._respond(request)
        return Completion(text=answer, model=self._model) if isinstance(answer, str) else answer


def always(text: str, name: str = "fake") -> ScriptedModel:
    """A model that gives the same reply to every request."""
    return ScriptedModel(lambda request: text, name=name)


def labels_in(request: GenerationRequest) -> list[str]:
    """The segment labels shown to the model in a request, in order."""
    import re

    note = request.prompt.split("<note>\n", 1)[1].rsplit("\n</note>", 1)[0]
    return re.findall(r"^\[([sp][0-9/sp]*)\] ", note, flags=re.MULTILINE)


def some_id() -> UUID:
    return uuid4()
