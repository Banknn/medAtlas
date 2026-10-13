"""Asking a model for structured output, and treating what comes back as untrusted.

One call to `generate` renders a prompt, asks the provider, and checks the answer in layers:

1. the provider answered at all (otherwise `provider_error`, or `refused` if the model declined);
2. the answer is not larger than the limit (otherwise `output_too_large`, and its text is not kept);
3. the answer is JSON (otherwise `unparseable`);
4. the JSON matches the prompt's output model exactly (otherwise `schema_invalid`).

Only an answer that passes all of them becomes a value. A first answer that is unparseable or does
not match the schema is retried, at most `max_attempts` times in all, with the *codes* of the
problems added to the prompt and never the model's own words. Every attempt is recorded as its own
invocation (docs/AI-ARCHITECTURE.md sections 4 and 6; ADR-0014).

There is no rescue: no stripping of code fences, no repair of broken JSON, no coercion of types.
Whatever the model wrote is either exactly what was asked for or it is rejected.
"""

import dataclasses
import hashlib
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, ValidationError

from medatlas.ai.service import invocation_service, prompt_service
from medatlas.ai.type.invocation import (
    Invocation,
    InvocationOutcome,
    NewInvocation,
    ProposalRejection,
    StructuredResult,
)
from medatlas.ai.type.prompt import PromptDefinition
from medatlas.ai.type.provider import (
    MODEL_ID_PATTERN,
    Completion,
    GenerationParameters,
    GenerationRequest,
    Provider,
    ProviderFailure,
    ProviderResult,
    Refusal,
    UnsupportedCapabilityError,
)
from medatlas.platform.db import Database, assert_no_transaction_open

logger = logging.getLogger("medatlas.ai")

NO_PARAMETERS = GenerationParameters()

# One re-ask after a bad answer, and never more than three calls for one question.
DEFAULT_MAX_ATTEMPTS = 2
HARD_MAX_ATTEMPTS = 3
DEFAULT_MAX_OUTPUT_CHARS = 100_000
# Only these are worth asking again: the model answered, but not in the form that was asked for.
RETRYABLE_OUTCOMES: frozenset[InvocationOutcome] = frozenset({"unparseable", "schema_invalid"})

_MODEL_ID = re.compile(MODEL_ID_PATTERN)
_PROVIDER_NAME = re.compile(r"[a-z][a-z0-9_.-]{0,49}")
_CODE = re.compile(r"[a-z][a-z0-9_.]{0,63}")
_MAX_CODES = 32
UNREPORTED_MODEL = "unreported"

_CORRECTION = (
    "\n\nYour previous reply could not be used (problems: {codes}). "
    "Reply again with only the JSON object described above, and nothing else."
)


def correction_input(base_input: str, reason_codes: Sequence[str]) -> str:
    """The input for a retry: the original input plus the codes of what was wrong with the answer.

    Only codes are added, never the model's own words, so a bad answer cannot steer the next one.
    """
    return base_input + _CORRECTION.format(codes=", ".join(reason_codes))


def sanitize_model_text(text: str) -> str:
    """Make text safe to hash and store: valid UTF-8, and no NUL character.

    A provider is untrusted. PostgreSQL text cannot hold NUL and a lone surrogate cannot be encoded,
    so both are replaced (the text is otherwise unchanged). Everything downstream, including the
    output hash, uses the sanitized text.
    """
    return text.encode("utf-8", errors="replace").decode("utf-8").replace("\x00", "�")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class OutputCheck[T: BaseModel]:
    """The result of checking an answer: a value, or an outcome with the codes of what was wrong."""

    outcome: InvocationOutcome
    value: T | None
    reason_codes: tuple[str, ...]


def check_output[T: BaseModel](text: str, model: type[T]) -> OutputCheck[T]:
    """Parse `text` as JSON and validate it strictly against `model`.

    Strict means no coercion ("3" is not an integer) and, because the model forbids extra fields,
    no field it does not name. The codes are pydantic's error *types* (`missing`,
    `extra_forbidden`, ...), never locations or values: a location can be a key the model invented,
    which is model text.
    """
    try:
        value = model.model_validate_json(text, strict=True)
    except ValidationError as error:
        types = {str(item["type"]) for item in error.errors()}
        codes = tuple(sorted(code if _CODE.fullmatch(code) else "invalid" for code in types))
        outcome: InvocationOutcome = "unparseable" if "json_invalid" in types else "schema_invalid"
        return OutputCheck(outcome=outcome, value=None, reason_codes=codes[:_MAX_CODES])
    return OutputCheck(outcome="ok", value=value, reason_codes=())


@dataclass(frozen=True)
class _Attempt:
    outcome: InvocationOutcome
    reason_codes: tuple[str, ...]
    model: str
    text: str | None  # the model's text, sanitized (None if it gave none)
    keep_text: bool  # whether the text may be stored
    input_tokens: int | None
    output_tokens: int | None
    value: BaseModel | None


def _count(value: int | None) -> int | None:
    """A token count from a provider, if it is a sensible one."""
    return value if value is not None and value >= 0 else None


def _codes_of(rejections: Sequence[ProposalRejection]) -> tuple[str, ...]:
    """The distinct reason codes of some rejections, sorted, as the invocation records them."""
    codes = sorted({rejection.reason_code for rejection in rejections})
    if not all(_CODE.fullmatch(code) for code in codes):
        raise ValueError("a rejection reason must be a short lowercase code")
    return tuple(codes[:_MAX_CODES])


def _reported_model(model: str) -> str:
    return model if _MODEL_ID.fullmatch(model) else UNREPORTED_MODEL


def _call_provider(provider: Provider, request: GenerationRequest) -> ProviderResult | None:
    """Ask the provider. None means the adapter itself raised, which is recorded as a failure."""
    try:
        return provider.generate_structured(request)
    except Exception:
        # Class and stack frames only; the message could quote the prompt.
        logger.error("provider adapter raised", exc_info=True)
        return None


def _judge[T: BaseModel](
    result: ProviderResult | None, model_cls: type[T], max_output_chars: int
) -> _Attempt:
    match result:
        case None:
            return _Attempt(
                "provider_error",
                ("adapter_error",),
                UNREPORTED_MODEL,
                None,
                False,
                None,
                None,
                None,
            )
        case ProviderFailure():
            code = result.code if _CODE.fullmatch(result.code) else "invalid"
            return _Attempt(
                "provider_error", (code,), UNREPORTED_MODEL, None, False, None, None, None
            )
        case Refusal():
            text = None if result.text is None else sanitize_model_text(result.text)
            keep = text is not None and len(text) <= max_output_chars
            return _Attempt(
                "refused", ("refused",), _reported_model(result.model), text, keep, None, None, None
            )
        case Completion():
            text = sanitize_model_text(result.text)
            model = _reported_model(result.model)
            if len(text) > max_output_chars:
                return _Attempt(
                    "output_too_large",
                    ("output_too_large",),
                    model,
                    text,
                    False,
                    _count(result.input_tokens),
                    _count(result.output_tokens),
                    None,
                )
            check = check_output(text, model_cls)
            return _Attempt(
                check.outcome,
                check.reason_codes,
                model,
                text,
                True,
                _count(result.input_tokens),
                _count(result.output_tokens),
                check.value,
            )


def generate[T: BaseModel](
    db: Database,
    provider: Provider,
    definition: PromptDefinition[T],
    variables: Mapping[str, str],
    *,
    input_ids: Sequence[UUID] = (),
    parameters: GenerationParameters = NO_PARAMETERS,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    capture_input: bool = False,
    processing_run_id: UUID | None = None,
    domain_check: Callable[[T], Sequence[ProposalRejection]] | None = None,
    before_call: Callable[[], None] | None = None,
) -> StructuredResult[T]:
    """Ask for structured output and record every attempt. See the module docstring.

    `input_ids` are opaque ids the caller supplies for the record (for example the segments it put
    in the prompt). `capture_input` stores the rendered input in the payload; by default it is not
    stored, because it can be reproduced from the prompt version and the ids.

    `processing_run_id` names the run the call is made for; the database requires the run to use
    this prompt version and provider.

    `domain_check` is the calling module's own validation of a reply that already passed the schema.
    It is given the validated value and returns the proposals it rejects (by position, with a layer
    and a code). Any rejection makes the call `domain_invalid`; the value is still returned, and the
    caller keeps the proposals that were not rejected. It runs with no transaction open, must not
    raise, and is never retried (a rejected proposal would be rejected again).

    `before_call` is called just before every model call, including a retry. A pipeline stage passes
    its heartbeat here, so that one question with a retry cannot go silent for longer than a call.

    The model is never called inside a database transaction (this raises `TransactionOpenError` if
    the caller has one open), and each attempt is recorded in a transaction of its own.
    """
    # ADR-0014: a model is never called while a transaction is open. This is the one place a call is
    # made, so it is the one place the rule is enforced; it fails before anything is stored or sent.
    assert_no_transaction_open("a model call")
    if not 1 <= max_attempts <= HARD_MAX_ATTEMPTS:
        raise ValueError(f"max_attempts must be between 1 and {HARD_MAX_ATTEMPTS}")
    if max_output_chars < 1:
        raise ValueError("max_output_chars must be at least 1")
    if not _PROVIDER_NAME.fullmatch(provider.name):
        raise ValueError("provider name must be lowercase letters, digits, '.', '_' and '-'")
    if not provider.capabilities.structured_output:
        raise UnsupportedCapabilityError("the provider does not support structured output")

    base_input = prompt_service.render(definition, variables)  # fails before anything is stored
    prompt_version = prompt_service.register_prompt(db, definition)
    schema = definition.output_model.model_json_schema()

    invocations: list[Invocation] = []
    value: T | None = None
    for attempt in range(1, max_attempts + 1):
        previous = invocations[-1] if invocations else None
        rendered = (
            base_input if previous is None else correction_input(base_input, previous.reason_codes)
        )
        request = GenerationRequest(prompt=rendered, output_schema=schema, parameters=parameters)

        if before_call is not None:
            before_call()
        started = time.perf_counter()
        result = _call_provider(provider, request)
        latency_ms = round((time.perf_counter() - started) * 1000)
        judged = _judge(result, definition.output_model, max_output_chars)
        rejections: tuple[ProposalRejection, ...] = ()
        if judged.outcome == "ok" and domain_check is not None:
            assert isinstance(judged.value, definition.output_model)  # noqa: S101
            rejections = tuple(domain_check(judged.value))
            if rejections:
                judged = dataclasses.replace(
                    judged, outcome="domain_invalid", reason_codes=_codes_of(rejections)
                )

        invocation = invocation_service.record(
            db,
            NewInvocation(
                prompt_version_id=prompt_version.id,
                processing_run_id=processing_run_id,
                provider=provider.name,
                model=judged.model,
                temperature=parameters.temperature,
                max_output_tokens=parameters.max_output_tokens,
                attempt=attempt,
                retry_of_invocation_id=previous.id if previous else None,
                input_ids=tuple(input_ids),
                input_hash=request.input_hash,
                output_hash=None if judged.text is None else sha256_text(judged.text),
                output_chars=None if judged.text is None else len(judged.text),
                input_tokens=judged.input_tokens,
                output_tokens=judged.output_tokens,
                latency_ms=latency_ms,
                outcome=judged.outcome,
                reason_codes=judged.reason_codes,
            ),
            raw_output=judged.text if judged.keep_text else None,
            captured_input=sanitize_model_text(rendered) if capture_input else None,
            rejections=rejections,
        )
        invocations.append(invocation)
        logger.info(
            "ai invocation",
            extra={
                "fields": {
                    "invocation_id": str(invocation.id),
                    "prompt": definition.name,
                    "prompt_version": definition.version,
                    "provider": invocation.provider,
                    "model": invocation.model,
                    "run_id": None if processing_run_id is None else str(processing_run_id),
                    "attempt": attempt,
                    "outcome": invocation.outcome,
                    "reason_codes": list(invocation.reason_codes),
                    "latency_ms": latency_ms,
                }
            },
        )
        if judged.outcome in {"ok", "domain_invalid"}:
            assert isinstance(judged.value, definition.output_model)  # noqa: S101
            value = judged.value
            break
        if judged.outcome not in RETRYABLE_OUTCOMES:
            break

    return StructuredResult(
        outcome=invocations[-1].outcome,
        value=value,
        invocations=tuple(invocations),
        rejections=rejections,
    )
