"""The **live** check of the Anthropic adapter: real requests, to the real service, with your key.

This is not part of CI and does not run by default. It is the only thing that can show the adapter's
requests are accepted by the real service; the stub tests in `tests/unit/test_anthropic_provider.py`
cannot. It spends a few tokens. To run it:

    MEDATLAS_LIVE_TESTS=1 MEDATLAS_ANTHROPIC_API_KEY=... [MEDATLAS_AI_MODEL=claude-opus-5-5] \\
        uv run pytest -m live tests/live -v

Only synthetic, non-medical text is sent.
"""

import os

import pytest

from medatlas.ai.client.anthropic_provider import AnthropicProvider
from medatlas.ai.service.structured_output import check_output
from medatlas.ai.type.provider import Completion, GenerationRequest, ProviderFailure
from tests.ai_support import Answer

pytestmark = pytest.mark.live

PROMPT = (
    "This is a software test with no real data. Reply with only a JSON object of the form "
    '{"value": <whole number>, "label": "<one word>"} where value is 3 and label is "three".'
)


@pytest.fixture
def key() -> str:
    if os.environ.get("MEDATLAS_LIVE_TESTS") != "1":
        pytest.skip("live tests are opt-in: set MEDATLAS_LIVE_TESTS=1")
    value = os.environ.get("MEDATLAS_ANTHROPIC_API_KEY")
    if not value:
        pytest.skip("set MEDATLAS_ANTHROPIC_API_KEY to run the live tests")
    return value


@pytest.fixture
def model() -> str:
    return os.environ.get("MEDATLAS_AI_MODEL") or "claude-opus-5-5"


def test_the_service_accepts_the_adapters_request_and_answers_in_the_asked_form(
    key: str, model: str
) -> None:
    provider = AnthropicProvider(
        api_key=key,
        model=model,
        base_url=os.environ.get("MEDATLAS_ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
    )
    result = provider.generate_structured(GenerationRequest(prompt=PROMPT, output_schema={}))
    assert isinstance(result, Completion), result
    assert result.model
    assert check_output(result.text, Answer).outcome == "ok"


def test_the_service_refuses_a_wrong_key_with_the_unauthorized_code(model: str, key: str) -> None:
    provider = AnthropicProvider(api_key="sk-ant-this-key-is-not-valid", model=model)
    result = provider.generate_structured(GenerationRequest(prompt=PROMPT, output_schema={}))
    assert result == ProviderFailure("unauthorized")
