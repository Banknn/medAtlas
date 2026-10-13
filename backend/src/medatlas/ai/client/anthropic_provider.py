"""The Anthropic adapter: asks the Messages API for structured output over HTTPS.

A thin adapter written with the standard library only, so it adds no dependency and every byte it
sends is visible here (ADR-0016). It implements the provider interface of ADR-0014 and nothing more:

* it sends the rendered prompt as one user message and returns the text of the reply. The output
  schema is *not* sent as a provider-native constraint: the prompt template describes the shape, and
  the `ai` module validates the reply strictly whatever the provider promised (AI-ARCHITECTURE 6.1);
* it sends no sampling parameters unless asked (the current models reject them) and no `thinking`
  setting (thinking is on by default and cannot be disabled on the current models);
* expected problems come back as typed results: a refusal as `Refusal`; a rate limit, an outage, a
  timeout, a refused credential, or a rejected request as `ProviderFailure` with a code. It retries
  only what retrying can fix (429, 5xx, timeouts, connection errors), a bounded number of times,
  honouring `retry-after`, all inside one **wall-clock deadline** (`DEFAULT_DEADLINE_SECONDS`), so
  that one call, with its retries and waits, cannot outlast the worker's lease. The socket timeout
  alone would not do that: it limits each wait for the server, so a reply that trickles in keeps
  resetting it. The deadline is checked before every attempt and wait and between reads of the
  reply; a read already in progress can overrun it by at most one socket timeout;
* it never follows a redirect (the API key must not be forwarded to another host), never reads more
  than `MAX_RESPONSE_BYTES`, and never logs or raises with the request, the reply, an error message
  from the service, or the key. Logs carry the status, the attempt, the duration, and the request
  id.

Stub tests exercise it against a local server (tests/unit/test_anthropic_provider.py). Whether it
works against the real service is checked only by the opt-in live test (tests/live/), which is not
part of CI.
"""

import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from medatlas.ai.type.provider import (
    Completion,
    GenerationRequest,
    ProviderCapabilities,
    ProviderFailure,
    ProviderFailureCode,
    ProviderResult,
    Refusal,
)

logger = logging.getLogger("medatlas.ai.anthropic")

API_VERSION = "2023-06-01"
DEFAULT_BASE_URL = "https://api.anthropic.com"
# Thinking tokens count toward this limit, and it must leave room for the answer. A condition list
# is small; this is the documented default for a request that is not streamed.
DEFAULT_MAX_TOKENS = 16_000
DEFAULT_TIMEOUT_SECONDS = 90.0
# The most one `generate_structured` call may take, retries included. Worst case is this plus one
# socket timeout (390 s), inside the worker's 600 s lease (ADR-0013 amendment, ADR-0016).
DEFAULT_DEADLINE_SECONDS = 300.0
_READ_CHUNK = 64 * 1024
DEFAULT_MAX_RETRIES = 2
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_RETRY_AFTER_SECONDS = 20.0
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class AnthropicConfigError(Exception):
    """The adapter was set up wrongly. The message never contains the key."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could carry the API key to another host, so none is followed."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _failure_code_for_status(status: int) -> ProviderFailureCode:
    if status in {401, 403}:
        return "unauthorized"
    if status == 429:
        return "rate_limited"
    if 400 <= status < 500 and status not in {408, 409}:
        return "rejected_request"
    return "unavailable"


def _is_retryable(status: int) -> bool:
    return status in {408, 409, 429} or status >= 500


class AnthropicProvider:
    name = "anthropic"
    capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        deadline_seconds: float = DEFAULT_DEADLINE_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key or not api_key.isprintable() or api_key != api_key.strip():
            raise AnthropicConfigError("the Anthropic API key is missing or malformed")
        if not model:
            raise AnthropicConfigError("the Anthropic model is missing")
        parts = urlsplit(base_url)
        secure = parts.scheme == "https"
        local = parts.scheme == "http" and parts.hostname in _LOOPBACK_HOSTS
        if not (secure or local) or not parts.hostname:
            raise AnthropicConfigError("the Anthropic base URL must be https (or loopback http)")
        if max_tokens < 1 or timeout_seconds <= 0 or deadline_seconds <= 0 or max_retries < 0:
            raise AnthropicConfigError("max_tokens, timeouts, and retries must be positive")
        self._api_key = api_key
        self._model = model
        self._url = base_url.rstrip("/") + "/v1/messages"
        self._max_tokens = max_tokens
        self._timeout = timeout_seconds
        self._deadline = deadline_seconds
        self._max_retries = max_retries
        self._sleep = sleep
        self._opener = urllib.request.build_opener(_NoRedirect())

    def __repr__(self) -> str:  # the key is deliberately absent
        return f"AnthropicProvider(model={self._model!r}, url={self._url!r})"

    # --- the one operation ---------------------------------------------------------------------

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        body: dict[str, Any] = {
            "model": self._model,
            "max_tokens": request.parameters.max_output_tokens or self._max_tokens,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        if request.parameters.temperature is not None:
            body["temperature"] = request.parameters.temperature
        payload = json.dumps(body).encode("utf-8")

        deadline_at = time.monotonic() + self._deadline
        failure: ProviderFailure = ProviderFailure("unavailable")
        for attempt in range(self._max_retries + 1):
            if deadline_at - time.monotonic() <= 0:
                return ProviderFailure("timeout")  # no time left for another attempt
            status, headers, data, failure_code = self._post(payload, attempt, deadline_at)
            if failure_code is None and status is not None and 200 <= status < 300:
                return self._parse_success(data)
            code: ProviderFailureCode = failure_code or _failure_code_for_status(status or 0)
            failure = ProviderFailure(code)
            retryable = failure_code in {"timeout", "unavailable"} or (
                status is not None and _is_retryable(status)
            )
            if not retryable or attempt == self._max_retries:
                break
            delay = self._delay(attempt, headers)
            if deadline_at - time.monotonic() <= delay:
                break  # waiting would leave no time to ask again, so give up with this failure
            self._sleep(delay)
        return failure

    # --- helpers -------------------------------------------------------------------------------

    def _post(
        self, payload: bytes, attempt: int, deadline_at: float
    ) -> tuple[int | None, dict[str, str], bytes, ProviderFailureCode | None]:
        """One HTTP exchange: (status, headers, body, transport failure code).

        It never waits on the server for longer than the time left before `deadline_at`.
        """
        http_request = urllib.request.Request(  # noqa: S310  (scheme checked in __init__)
            self._url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-api-key": self._api_key,
                "anthropic-version": API_VERSION,
            },
        )
        started = time.monotonic()
        status: int | None = None
        headers: dict[str, str] = {}
        data = b""
        transport: ProviderFailureCode | None = None
        try:
            wait = min(self._timeout, max(deadline_at - time.monotonic(), 0.001))
            with self._opener.open(http_request, timeout=wait) as response:
                status = response.status
                headers = {k.lower(): v for k, v in response.headers.items()}
                data = _read_before(response, deadline_at)
        except urllib.error.HTTPError as error:
            status = error.code
            headers = {k.lower(): v for k, v in error.headers.items()}
            data = _read_before(error, deadline_at)
        except TimeoutError:
            transport = "timeout"
        except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
            # A timeout can surface wrapped; the message is never kept (it could name a host).
            reason = getattr(error, "reason", None)
            transport = "timeout" if isinstance(reason, TimeoutError) else "unavailable"
        if len(data) > MAX_RESPONSE_BYTES:
            data = b""
            transport = "unavailable"
        logger.info(
            "anthropic request",
            extra={
                "fields": {
                    "attempt": attempt + 1,
                    "status": status,
                    "transport_failure": transport,
                    "duration_ms": round((time.monotonic() - started) * 1000),
                    "request_id": headers.get("request-id"),
                }
            },
        )
        return status, headers, data, transport

    def _delay(self, attempt: int, headers: dict[str, str]) -> float:
        """Seconds to wait before trying again: `retry-after` if given, else 1, 2, 4 (capped)."""
        try:
            hinted = float(headers.get("retry-after", ""))
        except ValueError:
            hinted = 0.0
        return min(max(hinted, float(2**attempt)), MAX_RETRY_AFTER_SECONDS)

    def _parse_success(self, data: bytes) -> ProviderResult:
        try:
            reply = json.loads(data)
            blocks = reply["content"]
            if not isinstance(blocks, list):
                return ProviderFailure("unavailable")  # not a Messages reply
            texts = [
                block["text"]
                for block in blocks
                if isinstance(block, dict)
                and block.get("type") == "text"
                and isinstance(block.get("text"), str)
            ]
        except (ValueError, KeyError, TypeError):
            return ProviderFailure("unavailable")  # a reply that is not a Messages reply
        model = reply.get("model") if isinstance(reply.get("model"), str) else self._model
        if reply.get("stop_reason") == "refusal":
            return Refusal(model=model, text="".join(texts) or None)
        usage = reply.get("usage") if isinstance(reply.get("usage"), dict) else {}
        return Completion(
            text="".join(texts),
            model=model,
            input_tokens=_count(usage.get("input_tokens")),
            output_tokens=_count(usage.get("output_tokens")),
        )


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _read_before(stream: Any, deadline_at: float) -> bytes:
    """Read a reply, at most `MAX_RESPONSE_BYTES + 1` of it, giving up at the deadline.

    `read1` returns after one receive, so the deadline is checked as often as bytes arrive and a
    slow reply cannot hold the call open by dribbling.
    """
    reader = getattr(stream, "read1", stream.read)
    chunks: list[bytes] = []
    size = 0
    while size <= MAX_RESPONSE_BYTES:
        if time.monotonic() >= deadline_at:
            raise TimeoutError
        chunk: bytes = reader(min(_READ_CHUNK, MAX_RESPONSE_BYTES + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks)
