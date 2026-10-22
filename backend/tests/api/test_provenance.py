"""The provenance and data-health endpoints (M9, ADR-0022, D4).

What must hold: a fact's provenance is the fact exactly as the fact endpoints return it plus its
document, its history, and its runs with the calls they made; it carries no model input or output,
no prompt text, no hash of either, and no storage path; a purged payload is stated and changes
nothing else; the data-health report holds codes, counts, and ids and never a word of the document;
the report is refused with 503 when the schema is not up to date; and neither response is cached.
"""

import json
import logging
from datetime import timedelta
from typing import Any

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row

from medatlas.ai.service import invocation_service
from medatlas.platform.config import Settings
from medatlas.platform.logging import JsonFormatter
from medatlas.provenance.repo import integrity_repo
from tests.api.helpers import API
from tests.db.provenance_helpers import SENTINEL_WORDS, Populated, populate, tamper

# Keys no response of these endpoints may contain: the internals of a model call and of storage.
FORBIDDEN_KEYS = {
    "raw_output",
    "captured_input",
    "input_hash",
    "output_hash",
    "input_ids",
    "template",
    "output_schema",
    "prompt_version_id",
    "storage_ref",
}


def _keys(value: Any, path: str = "") -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            found.add((path, key))
            found |= _keys(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for child in value:
            found |= _keys(child, path)
    return found


@pytest.fixture
def populated(app_client: TestClient) -> Populated:
    app: FastAPI = app_client.app  # type: ignore[assignment]
    return populate(app.state.db, app.state.blob_store)


def _provenance(client: TestClient, populated: Populated, fact_type: str) -> dict[str, Any]:
    fact_id = populated.facts[fact_type].id
    response = client.get(f"{API}/facts/{fact_id}/provenance")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- a fact's provenance --------------------------------------------------------------------------


def test_the_provenance_of_a_fact_has_the_fact_its_document_its_history_and_its_runs(
    app_client: TestClient, populated: Populated
) -> None:
    body = _provenance(app_client, populated, "observation")
    fact_id = str(populated.facts["observation"].id)

    # The fact is what the fact endpoint returns.
    assert body["fact"] == app_client.get(f"{API}/facts/{fact_id}").json()
    assert body["document"]["document_id"] == str(populated.document.id)
    assert (body["document"]["version_number"], body["document"]["file_name"]) == (
        1,
        populated.document.latest_version.original_filename,
    )
    assert len(body["document"]["content_hash"]) == 64
    assert [r["revision_number"] for r in body["history"]["revisions"]] == [1, 2]
    assert [d["decision"] for d in body["history"]["decisions"]] == ["correct"]

    first, second = body["runs"]
    assert (first["is_producer"], second["is_producer"]) == (True, False)
    assert first["prompt"] == {"name": "extract_facts", "version": 2}
    assert first["parse"]["status"] == "succeeded"
    assert first["calls"][0]["outcome"] == "ok"
    assert {e["id"] for e in body["fact"]["evidence"]} == {
        evidence_id for run in body["runs"] for evidence_id in run["evidence_ids"]
    }


def test_a_response_never_carries_a_model_call_s_text_a_prompt_a_hash_or_a_path(
    app_client: TestClient, populated: Populated
) -> None:
    body = _provenance(app_client, populated, "condition")
    text = json.dumps(body)

    for path, key in _keys(body):
        assert key not in FORBIDDEN_KEYS, (path, key)
        if key == "content":  # a revision's own wording is the only `content` there is
            assert path == "history.revisions", path

    app: FastAPI = app_client.app  # type: ignore[assignment]
    with app.state.db.transaction() as conn:
        rows = conn.execute(
            "SELECT input_hash, output_hash, raw_output FROM ai_invocation i "
            "JOIN ai_invocation_payload p ON p.invocation_id = i.id"
        ).fetchall()
        template = conn.execute("SELECT template FROM prompt_version LIMIT 1").fetchone()
    assert rows
    for row in rows:
        assert row["input_hash"] not in text
        assert row["output_hash"] not in text
        assert row["raw_output"] not in text
    assert template is not None
    assert template["template"][:60] not in text
    assert "<note>" not in text
    assert "storage" not in text.lower()


def test_the_response_is_not_cached(app_client: TestClient, populated: Populated) -> None:
    response = app_client.get(f"{API}/facts/{populated.facts['condition'].id}/provenance")
    assert response.headers["cache-control"] == "private, no-store"


def test_a_rejected_fact_and_a_reopened_one_can_be_read(
    app_client: TestClient, populated: Populated
) -> None:
    rejected = _provenance(app_client, populated, "medication_statement")
    assert rejected["fact"]["verification_state"] == "rejected"
    assert [d["decision"] for d in rejected["history"]["decisions"]] == ["reject"]
    reopened = _provenance(app_client, populated, "event")
    assert reopened["fact"]["verification_state"] == "unverified"
    assert [d["decision"] for d in reopened["history"]["decisions"]] == ["verify", "reopen"]


def test_a_purged_payload_is_stated_and_changes_nothing_else(
    app_client: TestClient, populated: Populated
) -> None:
    before = _provenance(app_client, populated, "condition")
    app: FastAPI = app_client.app  # type: ignore[assignment]
    assert invocation_service.purge_payloads(app.state.db, older_than=timedelta(0)) > 0
    after = _provenance(app_client, populated, "condition")

    def states(body: dict[str, Any]) -> set[str]:
        return {c["payload_state"] for run in body["runs"] for c in run["calls"]}

    assert states(before) == {"retained"}
    assert states(after) == {"purged"}
    for body in (before, after):
        for run in body["runs"]:
            for call in run["calls"]:
                call["payload_state"] = "-"
    assert before == after


def test_an_unknown_fact_is_a_404_problem(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/facts/00000000-0000-4000-8000-000000000000/provenance")
    assert (response.status_code, response.json()["code"]) == (404, "fact_not_found")
    assert response.headers["content-type"].startswith("application/problem+json")


def test_a_malformed_fact_id_is_a_422(app_client: TestClient) -> None:
    assert app_client.get(f"{API}/facts/not-an-id/provenance").status_code == 422


# --- the data-health report -----------------------------------------------------------------------


def _report(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get(f"{API}/integrity", params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body: dict[str, Any] = response.json()
    return body


def test_a_clean_database_has_a_passed_report_that_says_what_it_does_not_cover(
    app_client: TestClient, populated: Populated
) -> None:
    body = _report(app_client)
    assert body["status"] == "passed"
    assert len(body["checks"]) == 21
    assert {c["status"] for c in body["checks"]} == {"passed"}
    assert all(c["violations"] == 0 and c["listed"] == [] for c in body["checks"])
    assert any(c["examined"] > 0 for c in body["checks"])
    assert body["not_covered"] == ["concept_mappings", "stored_bytes", "segment_text"]
    assert body["limit"] == 20


def test_a_broken_database_has_a_failed_report_with_the_record_and_no_words(
    app_client: TestClient, populated: Populated
) -> None:
    app: FastAPI = app_client.app  # type: ignore[assignment]
    with psycopg.connect(
        app.state.settings.database_url, autocommit=True, row_factory=dict_row
    ) as c:
        tamper(c, "UPDATE source_span SET quote = %s", "x" * 5)
    body = _report(app_client)
    assert body["status"] == "failed"
    quote = next(c for c in body["checks"] if c["code"] == "quote.span_text")
    assert (quote["status"], quote["violations"]) == ("failed", len(quote["listed"]))
    assert {v["record_kind"] for v in quote["listed"]} == {"source_span"}
    assert all(v["fact_id"] for v in quote["listed"])
    text = json.dumps(body)
    for word in (*SENTINEL_WORDS, "xxxxx"):
        assert word not in text


def test_the_limit_caps_the_listing_and_never_the_count(
    app_client: TestClient, populated: Populated
) -> None:
    app: FastAPI = app_client.app  # type: ignore[assignment]
    with psycopg.connect(
        app.state.settings.database_url, autocommit=True, row_factory=dict_row
    ) as c:
        tamper(c, "UPDATE source_span SET quote = %s", "y")
    capped = next(
        c for c in _report(app_client, limit=1)["checks"] if c["code"] == "quote.span_text"
    )
    assert len(capped["listed"]) == 1
    assert capped["violations"] > 1
    none = next(c for c in _report(app_client, limit=0)["checks"] if c["code"] == "quote.span_text")
    assert (none["listed"], none["violations"]) == ([], capped["violations"])


@pytest.mark.parametrize("limit", ["-1", "101", "many"])
def test_a_limit_outside_the_range_is_a_422(app_client: TestClient, limit: str) -> None:
    assert app_client.get(f"{API}/integrity", params={"limit": limit}).status_code == 422


def test_a_database_that_is_not_migrated_is_refused_with_a_503(
    unmigrated_client: TestClient,
) -> None:
    response = unmigrated_client.get(f"{API}/integrity")
    assert (response.status_code, response.json()["code"]) == (503, "schema_out_of_date")
    assert response.headers["content-type"].startswith("application/problem+json")


def test_the_report_leaves_the_database_as_it_found_it(
    app_client: TestClient, populated: Populated, writable_settings: Settings
) -> None:
    def counts() -> dict[str, int]:
        with psycopg.connect(writable_settings.database_url, row_factory=dict_row) as connection:
            tables = connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
            ).fetchall()
            found: dict[str, int] = {}
            for table in tables:
                query = sql.SQL("SELECT count(*) AS n FROM {}").format(
                    sql.Identifier(table["tablename"])
                )
                row = connection.execute(query).fetchone()
                assert row is not None
                found[table["tablename"]] = int(row["n"])
            return found

    before = counts()
    _report(app_client)
    assert counts() == before
    assert before["fact"] == 5


# --- logs ---------------------------------------------------------------------------------------


def test_the_logs_of_both_endpoints_hold_no_document_text_and_no_driver_message(
    app_client: TestClient, populated: Populated, caplog: pytest.LogCaptureFixture
) -> None:
    app: FastAPI = app_client.app  # type: ignore[assignment]
    with psycopg.connect(
        app.state.settings.database_url, autocommit=True, row_factory=dict_row
    ) as c:
        tamper(c, "UPDATE source_span SET quote = %s", "SENTINEL-TAMPERED-QUOTE")
    broken = integrity_repo.CheckSql(
        examined="SELECT count(*) AS n FROM SENTINEL_NO_SUCH_TABLE",
        violations="SELECT NULL::uuid AS record_id, NULL::uuid AS fact_id",
    )
    caplog.set_level(logging.INFO)
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(integrity_repo.CHECK_SQL, "state.payload", broken)
        assert _report(app_client)["status"] == "failed"
    app_client.get(f"{API}/facts/{populated.facts['condition'].id}/provenance")

    records = [r for r in caplog.records if r.name.startswith("medatlas")]
    output = "\n".join(JsonFormatter().format(record) for record in records)
    assert "integrity checks finished" in output
    assert "an integrity check could not run" in output
    for sentinel in (*SENTINEL_WORDS, "SENTINEL-TAMPERED-QUOTE", "SENTINEL_NO_SUCH_TABLE"):
        assert sentinel.lower() not in output.lower()
