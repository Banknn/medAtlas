"""Types for prompts: a definition written in code, and the immutable version stored for it.

A domain module writes a `PromptDefinition` (template and output model) and hands it to the `ai`
module, which versions and records it. The `ai` module has no medical wording of its own
(docs/AI-ARCHITECTURE.md section 3).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from string import Template
from uuid import UUID

from pydantic import BaseModel

NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,49}")


@dataclass(frozen=True)
class PromptDefinition[T: BaseModel]:
    """A prompt template and the model its output must validate against.

    The template uses `$name` placeholders. The output model must forbid extra fields: a field the
    schema does not name is a sign of drift or injection, and is rejected rather than ignored.
    A definition is never edited once used: a changed template or schema is a new `version`.
    """

    name: str
    version: int
    template: str
    output_model: type[T]

    def __post_init__(self) -> None:
        if not NAME_PATTERN.fullmatch(self.name):
            raise ValueError("prompt name must be lowercase letters, digits, and underscores")
        if self.version < 1:
            raise ValueError("prompt version must be at least 1")
        if not self.template.strip():
            raise ValueError("prompt template must not be empty")
        if not Template(self.template).is_valid():
            raise ValueError("prompt template has a placeholder that is not valid")
        if self.output_model.model_config.get("extra") != "forbid":
            raise ValueError("the output model must set extra='forbid'")


@dataclass(frozen=True)
class PromptVersion:
    """The stored snapshot of a prompt definition. Immutable."""

    id: UUID
    name: str
    version: int
    content_hash: str
    template: str
    output_schema: str
    created_at: datetime


class PromptChangedError(Exception):
    """A prompt with this name and version is already stored with different content."""

    def __init__(self, name: str, version: int) -> None:
        super().__init__(f"prompt {name} v{version} was changed without a new version")
        self.name = name
        self.version = version


class PromptRenderError(Exception):
    """The variables given do not match the placeholders of the template."""
