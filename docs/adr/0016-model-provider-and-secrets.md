# ADR-0016: The first model provider, its configuration, and where document text goes

**Status:** Accepted (2026-10-14, confirmed by the project owner). Written as Proposed in M5a. It uses the interface of
ADR-0014 and does not change it.

## Context
ADR-0014 selected no provider. M5a is the first milestone that needs a real one. The project owner chose the
Anthropic API through a thin adapter, to be built now without an API key, with stub tests clearly separate from a
live check.

## Decision
- **Provider:** the Anthropic Messages API (`POST /v1/messages`), reached by `ai/client/anthropic_provider.py`,
  which uses only the standard library: **no SDK and no new dependency**. Only the entry point and tests import it;
  a test checks that no service or controller does. Default model named in the docs: `claude-opus-5-5`.
- **Requests carry only** model, `max_tokens`, and the messages. No sampling parameters, thinking, or tool choice.
  No redirects; responses over 4 MiB are refused; 429, 5xx, and timeouts are retried at most twice with bounded
  backoff honouring `retry-after`, **all inside one wall-clock deadline of 300 seconds per call** (a socket timeout of
  90 seconds limits each wait, but resets with every byte, so only the deadline bounds a call; a read in progress can
  overrun it by one socket timeout, so a call takes 390 seconds at most, inside the worker's 600-second lease; a test
  checks that sum). A refusal stop reason becomes `Refusal`; every failure is a code only
  (`unavailable`, `timeout`, `rate_limited`, `unauthorized`, `rejected_request`). The model's own output is untrusted
  text, validated by the structured-output layer.
- **Configuration:** `MEDATLAS_AI_PROVIDER` (`replay` default | `anthropic`), `MEDATLAS_AI_MODEL` (required for
  `anthropic`), `MEDATLAS_ANTHROPIC_API_KEY`, `MEDATLAS_ANTHROPIC_BASE_URL` (https, or loopback http for stubs),
  `MEDATLAS_AI_RECORDINGS_FILE`. The key is read from the environment only, is never logged, repr'd, or stored, and is
  never committed. The worker refuses to start with `anthropic` and no key or model.
- **Data classification:** with `anthropic`, **the text of every document sent for extraction leaves this machine**.
  It may be used only with synthetic documents (AGENTS.md section 7) until a later ADR decides otherwise.
- **Verification boundary:** the adapter is verified in CI only against a local stub. `tests/live/` holds an opt-in
  live check (`MEDATLAS_LIVE_TESTS=1`, a key, `uv run pytest -m live tests/live`); it has **not been run** because no
  key was available when M5a was written.

## Consequences
Tests and CI never need a key or the network. A provider change means a new adapter behind the same interface.
Hosted-provider behaviour not covered by the stub (streaming, rate-limit shape, model availability) is unproven.

## Alternatives considered
The official SDK (adds a dependency whose types would sit beside the interface); a local model (none available
here); an orchestration framework (against ADR-0014).
