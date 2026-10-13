"""Asking for structured output, against a real database and a scripted fake provider.

What matters: every attempt is recorded with what AI-ARCHITECTURE section 13 requires, bad answers
become codes and never text in the record, retries are bounded, and the model is never called
while a database transaction is open.
"""

import logging
import threading
from uuid import uuid4

import psycopg
import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import invocation_service, prompt_service, structured_output
from medatlas.ai.type.invocation import StructuredResult
from medatlas.ai.type.prompt import PromptChangedError, PromptDefinition, PromptRenderError
from medatlas.ai.type.provider import (
    Completion,
    GenerationParameters,
    GenerationRequest,
    ProviderCapabilities,
    ProviderFailure,
    ProviderResult,
    Refusal,
    UnsupportedCapabilityError,
)
from medatlas.platform.db import Database, TransactionOpenError
from medatlas.platform.logging import JsonFormatter
from tests.ai_support import ECHO, GOOD_JSON, MODEL, Answer, completion, key, rendered, sha256

TOPIC = "pears"


def ask(
    db: Database,
    provider: FakeProvider,
    *,
    topic: str = TOPIC,
    **options: object,
) -> StructuredResult[Answer]:
    return structured_output.generate(db, provider, ECHO, {"topic": topic}, **options)  # type: ignore[arg-type]


def script(
    *results: ProviderResult, topic: str = TOPIC, after: tuple[str, ...] = ()
) -> dict[str, list[ProviderResult]]:
    return {key(topic, after=after): list(results)}


def count(db: Database, table: str) -> int:
    with db.transaction() as conn:
        row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608  (constant table name)
    assert row is not None
    n: int = row["n"]
    return n


# --- a good answer ------------------------------------------------------------------------------


def test_a_good_answer_becomes_a_validated_value_and_one_complete_record(db: Database) -> None:
    ids = (uuid4(), uuid4())
    provider = FakeProvider(
        script(completion(input_tokens=11, output_tokens=7)), name="fake.offline"
    )
    result = ask(
        db,
        provider,
        input_ids=ids,
        parameters=GenerationParameters(temperature=0.2, max_output_tokens=50),
    )

    assert result.outcome == "ok"
    assert result.value == Answer(value=3, label="three")
    assert len(result.invocations) == 1

    stored = invocation_service.get_invocation(db, result.final.id)
    assert stored == result.final
    assert stored.provider == "fake.offline"
    assert stored.model == MODEL
    assert (stored.temperature, stored.max_output_tokens) == (0.2, 50)
    assert (stored.attempt, stored.retry_of_invocation_id) == (1, None)
    assert stored.input_ids == ids
    assert stored.input_hash == sha256(rendered(TOPIC))
    assert stored.output_hash == sha256(GOOD_JSON)
    assert stored.output_chars == len(GOOD_JSON)
    assert (stored.input_tokens, stored.output_tokens) == (11, 7)
    assert stored.latency_ms >= 0
    assert (stored.outcome, stored.reason_codes) == ("ok", ())
    assert stored.payload_state == "retained"

    with db.transaction() as conn:
        version = conn.execute(
            "SELECT name, version, content_hash FROM prompt_version WHERE id = %s",
            (stored.prompt_version_id,),
        ).fetchone()
    assert version == {
        "name": "echo_test",
        "version": 1,
        "content_hash": prompt_service.content_hash(ECHO),
    }


def test_the_raw_output_is_kept_in_the_payload_and_the_input_is_not_by_default(
    db: Database,
) -> None:
    result = ask(db, FakeProvider(script(completion())))
    payload = invocation_service.get_payload(db, result.final.id)
    assert payload is not None
    assert payload.raw_output == GOOD_JSON
    assert payload.captured_input is None
    assert payload.purged_at is None


def test_the_rendered_input_is_kept_only_when_capture_is_switched_on(db: Database) -> None:
    result = ask(db, FakeProvider(script(completion())), capture_input=True)
    payload = invocation_service.get_payload(db, result.final.id)
    assert payload is not None
    assert payload.captured_input == rendered(TOPIC)
    assert payload.raw_output == GOOD_JSON


def test_the_provider_is_given_the_rendered_input_the_schema_and_the_parameters(
    db: Database,
) -> None:
    provider = FakeProvider(script(completion()))
    parameters = GenerationParameters(temperature=0.0)
    ask(db, provider, parameters=parameters)
    assert provider.requests == [
        GenerationRequest(
            prompt=rendered(TOPIC), output_schema=Answer.model_json_schema(), parameters=parameters
        )
    ]


# --- bad answers and retry ----------------------------------------------------------------------


def test_an_unparseable_answer_is_asked_again_once_and_both_calls_are_recorded(
    db: Database,
) -> None:
    provider = FakeProvider(
        {
            **script(completion("not json at all")),
            **script(completion(), after=("json_invalid",)),
        }
    )
    result = ask(db, provider)

    assert result.outcome == "ok"
    first, second = result.invocations
    assert (first.outcome, first.reason_codes, first.attempt) == (
        "unparseable",
        ("json_invalid",),
        1,
    )
    assert (second.outcome, second.attempt, second.retry_of_invocation_id) == ("ok", 2, first.id)
    assert second.prompt_version_id == first.prompt_version_id
    assert second.input_hash == key(TOPIC, after=("json_invalid",))
    assert second.input_hash != first.input_hash


def test_a_retry_carries_the_codes_of_the_problem_and_never_the_models_own_words(
    db: Database,
) -> None:
    bad = '{"value": "SENTINEL-FROM-THE-MODEL", "label": "x", "SENTINEL-KEY": 1}'
    provider = FakeProvider(
        {
            **script(completion(bad)),
            **script(completion(), after=("extra_forbidden", "int_type")),
        }
    )
    result = ask(db, provider)
    assert result.outcome == "ok"
    second_prompt = provider.requests[1].prompt
    assert "problems: extra_forbidden, int_type" in second_prompt
    assert "SENTINEL" not in second_prompt


def test_a_wrong_answer_twice_ends_as_schema_invalid_after_exactly_two_calls(
    db: Database,
) -> None:
    wrong = completion('{"value": "three", "label": "three"}')
    provider = FakeProvider(
        {**script(wrong), **script(wrong, after=("int_type",))},
    )
    result = ask(db, provider)
    assert result.outcome == "schema_invalid"
    assert result.value is None
    assert [i.attempt for i in result.invocations] == [1, 2]
    assert len(provider.requests) == 2
    assert count(db, "ai_invocation") == 2


@pytest.mark.parametrize("max_attempts", [1, 2, 3])
def test_the_number_of_calls_never_exceeds_the_attempt_limit(
    db: Database, max_attempts: int
) -> None:
    class AlwaysBad:
        name = "always.bad"
        capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

        def __init__(self) -> None:
            self.calls = 0

        def generate_structured(self, request: GenerationRequest) -> ProviderResult:
            self.calls += 1
            return Completion(text="nope", model=MODEL)

    provider = AlwaysBad()
    result = structured_output.generate(
        db, provider, ECHO, {"topic": TOPIC}, max_attempts=max_attempts
    )
    assert provider.calls == max_attempts
    assert len(result.invocations) == max_attempts
    assert result.outcome == "unparseable"


@pytest.mark.parametrize("limit", [0, 4, -1])
def test_an_attempt_limit_outside_the_hard_cap_is_refused_before_any_call(
    db: Database, limit: int
) -> None:
    provider = FakeProvider(script(completion()))
    with pytest.raises(ValueError, match="max_attempts"):
        ask(db, provider, max_attempts=limit)
    assert provider.requests == []
    assert count(db, "ai_invocation") == 0


@pytest.mark.parametrize("limit", [0, -1])
def test_an_output_limit_below_one_is_refused_before_any_call(db: Database, limit: int) -> None:
    provider = FakeProvider(script(completion()))
    with pytest.raises(ValueError, match="max_output_chars"):
        ask(db, provider, max_output_chars=limit)
    assert provider.requests == []
    assert count(db, "ai_invocation") == 0


def test_a_refusal_is_recorded_and_not_asked_again(db: Database) -> None:
    provider = FakeProvider(script(Refusal(model=MODEL, text="I cannot help with that.")))
    result = ask(db, provider)
    assert result.outcome == "refused"
    assert result.value is None
    assert len(result.invocations) == 1
    assert result.final.reason_codes == ("refused",)
    payload = invocation_service.get_payload(db, result.final.id)
    assert payload is not None
    assert payload.raw_output == "I cannot help with that."


def test_a_refusal_without_words_leaves_no_payload(db: Database) -> None:
    result = ask(db, FakeProvider(script(Refusal(model=MODEL))))
    assert result.final.payload_state == "none"
    assert result.final.output_hash is None
    assert invocation_service.get_payload(db, result.final.id) is None


def test_a_provider_that_cannot_answer_is_a_provider_error_and_is_not_asked_again(
    db: Database,
) -> None:
    provider = FakeProvider(script(ProviderFailure("unavailable")))
    result = ask(db, provider)
    assert result.outcome == "provider_error"
    assert result.final.reason_codes == ("unavailable",)
    assert result.final.model == structured_output.UNREPORTED_MODEL
    assert result.final.payload_state == "none"
    assert len(provider.requests) == 1


def test_an_input_the_fake_has_no_answer_for_is_a_provider_error(db: Database) -> None:
    result = ask(db, FakeProvider({}))
    assert (result.outcome, result.final.reason_codes) == (
        "provider_error",
        ("no_recorded_response",),
    )


def test_an_adapter_that_raises_is_recorded_as_a_failure_without_its_message(
    db: Database, caplog: pytest.LogCaptureFixture
) -> None:
    class Broken:
        name = "broken"
        capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

        def generate_structured(self, request: GenerationRequest) -> ProviderResult:
            raise RuntimeError("SENTINEL-IN-EXCEPTION " + request.prompt)

    caplog.set_level(logging.INFO)
    result = structured_output.generate(db, Broken(), ECHO, {"topic": TOPIC})
    assert (result.outcome, result.final.reason_codes) == ("provider_error", ("adapter_error",))
    formatter = JsonFormatter()
    rendered_logs = "\n".join(formatter.format(r) for r in caplog.records)
    assert "SENTINEL-IN-EXCEPTION" not in rendered_logs
    assert "adapter raised" in rendered_logs


# --- limits and unusual text --------------------------------------------------------------------


def test_an_oversized_answer_is_rejected_and_its_text_is_not_kept(db: Database) -> None:
    big = completion('{"value": 1, "label": "' + "x" * 50 + '"}')
    provider = FakeProvider(script(big))
    result = ask(db, provider, max_output_chars=40)
    assert result.outcome == "output_too_large"
    assert result.final.reason_codes == ("output_too_large",)
    assert result.final.output_chars == len(big.text)
    assert result.final.output_hash == sha256(big.text)
    assert result.final.payload_state == "none"
    assert len(provider.requests) == 1  # asking again would not make it smaller


def test_an_answer_at_the_limit_is_accepted(db: Database) -> None:
    result = ask(db, FakeProvider(script(completion())), max_output_chars=len(GOOD_JSON))
    assert result.outcome == "ok"


def test_the_text_of_an_oversized_refusal_is_not_kept_either(db: Database) -> None:
    result = ask(
        db, FakeProvider(script(Refusal(model=MODEL, text="no " * 100))), max_output_chars=20
    )
    assert result.outcome == "refused"
    assert result.final.payload_state == "none"
    assert result.final.output_hash is not None


@pytest.mark.parametrize("model", ["bad model", "m;drop table", "", "x" * 200, "line\nbreak"])
def test_a_model_name_that_is_not_an_identifier_is_recorded_as_unreported(
    db: Database, model: str
) -> None:
    result = ask(db, FakeProvider(script(Completion(text=GOOD_JSON, model=model))))
    assert result.outcome == "ok"
    assert result.final.model == structured_output.UNREPORTED_MODEL


def test_text_a_database_cannot_hold_is_stored_in_a_safe_form(db: Database) -> None:
    result = ask(db, FakeProvider(script(completion("a\x00b \ud800"), completion("also bad"))))
    first = result.invocations[0]
    assert first.outcome == "unparseable"
    assert first.output_hash == sha256("a�b ?")
    payload = invocation_service.get_payload(db, first.id)
    assert payload is not None
    assert payload.raw_output == "a�b ?"


def test_the_record_holds_codes_and_the_text_is_only_in_the_payload(db: Database) -> None:
    secret = "SENTINEL-FROM-THE-MODEL"
    bad = completion(f'{{"value": "{secret}", "label": "{secret}", "{secret}": 1}}')
    result = ask(db, FakeProvider(script(bad)), max_attempts=1)
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT to_jsonb(i)::text AS text FROM ai_invocation AS i WHERE id = %s",
            (result.final.id,),
        ).fetchone()
        payload_row = conn.execute(
            "SELECT raw_output FROM ai_invocation_payload WHERE invocation_id = %s",
            (result.final.id,),
        ).fetchone()
    assert row is not None
    assert secret not in row["text"]
    assert payload_row is not None
    assert secret in payload_row["raw_output"]


# --- refusing a call that cannot be made --------------------------------------------------------


def test_a_provider_without_structured_output_is_refused_before_anything_happens(
    db: Database,
) -> None:
    provider = FakeProvider(
        script(completion()),
        capabilities=ProviderCapabilities(structured_output=False, embeddings=False),
    )
    with pytest.raises(UnsupportedCapabilityError):
        ask(db, provider)
    assert provider.requests == []
    assert count(db, "ai_invocation") == 0
    assert count(db, "prompt_version") == 0


@pytest.mark.parametrize("name", ["", "Fake", "has space", "x" * 51])
def test_a_provider_name_that_cannot_be_recorded_is_refused_before_any_call(
    db: Database, name: str
) -> None:
    provider = FakeProvider(script(completion()), name=name)
    with pytest.raises(ValueError, match="provider name"):
        ask(db, provider)
    assert provider.requests == []


def test_variables_that_do_not_match_the_template_are_refused_before_any_call(
    db: Database,
) -> None:
    provider = FakeProvider(script(completion()))
    with pytest.raises(PromptRenderError):
        structured_output.generate(db, provider, ECHO, {"wrong": "x"})
    assert provider.requests == []
    assert count(db, "ai_invocation") == 0
    assert count(db, "prompt_version") == 0  # nothing was stored for a call that could not be made


@pytest.mark.parametrize("tokens", [-1, -500])
def test_a_token_count_that_makes_no_sense_is_dropped_not_recorded(
    db: Database, tokens: int
) -> None:
    result = ask(db, FakeProvider(script(completion(input_tokens=tokens, output_tokens=tokens))))
    assert result.outcome == "ok"
    assert (result.final.input_tokens, result.final.output_tokens) == (None, None)


# --- the prompt registry ------------------------------------------------------------------------


def test_using_a_prompt_twice_stores_one_version(db: Database) -> None:
    provider = FakeProvider({**script(completion()), **script(completion(), topic="plums")})
    first = ask(db, provider)
    second = ask(db, provider, topic="plums")
    assert first.final.prompt_version_id == second.final.prompt_version_id
    assert count(db, "prompt_version") == 1


def test_the_same_name_and_version_with_different_content_is_refused(db: Database) -> None:
    prompt_service.register_prompt(db, ECHO)
    edited = PromptDefinition(
        name=ECHO.name,
        version=ECHO.version,
        template=ECHO.template + " Be brief.",
        output_model=Answer,
    )
    with pytest.raises(PromptChangedError, match="without a new version"):
        prompt_service.register_prompt(db, edited)
    assert count(db, "prompt_version") == 1


def test_changed_content_with_a_new_version_number_is_a_new_prompt_version(db: Database) -> None:
    first = prompt_service.register_prompt(db, ECHO)
    edited = PromptDefinition(
        name=ECHO.name, version=2, template=ECHO.template + " Be brief.", output_model=Answer
    )
    second = prompt_service.register_prompt(db, edited)
    assert second.id != first.id
    assert prompt_service.register_prompt(db, ECHO) == first  # the old version is unchanged


def test_a_stored_prompt_version_holds_the_template_and_schema_it_was_registered_with(
    db: Database,
) -> None:
    stored = prompt_service.register_prompt(db, ECHO)
    assert stored.template == ECHO.template
    assert stored.output_schema == prompt_service.output_schema_text(Answer)
    assert stored.content_hash == prompt_service.content_hash(ECHO)


def test_two_workers_registering_the_same_prompt_at_once_store_it_once(db: Database) -> None:
    results = []
    barrier = threading.Barrier(6)

    def register() -> None:
        barrier.wait()
        results.append(prompt_service.register_prompt(db, ECHO))

    threads = [threading.Thread(target=register) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len({r.id for r in results}) == 1
    assert len(results) == 6
    assert count(db, "prompt_version") == 1


# --- transactions and logs ----------------------------------------------------------------------


def test_the_model_is_never_called_while_a_database_transaction_is_open(
    db: Database, writable_database_url: str
) -> None:
    idle_in_transaction: list[int] = []

    class Watching:
        name = "watching"
        capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

        def generate_structured(self, request: GenerationRequest) -> ProviderResult:
            with psycopg.connect(writable_database_url, autocommit=True) as watcher:
                row = watcher.execute(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND state LIKE 'idle in transaction%'"
                ).fetchone()
            assert row is not None
            idle_in_transaction.append(row[0])
            return completion()

    structured_output.generate(db, Watching(), ECHO, {"topic": TOPIC})
    assert idle_in_transaction == [0]


def test_a_model_call_is_refused_while_a_transaction_is_open(db: Database) -> None:
    """ADR-0014, enforced: the helper is the one place a call is made, and it checks."""
    provider = FakeProvider(script(completion()))
    with db.transaction(), pytest.raises(TransactionOpenError):
        ask(db, provider)
    assert provider.requests == []  # nothing was sent
    assert count(db, "ai_invocation") == 0
    assert count(db, "prompt_version") == 0  # nor registered
    assert ask(db, provider).outcome == "ok"  # and the same call is fine outside a transaction


def test_a_call_stays_recorded_even_if_the_work_after_it_rolls_back(db: Database) -> None:
    """The evidence of what the model said does not depend on what is done with it afterwards."""
    result = ask(db, FakeProvider(script(completion())))

    def work_that_fails() -> None:
        with db.transaction():
            raise RuntimeError("the work that used the answer failed")

    with pytest.raises(RuntimeError):
        work_that_fails()
    assert count(db, "ai_invocation") == 1
    assert invocation_service.get_invocation(db, result.final.id) == result.final


def test_nothing_the_model_or_the_caller_wrote_reaches_the_logs(
    db: Database, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    topic = "SENTINEL-IN-THE-INPUT"
    provider = FakeProvider(
        {
            **script(completion("SENTINEL-IN-THE-OUTPUT"), topic=topic),
            **script(
                completion('{"value": "SENTINEL-IN-A-VALUE", "label": "x"}'),
                topic=topic,
                after=("json_invalid",),
            ),
        }
    )
    ask(db, provider, topic=topic, capture_input=True)
    formatter = JsonFormatter()
    output = "\n".join(
        formatter.format(record) for record in caplog.records if record.name.startswith("medatlas")
    )
    assert "ai invocation" in output
    for sentinel in ("SENTINEL-IN-THE-INPUT", "SENTINEL-IN-THE-OUTPUT", "SENTINEL-IN-A-VALUE"):
        assert sentinel not in output


def test_the_log_line_for_a_call_names_identifiers_outcomes_and_durations(
    db: Database, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    result = ask(db, FakeProvider(script(completion())))
    entries = [
        getattr(record, "fields", {}) for record in caplog.records if record.name == "medatlas.ai"
    ]
    assert entries
    fields = entries[0]
    assert fields["invocation_id"] == str(result.final.id)
    assert (fields["prompt"], fields["prompt_version"], fields["attempt"]) == ("echo_test", 1, 1)
    assert (fields["provider"], fields["model"], fields["outcome"]) == ("fake", MODEL, "ok")
    assert fields["reason_codes"] == []
    assert isinstance(fields["latency_ms"], int)
