"""The provider contract: what any provider must do, run against both offline providers.

A future real adapter joins this file by adding a factory to `FACTORIES`. Normal CI never calls a
live model, so only the fake and the replay provider are here.
"""

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.client.replay_provider import (
    CompletionRecording,
    FailureRecording,
    RecordingFileError,
    RefusalRecording,
    ReplayProvider,
)
from medatlas.ai.type.provider import (
    Completion,
    GenerationRequest,
    Provider,
    ProviderFailure,
    ProviderResult,
    Refusal,
)

# A factory builds a provider that answers the given requests with the given results.
Answers = Sequence[tuple[GenerationRequest, ProviderResult]]
Factory = Callable[[Answers], Provider]


def _fake(answers: Answers) -> Provider:
    return FakeProvider({request.input_hash: [result] for request, result in answers})


def _replay(answers: Answers) -> Provider:
    recordings: list[CompletionRecording | RefusalRecording | FailureRecording] = []
    for request, result in answers:
        match result:
            case Completion():
                recordings.append(
                    CompletionRecording(
                        kind="completion",
                        input=request.prompt,
                        model=result.model,
                        output=result.text,
                    )
                )
            case Refusal():
                recordings.append(
                    RefusalRecording(
                        kind="refusal", input=request.prompt, model=result.model, output=result.text
                    )
                )
            case ProviderFailure():
                recordings.append(
                    FailureRecording(kind="failure", input=request.prompt, code=result.code)
                )
    return ReplayProvider(recordings)


FACTORIES = {"fake": _fake, "replay": _replay}


@pytest.fixture(params=sorted(FACTORIES))
def factory(request: pytest.FixtureRequest) -> Factory:
    return FACTORIES[request.param]


def ask(text: str) -> GenerationRequest:
    return GenerationRequest(prompt=text, output_schema={"type": "object"})


def test_a_provider_has_a_lowercase_name_and_declares_what_it_can_do(factory: Factory) -> None:
    provider = factory([])
    assert provider.name.isidentifier()
    assert provider.name == provider.name.lower()
    assert provider.capabilities.structured_output is True
    # No provider supports embeddings before M12, and the interface has no method for them.
    assert provider.capabilities.embeddings is False
    assert not hasattr(provider, "embed")


def test_a_known_input_gets_its_completion(factory: Factory) -> None:
    question = ask("question one")
    provider = factory([(question, Completion(text='{"a": 1}', model="m-1"))])
    result = provider.generate_structured(question)
    assert result == Completion(text='{"a": 1}', model="m-1")


def test_a_known_input_can_get_a_refusal(factory: Factory) -> None:
    question = ask("question two")
    provider = factory([(question, Refusal(model="m-1", text="no"))])
    assert provider.generate_structured(question) == Refusal(model="m-1", text="no")


def test_a_known_input_can_get_a_failure(factory: Factory) -> None:
    question = ask("question three")
    provider = factory([(question, ProviderFailure("unavailable"))])
    assert provider.generate_structured(question) == ProviderFailure("unavailable")


def test_an_unknown_input_is_a_failure_not_an_invented_answer(factory: Factory) -> None:
    provider = factory([(ask("known"), Completion(text="{}", model="m-1"))])
    assert provider.generate_structured(ask("unknown")) == ProviderFailure("no_recorded_response")


def test_the_answer_depends_on_the_whole_input_not_on_its_start(factory: Factory) -> None:
    provider = factory([(ask("question"), Completion(text="{}", model="m-1"))])
    assert provider.generate_structured(ask("question ")) == ProviderFailure("no_recorded_response")


# --- behaviour that belongs to one of the two ---------------------------------------------------


def test_a_replay_gives_the_same_input_the_same_answer_every_time() -> None:
    question = ask("question four")
    replay = _replay([(question, Completion(text='{"a": 2}', model="m-1"))])
    first = replay.generate_structured(question)
    assert first == Completion(text='{"a": 2}', model="m-1")
    assert [replay.generate_structured(question) for _ in range(3)] == [first] * 3
    # Neither the schema nor the parameters are part of the key: the rendered input is.
    other = GenerationRequest(prompt="question four", output_schema={"different": True})
    assert replay.generate_structured(other) == first


def test_a_fake_hands_out_scripted_answers_in_order_and_then_runs_out() -> None:
    question = ask("retry me")
    fake = FakeProvider(
        {
            question.input_hash: [
                Completion(text="not json", model="m-1"),
                Completion(text="{}", model="m-1"),
            ]
        }
    )
    assert fake.generate_structured(question) == Completion(text="not json", model="m-1")
    assert fake.generate_structured(question) == Completion(text="{}", model="m-1")
    assert fake.generate_structured(question) == ProviderFailure("no_recorded_response")
    assert [r.prompt for r in fake.requests] == ["retry me"] * 3


def test_a_replay_counts_the_recordings_nothing_asked_for() -> None:
    replay = ReplayProvider(
        [
            CompletionRecording(kind="completion", input="a", model="m-1", output="{}"),
            CompletionRecording(kind="completion", input="b", model="m-1", output="{}"),
        ]
    )
    assert replay.unused_recordings == 2
    replay.generate_structured(ask("a"))
    replay.generate_structured(ask("a"))
    assert replay.unused_recordings == 1


def test_a_replay_refuses_two_recordings_with_the_same_input() -> None:
    same = CompletionRecording(kind="completion", input="a", model="m-1", output="{}")
    with pytest.raises(RecordingFileError):
        ReplayProvider([same, same])


# --- the recordings file ------------------------------------------------------------------------


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "recordings.json"
    path.write_text(text, encoding="utf-8")
    return path


GOOD_FILE = (
    '{"synthetic": true, "description": "d", "interactions": ['
    '{"kind": "completion", "input": "q", "model": "m-1", "output": "{}"},'
    '{"kind": "refusal", "input": "r", "model": "m-1"},'
    '{"kind": "failure", "input": "f", "code": "unavailable"}]}'
)


def test_a_recordings_file_loads_and_answers(tmp_path: Path) -> None:
    replay = ReplayProvider.from_file(_write(tmp_path, GOOD_FILE))
    assert replay.generate_structured(ask("q")) == Completion(text="{}", model="m-1")
    assert replay.generate_structured(ask("r")) == Refusal(model="m-1", text=None)
    assert replay.generate_structured(ask("f")) == ProviderFailure("unavailable")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        "[]",
        GOOD_FILE.replace('"synthetic": true', '"synthetic": false'),
        GOOD_FILE.replace('"synthetic": true, ', ""),
        GOOD_FILE.replace('"kind": "completion"', '"kind": "mystery"'),
        GOOD_FILE.replace('"model": "m-1", "output": "{}"', '"model": "m 1", "output": "{}"'),
        GOOD_FILE.replace('"output": "{}"}', '"output": "{}", "extra": 1}'),
        GOOD_FILE.replace('"output": "{}"', '"output": 3'),
        GOOD_FILE.replace('"code": "unavailable"', '"code": "on_fire"'),
    ],
)
def test_a_malformed_recordings_file_is_refused(tmp_path: Path, text: str) -> None:
    with pytest.raises(RecordingFileError):
        ReplayProvider.from_file(_write(tmp_path, text))


def test_a_missing_recordings_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RecordingFileError):
        ReplayProvider.from_file(tmp_path / "absent.json")


def test_the_error_for_a_bad_file_does_not_quote_its_content(tmp_path: Path) -> None:
    path = _write(tmp_path, '{"synthetic": true, "SENTINEL-IN-FILE": 1}')
    with pytest.raises(RecordingFileError) as error:
        ReplayProvider.from_file(path)
    assert "SENTINEL-IN-FILE" not in str(error.value)
