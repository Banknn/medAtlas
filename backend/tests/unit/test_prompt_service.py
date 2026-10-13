"""Prompts: what makes a definition valid, how a template is filled, and what a version hashes."""

import json

import pytest
from pydantic import BaseModel, ConfigDict

from medatlas.ai.service import prompt_service
from medatlas.ai.type.prompt import PromptDefinition, PromptRenderError
from medatlas.ai.type.provider import GenerationRequest
from tests.ai_support import ECHO, Answer


class Loose(BaseModel):
    value: int


def test_a_definition_needs_a_valid_name_version_and_template() -> None:
    for name in ("", "Echo", "1echo", "echo-test", "e" * 51):
        with pytest.raises(ValueError, match="name"):
            PromptDefinition(name=name, version=1, template="t", output_model=Answer)
    with pytest.raises(ValueError, match="version"):
        PromptDefinition(name="echo", version=0, template="t", output_model=Answer)
    with pytest.raises(ValueError, match="empty"):
        PromptDefinition(name="echo", version=1, template="  \n", output_model=Answer)


def test_a_template_with_a_stray_dollar_sign_is_refused_when_the_definition_is_made() -> None:
    with pytest.raises(ValueError, match="placeholder"):
        PromptDefinition(name="echo", version=1, template="costs $5", output_model=Answer)


def test_the_output_model_must_forbid_extra_fields() -> None:
    with pytest.raises(ValueError, match="extra"):
        PromptDefinition(name="echo", version=1, template="t", output_model=Loose)


def test_variables_fill_the_placeholders() -> None:
    assert "Tell me about: pears" in prompt_service.render(ECHO, {"topic": "pears"})


def test_the_variables_must_be_exactly_the_placeholders() -> None:
    with pytest.raises(PromptRenderError, match="missing: topic"):
        prompt_service.render(ECHO, {})
    with pytest.raises(PromptRenderError, match="extra: other"):
        prompt_service.render(ECHO, {"topic": "x", "other": "y"})


def test_a_value_is_inserted_as_it_is_and_is_not_filled_in_again() -> None:
    text = prompt_service.render(ECHO, {"topic": "$topic and ${topic}"})
    assert "Tell me about: $topic and ${topic}\n" in text


def test_rendering_is_deterministic() -> None:
    assert prompt_service.render(ECHO, {"topic": "a"}) == prompt_service.render(
        ECHO, {"topic": "a"}
    )


def test_the_output_schema_text_is_canonical_json_of_the_model_schema() -> None:
    text = prompt_service.output_schema_text(Answer)
    assert json.loads(text) == Answer.model_json_schema()
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"))


def test_the_content_hash_changes_with_the_template_or_the_schema_only() -> None:
    base = prompt_service.content_hash(ECHO)
    assert len(base) == 64
    assert prompt_service.content_hash(ECHO) == base

    renamed = PromptDefinition(
        name="other_name", version=7, template=ECHO.template, output_model=Answer
    )
    assert prompt_service.content_hash(renamed) == base  # name and version are not content

    edited = PromptDefinition(
        name=ECHO.name, version=1, template=ECHO.template + " ", output_model=Answer
    )
    assert prompt_service.content_hash(edited) != base

    class Other(BaseModel):
        model_config = ConfigDict(extra="forbid")
        value: int

    changed_schema = PromptDefinition(
        name=ECHO.name, version=1, template=ECHO.template, output_model=Other
    )
    assert prompt_service.content_hash(changed_schema) != base


def test_a_request_hashes_its_rendered_input() -> None:
    first = GenerationRequest(prompt="same", output_schema={})
    assert first.input_hash == GenerationRequest(prompt="same", output_schema={"x": 1}).input_hash
    assert first.input_hash != GenerationRequest(prompt="other", output_schema={}).input_hash
    assert len(first.input_hash) == 64
