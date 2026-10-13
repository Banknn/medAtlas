"""Document text and model output must reach the facts endpoints and nowhere else.

Sentinels stand in for medical text. If the extraction path logs them, stores them in a run's error,
or returns them from an endpoint that is not meant to show document content, these tests fail
(ARCHITECTURE section 10).
"""

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from medatlas.ai.type.provider import Refusal
from medatlas.extraction.service import extract_stage
from medatlas.platform.logging import JsonFormatter
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    facts,
    run_worker,
    start_extract,
    start_parse,
)
from tests.extraction_support import ScriptedModel, always, proposal, reply

DOCUMENT_SENTINEL = "SENTINEL-DIAGNOSIS-TEXT"
MODEL_SENTINEL = "SENTINEL-MODEL-WORDS"
CONTENT = f"SYNTHETIC. The patient has {DOCUMENT_SENTINEL}.".encode()
GOOD = proposal("p1", DOCUMENT_SENTINEL)
RECORDED_MODEL = "recorded-model-1"


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    formatter = JsonFormatter()
    return "\n".join(
        formatter.format(record) for record in caplog.records if record.name.startswith("medatlas")
    )


def _queued(client: TestClient) -> tuple[dict[str, Any], str]:
    document = created_document(client, CONTENT, "note.txt")
    assign(client, document["id"], create_subject(client, "SYN-0001")["id"])
    start_parse(client, document)
    run_worker(client)
    return document, start_extract(client, document).json()["id"]


def _run_with(client: TestClient, model: ScriptedModel) -> None:
    run_worker(client, extract_stage.make_stage(model, model=RECORDED_MODEL))


def test_a_successful_extraction_logs_counts_and_no_text(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    document, run_id = _queued(app_client)
    _run_with(app_client, always(reply(GOOD), name="replay"))

    output = _logged(caplog)
    assert "run succeeded" in output
    assert DOCUMENT_SENTINEL not in output
    runs = app_client.get(f"{API}/processing-runs")
    one = app_client.get(f"{API}/processing-runs/{run_id}")
    started = start_extract(app_client, document)
    for response in (runs, one, started):
        assert DOCUMENT_SENTINEL not in response.text


def test_the_facts_endpoints_are_where_the_text_belongs_and_they_are_not_cached(
    app_client: TestClient,
) -> None:
    document, _ = _queued(app_client)
    _run_with(app_client, always(reply(GOOD), name="replay"))
    listed = facts(app_client, document)
    one = app_client.get(f"{API}/facts/{listed.json()['items'][0]['id']}")
    for response in (listed, one):
        assert DOCUMENT_SENTINEL in response.text
        assert response.headers["cache-control"] == "private, no-store"


def test_what_a_model_makes_up_is_not_logged_or_returned_anywhere(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    document, _ = _queued(app_client)
    invented = proposal("p1", f"{MODEL_SENTINEL} that is not in the note")
    _run_with(app_client, always(reply(GOOD, invented), name="replay"))

    output = _logged(caplog)
    runs = app_client.get(f"{API}/processing-runs", params={"limit": 100})
    listed = facts(app_client, document)
    for text in (output, runs.text, listed.text):
        assert MODEL_SENTINEL not in text


def test_a_refusal_keeps_the_models_explanation_out_of_the_run_and_the_logs(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    document, run_id = _queued(app_client)
    refusing = ScriptedModel(
        lambda request: Refusal(model=RECORDED_MODEL, text=f"{MODEL_SENTINEL} {DOCUMENT_SENTINEL}"),
        name="replay",
    )
    _run_with(app_client, refusing)

    run = app_client.get(f"{API}/processing-runs/{run_id}")
    assert run.json()["error_code"] == "model_refused"
    for text in (_logged(caplog), run.text, facts(app_client, document).text):
        assert MODEL_SENTINEL not in text
        assert DOCUMENT_SENTINEL not in text


def test_a_provider_that_crashes_with_text_in_its_error_leaks_nothing(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _, run_id = _queued(app_client)

    def crash(request: object) -> str:
        raise RuntimeError(f"failed on {DOCUMENT_SENTINEL} {MODEL_SENTINEL}")

    _run_with(app_client, ScriptedModel(crash, name="replay"))

    run = app_client.get(f"{API}/processing-runs/{run_id}")
    # The structured-output helper contains an adapter's crash and reports it as an unavailable
    # provider; only the exception's class and frames are logged, never its message.
    assert run.json()["error_code"] == "provider_unavailable"
    output = _logged(caplog)
    assert "provider adapter raised" in output
    for text in (output, run.text):
        assert DOCUMENT_SENTINEL not in text
        assert MODEL_SENTINEL not in text
