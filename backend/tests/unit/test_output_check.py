"""Checking a model's answer: it is exactly what was asked for, or it is rejected with a code.

The codes must never carry the model's own words. Each test that could leak text uses a sentinel.
"""

import json

import pytest

from medatlas.ai.service import structured_output
from medatlas.ai.service.structured_output import (
    check_output,
    correction_input,
    sanitize_model_text,
)
from medatlas.ai.type.provider import GenerationParameters
from tests.ai_support import GOOD_JSON, Answer

SENTINEL = "SENTINEL-FROM-THE-MODEL"


def test_an_answer_that_matches_the_schema_exactly_is_ok() -> None:
    check = check_output(GOOD_JSON, Answer)
    assert (check.outcome, check.reason_codes) == ("ok", ())
    assert check.value == Answer(value=3, label="three")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "not json at all",
        '{"value": 3, "label": "three"',  # cut off
        'Here you go: {"value": 3, "label": "three"}',  # prose around it
        '```json\n{"value": 3, "label": "three"}\n```',  # a code fence is not rescued
        "{'value': 3, 'label': 'three'}",  # single quotes
        '{"value": 3, "label": "three",}',  # trailing comma
    ],
)
def test_an_answer_that_is_not_json_is_unparseable(text: str) -> None:
    check = check_output(text, Answer)
    assert (check.outcome, check.value) == ("unparseable", None)
    assert check.reason_codes == ("json_invalid",)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ('{"value": 3}', "missing"),
        ('{"value": "3", "label": "three"}', "int_type"),  # no coercion: "3" is not an integer
        ('{"value": 3.5, "label": "three"}', "int_type"),
        ('{"value": 3, "label": ""}', "string_too_short"),
        ('{"value": 3, "label": "three", "extra": 1}', "extra_forbidden"),
        ('{"value": null, "label": "three"}', "int_type"),
        ("[1, 2]", "model_type"),
        ("42", "model_type"),
        ("null", "model_type"),
    ],
)
def test_json_that_does_not_match_the_schema_is_schema_invalid(text: str, code: str) -> None:
    check = check_output(text, Answer)
    assert (check.outcome, check.value) == ("schema_invalid", None)
    assert code in check.reason_codes


def test_several_problems_are_reported_once_each_and_in_a_fixed_order() -> None:
    check = check_output('{"value": "x", "label": 4, "a": 1, "b": 2}', Answer)
    assert check.reason_codes == tuple(sorted(set(check.reason_codes)))
    assert "extra_forbidden" in check.reason_codes


def test_the_codes_never_contain_the_models_words_even_in_keys_and_values() -> None:
    text = json.dumps({"value": SENTINEL, "label": SENTINEL, SENTINEL: SENTINEL})
    check = check_output(text, Answer)
    assert check.outcome == "schema_invalid"
    assert SENTINEL not in " ".join(check.reason_codes)
    assert all(code.replace("_", "").isalnum() for code in check.reason_codes)


def test_a_deeply_nested_answer_is_rejected_without_crashing() -> None:
    check = check_output("[" * 100_000 + "]" * 100_000, Answer)
    assert check.outcome in {"unparseable", "schema_invalid"}
    assert check.value is None


def test_an_unusually_large_number_does_not_crash_the_check() -> None:
    check = check_output('{"value": ' + "9" * 5000 + ', "label": "x"}', Answer)
    assert check.value is None


def test_text_is_made_safe_to_store() -> None:
    assert sanitize_model_text("plain ✓ text") == "plain ✓ text"
    assert sanitize_model_text("a\x00b") == "a�b"  # PostgreSQL text cannot hold NUL
    assert sanitize_model_text("a\ud800b") == "a?b"  # a lone surrogate cannot be encoded
    sanitize_model_text("a\x00b\ud800").encode("utf-8")  # does not raise


def test_a_retry_adds_codes_to_the_input_and_nothing_else() -> None:
    again = correction_input("the original input", ["int_type", "missing"])
    assert again.startswith("the original input")
    assert "problems: int_type, missing" in again
    assert correction_input("x", ["a"]) == correction_input("x", ["a"])
    assert correction_input("x", ["a"]) != correction_input("x", ["b"])


def test_the_attempt_limits_are_the_documented_ones() -> None:
    assert structured_output.DEFAULT_MAX_ATTEMPTS == 2  # one re-ask
    assert structured_output.HARD_MAX_ATTEMPTS == 3
    assert {"unparseable", "schema_invalid"} == structured_output.RETRYABLE_OUTCOMES


@pytest.mark.parametrize(
    "arguments", [{"temperature": -0.1}, {"max_output_tokens": 0}, {"max_output_tokens": -5}]
)
def test_sampling_parameters_that_cannot_be_right_are_refused_when_made(
    arguments: dict[str, float],
) -> None:
    with pytest.raises(ValueError, match="must"):
        GenerationParameters(**arguments)  # type: ignore[arg-type]
    assert GenerationParameters(temperature=0.0, max_output_tokens=1)
