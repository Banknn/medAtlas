"""The Anthropic adapter against a **stub** server on this machine: no network, no key, no model.

These tests prove what the adapter does with the replies a real service is documented to send. They
cannot prove the real service accepts the adapter's requests: that is the opt-in live test in
`tests/live/`, which is separate and not part of CI.
"""

import json
import logging
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from medatlas.ai.client.anthropic_provider import (
    MAX_RESPONSE_BYTES,
    AnthropicConfigError,
    AnthropicProvider,
)
from medatlas.ai.type.provider import (
    Completion,
    GenerationParameters,
    GenerationRequest,
    ProviderFailure,
    Refusal,
)
from medatlas.platform.logging import JsonFormatter

KEY = "sk-ant-test-SENTINEL-KEY-0123456789"
PROMPT = "Read the note and answer in JSON. SENTINEL-PROMPT-TEXT"
REQUEST = GenerationRequest(prompt=PROMPT, output_schema={"type": "object"})


@dataclass
class Reply:
    status: int = 200
    body: bytes | dict[str, Any] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    hang_seconds: float = 0.0
    # Send the body one byte at a time with this pause after each: a reply that never goes silent.
    trickle_seconds: float = 0.0


def message(text: str = '{"items": []}', **extra: Any) -> dict[str, Any]:
    return {
        "id": "msg_stub",
        "type": "message",
        "model": "claude-stub-1-20260101",
        "role": "assistant",
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 41, "output_tokens": 9},
        **extra,
    }


class Stub:
    """A local server that answers from a script and remembers what it was asked."""

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                stub.requests.append(
                    {
                        "path": self.path,
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                        "body": json.loads(self.rfile.read(length)),
                    }
                )
                reply = stub.replies.pop(0) if stub.replies else Reply(500)
                if reply.hang_seconds:
                    threading.Event().wait(reply.hang_seconds)
                payload = (
                    reply.body if isinstance(reply.body, bytes) else json.dumps(reply.body).encode()
                )
                try:
                    self.send_response(reply.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    for name, value in reply.headers.items():
                        self.send_header(name, value)
                    self.end_headers()
                    if reply.trickle_seconds:
                        for byte in payload:
                            self.wfile.write(bytes([byte]))
                            self.wfile.flush()
                            threading.Event().wait(reply.trickle_seconds)
                    else:
                        self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the client gave up (a timeout test)

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True
        )

    def __enter__(self) -> "Stub":
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def sleeps() -> list[float]:
    return []


def adapter(stub: Stub, sleeps: list[float], **options: Any) -> AnthropicProvider:
    return AnthropicProvider(
        api_key=KEY,
        model="claude-opus-5-5",
        base_url=stub.url,
        sleep=sleeps.append,  # never really sleeps
        timeout_seconds=options.pop("timeout_seconds", 5.0),
        **options,
    )


@pytest.fixture
def stub_with() -> Iterator[Any]:
    stubs: list[Stub] = []

    def make(*replies: Reply) -> Stub:
        stub = Stub(*replies).__enter__()
        stubs.append(stub)
        return stub

    yield make
    for stub in stubs:
        stub.__exit__()


# --- what is sent -------------------------------------------------------------------------------


def test_the_request_is_a_messages_call_with_the_prompt_as_one_user_message(
    stub_with: Any, sleeps: list[float]
) -> None:
    stub = stub_with(Reply(body=message()))
    adapter(stub, sleeps).generate_structured(REQUEST)

    (seen,) = stub.requests
    assert seen["path"] == "/v1/messages"
    assert seen["headers"]["x-api-key"] == KEY
    assert seen["headers"]["anthropic-version"] == "2023-06-01"
    assert seen["headers"]["content-type"] == "application/json"
    assert seen["body"] == {
        "model": "claude-opus-5-5",
        "max_tokens": 16000,
        "messages": [{"role": "user", "content": PROMPT}],
    }


def test_no_sampling_parameter_thinking_setting_or_schema_is_sent_unless_asked(
    stub_with: Any, sleeps: list[float]
) -> None:
    """The current models reject sampling parameters and a disabled thinking setting (HTTP 400)."""
    stub = stub_with(Reply(body=message()))
    adapter(stub, sleeps).generate_structured(REQUEST)
    body = stub.requests[0]["body"]
    for forbidden in (
        "temperature",
        "top_p",
        "top_k",
        "thinking",
        "tools",
        "tool_choice",
        "system",
    ):
        assert forbidden not in body


def test_parameters_that_were_asked_for_are_sent(stub_with: Any, sleeps: list[float]) -> None:
    stub = stub_with(Reply(body=message()))
    request = GenerationRequest(
        prompt=PROMPT,
        output_schema={},
        parameters=GenerationParameters(temperature=0.0, max_output_tokens=500),
    )
    adapter(stub, sleeps).generate_structured(request)
    body = stub.requests[0]["body"]
    assert (body["temperature"], body["max_tokens"]) == (0.0, 500)


# --- what comes back ----------------------------------------------------------------------------


def test_the_text_model_and_usage_of_a_reply_become_a_completion(
    stub_with: Any, sleeps: list[float]
) -> None:
    stub = stub_with(Reply(body=message('{"items": [1]}')))
    result = adapter(stub, sleeps).generate_structured(REQUEST)
    assert result == Completion(
        text='{"items": [1]}', model="claude-stub-1-20260101", input_tokens=41, output_tokens=9
    )


def test_thinking_blocks_are_ignored_and_text_blocks_are_joined(
    stub_with: Any, sleeps: list[float]
) -> None:
    reply = message()
    reply["content"] = [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "text", "text": '{"items": '},
        {"type": "text", "text": "[]}"},
    ]
    stub = stub_with(Reply(body=reply))
    result = adapter(stub, sleeps).generate_structured(REQUEST)
    assert isinstance(result, Completion)
    assert result.text == '{"items": []}'


def test_a_refusal_stop_reason_becomes_a_refusal_not_a_completion(
    stub_with: Any, sleeps: list[float]
) -> None:
    reply = message("I can't help with that.", stop_reason="refusal")
    stub = stub_with(Reply(body=reply))
    result = adapter(stub, sleeps).generate_structured(REQUEST)
    assert result == Refusal(model="claude-stub-1-20260101", text="I can't help with that.")


def test_a_refusal_with_no_words_has_no_text(stub_with: Any, sleeps: list[float]) -> None:
    reply = message(stop_reason="refusal")
    reply["content"] = []
    result = adapter(stub_with(Reply(body=reply)), sleeps).generate_structured(REQUEST)
    assert result == Refusal(model="claude-stub-1-20260101", text=None)


def test_a_missing_model_or_usage_in_the_reply_is_tolerated(
    stub_with: Any, sleeps: list[float]
) -> None:
    reply = {"content": [{"type": "text", "text": "{}"}], "stop_reason": "end_turn"}
    result = adapter(stub_with(Reply(body=reply)), sleeps).generate_structured(REQUEST)
    assert result == Completion(text="{}", model="claude-opus-5-5")


def test_nonsense_token_counts_are_dropped(stub_with: Any, sleeps: list[float]) -> None:
    reply = message(usage={"input_tokens": -5, "output_tokens": "many"})
    result = adapter(stub_with(Reply(body=reply)), sleeps).generate_structured(REQUEST)
    assert isinstance(result, Completion)
    assert (result.input_tokens, result.output_tokens) == (None, None)


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"content": "nope"}', b'{"no": "content"}'])
def test_a_reply_that_is_not_a_messages_reply_is_a_failure(
    stub_with: Any, sleeps: list[float], body: bytes
) -> None:
    result = adapter(stub_with(Reply(body=body)), sleeps).generate_structured(REQUEST)
    assert result == ProviderFailure("unavailable")


def test_a_reply_over_the_size_limit_is_a_failure_not_read_into_memory(
    stub_with: Any, sleeps: list[float]
) -> None:
    huge = b'{"content": [{"type": "text", "text": "' + b"x" * (MAX_RESPONSE_BYTES + 10) + b'"}]}'
    result = adapter(stub_with(Reply(body=huge)), sleeps, max_retries=0).generate_structured(
        REQUEST
    )
    assert result == ProviderFailure("unavailable")


# --- failures and retries -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "rejected_request"),
        (404, "rejected_request"),
        (413, "rejected_request"),
        (422, "rejected_request"),
        (401, "unauthorized"),
        (403, "unauthorized"),
    ],
)
def test_a_request_the_service_refuses_is_not_retried(
    stub_with: Any, sleeps: list[float], status: int, code: str
) -> None:
    stub = stub_with(Reply(status=status, body={"type": "error", "error": {"message": "x"}}))
    result = adapter(stub, sleeps).generate_structured(REQUEST)
    assert result == ProviderFailure(code)  # type: ignore[arg-type]
    assert len(stub.requests) == 1
    assert sleeps == []


def test_a_rate_limit_is_retried_after_the_delay_the_service_asked_for(
    stub_with: Any, sleeps: list[float]
) -> None:
    stub = stub_with(Reply(status=429, headers={"retry-after": "7"}), Reply(body=message()))
    result = adapter(stub, sleeps).generate_structured(REQUEST)
    assert isinstance(result, Completion)
    assert len(stub.requests) == 2
    assert sleeps == [7.0]


def test_a_server_error_is_retried_with_a_growing_delay_and_then_given_up_on(
    stub_with: Any, sleeps: list[float]
) -> None:
    stub = stub_with(Reply(status=529), Reply(status=500), Reply(status=503))
    result = adapter(stub, sleeps).generate_structured(REQUEST)
    assert result == ProviderFailure("unavailable")
    assert len(stub.requests) == 3  # the first try and two retries, no more
    assert sleeps == [1.0, 2.0]


def test_persistent_rate_limiting_ends_as_rate_limited(stub_with: Any, sleeps: list[float]) -> None:
    stub = stub_with(Reply(status=429), Reply(status=429), Reply(status=429))
    assert adapter(stub, sleeps).generate_structured(REQUEST) == ProviderFailure("rate_limited")


def test_the_delay_is_capped_so_one_call_cannot_outlast_the_lease(
    stub_with: Any, sleeps: list[float]
) -> None:
    stub = stub_with(Reply(status=429, headers={"retry-after": "86400"}), Reply(body=message()))
    adapter(stub, sleeps).generate_structured(REQUEST)
    assert sleeps == [20.0]


def test_a_junk_retry_after_is_ignored(stub_with: Any, sleeps: list[float]) -> None:
    stub = stub_with(Reply(status=429, headers={"retry-after": "tomorrow"}), Reply(body=message()))
    adapter(stub, sleeps).generate_structured(REQUEST)
    assert sleeps == [1.0]


def test_retries_can_be_switched_off(stub_with: Any, sleeps: list[float]) -> None:
    stub = stub_with(Reply(status=500), Reply(body=message()))
    result = adapter(stub, sleeps, max_retries=0).generate_structured(REQUEST)
    assert result == ProviderFailure("unavailable")
    assert len(stub.requests) == 1


def test_a_reply_that_never_comes_is_a_timeout(stub_with: Any, sleeps: list[float]) -> None:
    stub = stub_with(Reply(hang_seconds=2.0), Reply(hang_seconds=2.0))
    result = adapter(stub, sleeps, timeout_seconds=0.3, max_retries=1).generate_structured(REQUEST)
    assert result == ProviderFailure("timeout")
    assert len(stub.requests) == 2  # a timeout is worth one more try


def test_nothing_listening_is_unavailable(sleeps: list[float]) -> None:
    provider = AnthropicProvider(
        api_key=KEY,
        model="m-1",
        base_url="http://127.0.0.1:9",  # the discard port: nothing answers
        sleep=sleeps.append,
        timeout_seconds=1.0,
        max_retries=1,
    )
    assert provider.generate_structured(REQUEST) == ProviderFailure("unavailable")
    assert sleeps == [1.0]


def test_a_redirect_is_never_followed_so_the_key_cannot_be_forwarded(
    stub_with: Any, sleeps: list[float]
) -> None:
    elsewhere = stub_with(Reply(body=message()))
    stub = stub_with(Reply(status=307, headers={"Location": elsewhere.url + "/v1/messages"}))
    result = adapter(stub, sleeps, max_retries=0).generate_structured(REQUEST)
    assert isinstance(result, ProviderFailure)
    assert elsewhere.requests == []  # the other host never saw the request, or the key


# --- secrets and content never leak -------------------------------------------------------------


def test_the_key_is_not_in_the_adapters_repr_or_configuration_errors() -> None:
    provider = AnthropicProvider(api_key=KEY, model="claude-opus-5-5")
    assert KEY not in repr(provider)
    assert KEY not in str(vars(provider).get("_url", ""))
    with pytest.raises(AnthropicConfigError) as error:
        AnthropicProvider(api_key=KEY + "\n", model="claude-opus-5-5")
    assert KEY not in str(error.value)


def test_neither_the_prompt_nor_the_reply_nor_the_key_nor_an_error_message_is_logged(
    stub_with: Any, sleeps: list[float], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    stub = stub_with(
        Reply(status=500, body={"error": {"message": "SENTINEL-FROM-THE-SERVICE"}}),
        Reply(body=message("SENTINEL-IN-THE-REPLY")),
    )
    adapter(stub, sleeps).generate_structured(REQUEST)
    logged = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    assert "anthropic request" in logged
    for secret in (
        KEY,
        "SENTINEL-PROMPT-TEXT",
        "SENTINEL-IN-THE-REPLY",
        "SENTINEL-FROM-THE-SERVICE",
    ):
        assert secret not in logged


def test_a_log_line_names_the_attempt_status_duration_and_request_id(
    stub_with: Any, sleeps: list[float], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    stub = stub_with(Reply(body=message(), headers={"request-id": "req_stub123"}))
    adapter(stub, sleeps).generate_structured(REQUEST)
    fields = [getattr(r, "fields", {}) for r in caplog.records if r.name == "medatlas.ai.anthropic"]
    assert fields[0]["attempt"] == 1
    assert fields[0]["status"] == 200
    assert fields[0]["request_id"] == "req_stub123"
    assert isinstance(fields[0]["duration_ms"], int)


# --- how it is set up ---------------------------------------------------------------------------


@pytest.mark.parametrize("key", ["", " ", "has space ", "line\nbreak"])
def test_a_missing_or_malformed_key_is_refused(key: str) -> None:
    with pytest.raises(AnthropicConfigError):
        AnthropicProvider(api_key=key, model="m-1")


@pytest.mark.parametrize(
    "url",
    ["http://api.anthropic.com", "http://evil.example", "ftp://x", "api.anthropic.com", "https://"],
)
def test_only_https_or_loopback_http_is_accepted(url: str) -> None:
    with pytest.raises(AnthropicConfigError):
        AnthropicProvider(api_key=KEY, model="m-1", base_url=url)


def test_https_and_loopback_http_are_accepted() -> None:
    AnthropicProvider(api_key=KEY, model="m-1", base_url="https://api.anthropic.com")
    AnthropicProvider(api_key=KEY, model="m-1", base_url="http://127.0.0.1:8080")
    AnthropicProvider(api_key=KEY, model="m-1", base_url="http://localhost:8080")


def test_it_declares_structured_output_and_no_embeddings() -> None:
    provider = AnthropicProvider(api_key=KEY, model="m-1")
    assert provider.name == "anthropic"
    assert provider.capabilities.structured_output is True
    assert provider.capabilities.embeddings is False


# --- one call has a wall-clock deadline, so it cannot outlast the worker's lease ----------------


def test_a_reply_that_trickles_in_is_cut_off_at_the_deadline_not_waited_for(
    sleeps: list[float],
) -> None:
    """The socket timeout resets with every byte, so only a deadline bounds this call."""
    slow = Reply(body=json.dumps(message()).encode(), trickle_seconds=0.05)
    with Stub(slow) as stub:
        provider = adapter(stub, sleeps, timeout_seconds=5.0, deadline_seconds=0.4, max_retries=0)
        started = time.monotonic()
        result = provider.generate_structured(REQUEST)
        elapsed = time.monotonic() - started
    assert result == ProviderFailure("timeout")
    assert elapsed < 2.0  # the body alone takes several seconds to arrive


def test_the_deadline_covers_the_retries_so_a_wait_that_would_overrun_it_is_not_taken(
    sleeps: list[float],
) -> None:
    with Stub(Reply(503, hang_seconds=0.2), Reply(200, message())) as stub:
        provider = adapter(stub, sleeps, deadline_seconds=0.3)
        result = provider.generate_structured(REQUEST)
        assert len(stub.requests) == 1  # it did not wait and ask again
    assert result == ProviderFailure("unavailable")
    assert sleeps == []


def test_a_call_whose_time_has_run_out_makes_no_further_attempt(sleeps: list[float]) -> None:
    with Stub(Reply(429, hang_seconds=0.15), Reply(200, message())) as stub:
        provider = adapter(stub, sleeps, deadline_seconds=0.1, max_retries=3)
        result = provider.generate_structured(REQUEST)
        assert len(stub.requests) == 1
    assert isinstance(result, ProviderFailure)


def test_a_normal_reply_inside_the_deadline_is_unaffected(sleeps: list[float]) -> None:
    with Stub(Reply(200, message('{"items": []}'))) as stub:
        result = adapter(stub, sleeps, deadline_seconds=5.0).generate_structured(REQUEST)
    assert isinstance(result, Completion)
    assert result.text == '{"items": []}'


def test_the_default_deadline_plus_one_socket_timeout_is_inside_the_workers_lease() -> None:
    """The worker's lease is ten minutes of silence (ADR-0013); a call must fit inside it."""
    from medatlas.ai.client import anthropic_provider as module
    from medatlas.processing.service import worker_service

    worst = module.DEFAULT_DEADLINE_SECONDS + module.DEFAULT_TIMEOUT_SECONDS
    assert worst < worker_service.ABANDONED_AFTER.total_seconds()


def test_a_deadline_that_is_not_positive_is_refused() -> None:
    with pytest.raises(AnthropicConfigError):
        AnthropicProvider(api_key=KEY, model="claude-opus-5-5", deadline_seconds=0)
