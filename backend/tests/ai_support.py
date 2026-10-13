"""Shared by the unit and database tests of the ai module: a tiny prompt and scripted answers.

Nothing here is medical. The prompt asks for a made-up `Answer`; the helpers compute the keys that
the fake provider needs (the SHA-256 of the rendered input) the same way the code under test does.
"""

import hashlib
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from medatlas.ai.service import prompt_service, structured_output
from medatlas.ai.type.prompt import PromptDefinition
from medatlas.ai.type.provider import Completion

MODEL = "test-model-1"
GOOD_JSON = '{"value": 3, "label": "three"}'


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: int
    label: str = Field(min_length=1, max_length=20)


ECHO = PromptDefinition(
    name="echo_test",
    version=1,
    template="Tell me about: $topic\nReply with only a JSON object with value and label.",
    output_model=Answer,
)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def rendered(topic: str) -> str:
    return prompt_service.render(ECHO, {"topic": topic})


def key(topic: str, *, after: Sequence[str] = ()) -> str:
    """The fake provider's key for a question; `after` are the codes of the failed attempt."""
    text = rendered(topic)
    if after:
        text = structured_output.correction_input(text, after)
    return sha256(text)


def completion(text: str = GOOD_JSON, **extra: int | None) -> Completion:
    return Completion(text=text, model=MODEL, **extra)
