"""The prompt registry: rendering a prompt, and storing it as an immutable version.

A prompt is written in code by the module that uses it. The first time it is used it is stored as
a `prompt_version`, and from then on that name and version always mean exactly that template and
output schema. Using the same name and version with different content is an error, not a silent
change: the content must get a new version number (ADR-0014).
"""

import hashlib
import json
from collections.abc import Mapping
from string import Template
from uuid import UUID

from pydantic import BaseModel

from medatlas.ai.repo import prompt_repo
from medatlas.ai.type.prompt import (
    PromptChangedError,
    PromptDefinition,
    PromptRenderError,
    PromptVersion,
)
from medatlas.platform.db import Connection, Database


def output_schema_text(model: type[BaseModel]) -> str:
    """The output schema as canonical JSON text: sorted keys, no spaces, ASCII only."""
    return json.dumps(
        model.model_json_schema(), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )


def content_hash(definition: PromptDefinition[BaseModel]) -> str:
    """SHA-256 over the template and the output schema: what a version must never change."""
    envelope = json.dumps(
        [definition.template, output_schema_text(definition.output_model)], ensure_ascii=True
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def render(definition: PromptDefinition[BaseModel], variables: Mapping[str, str]) -> str:
    """Fill the template's `$name` placeholders.

    The variables must be exactly the placeholders: a missing one would leave a hole in the prompt,
    and an extra one means the caller and the template disagree. Values are inserted as they are and
    are never scanned for further placeholders.
    """
    template = Template(definition.template)
    expected = set(template.get_identifiers())
    given = set(variables)
    if given != expected:
        missing = ", ".join(sorted(expected - given)) or "none"
        extra = ", ".join(sorted(given - expected)) or "none"
        raise PromptRenderError(
            f"variables do not match the template (missing: {missing}; extra: {extra})"
        )
    return template.substitute(variables)


def register(conn: Connection, definition: PromptDefinition[BaseModel]) -> PromptVersion:
    """Return the stored version for this definition, storing it first if it is new.

    Raises `PromptChangedError` if the name and version are stored with different content.
    """
    wanted_hash = content_hash(definition)
    prompt_repo.insert_if_absent(
        conn,
        name=definition.name,
        version=definition.version,
        content_hash=wanted_hash,
        template=definition.template,
        output_schema=output_schema_text(definition.output_model),
    )
    stored = prompt_repo.get(conn, definition.name, definition.version)
    assert stored is not None  # noqa: S101  (it was just stored, or already was)
    if stored.content_hash != wanted_hash:
        raise PromptChangedError(definition.name, definition.version)
    return stored


def register_prompt(db: Database, definition: PromptDefinition[BaseModel]) -> PromptVersion:
    """`register` in a transaction of its own, for callers that are not already in one."""
    with db.transaction() as conn:
        return register(conn, definition)


def get_version(db: Database, prompt_version_id: UUID) -> PromptVersion | None:
    """A stored prompt version by id, or None. Callers show its name and version, not its text."""
    with db.transaction() as conn:
        return prompt_repo.get_by_id(conn, prompt_version_id)
