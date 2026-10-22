"""`python -m medatlas integrity check` (M9, ADR-0022, D4): the report, and the exit code.

Exit 0 means every check ran and none found a violation; 1, a violation; 2, that something could not
be checked (a schema that is not up to date, a database that cannot be reached). The command runs
`main()` in this process against a private, freshly migrated database. What it prints is codes,
counts, and ids.
"""

import psycopg
import pytest
from psycopg.rows import DictRow

from medatlas.__main__ import main
from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.db import Database
from tests.db.provenance_helpers import SENTINEL_WORDS, populate, tamper


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, writable_database_url: str) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)


def test_a_clean_database_exits_0_and_lists_every_check(
    cli_env: None, db: Database, store: BlobStore, capsys: pytest.CaptureFixture[str]
) -> None:
    populate(db, store)
    assert main(["integrity", "check"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("integrity check: PASSED\n")
    assert "21 checks: 21 passed, 0 failed, 0 not run; 0 violations" in out
    assert "quote.span_text" in out
    assert "examined 5 facts" in out  # a count is shown with its unit
    assert "not covered by these checks: concept_mappings, stored_bytes, segment_text" in out
    for word in SENTINEL_WORDS:
        assert word not in out


def test_a_violation_exits_1_names_the_record_and_prints_no_words(
    cli_env: None,
    db: Database,
    store: BlobStore,
    conn: psycopg.Connection[DictRow],
    capsys: pytest.CaptureFixture[str],
) -> None:
    populate(db, store)
    tamper(conn, "UPDATE source_span SET quote = 'altered'")
    assert main(["integrity", "check", "--limit", "1"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("integrity check: FAILED\n")
    line = next(line for line in out.splitlines() if line.startswith("  quote.span_text"))
    assert "FAILED" in line
    assert "      source_span " in out
    assert "(fact " in out
    assert "... and " in out  # the listing was cut at 1; the count is complete
    for word in (*SENTINEL_WORDS, "altered"):
        assert word not in out


def test_a_schema_that_is_not_up_to_date_exits_2_and_prints_nothing_to_stdout(
    monkeypatch: pytest.MonkeyPatch,
    empty_database_url: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", empty_database_url)
    assert main(["integrity", "check"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "integrity check not run: schema_out_of_date" in captured.err


def test_a_database_that_cannot_be_reached_exits_2_without_the_drivers_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", "postgresql://medatlas:SENTINEL-PW@127.0.0.1:1/x")
    monkeypatch.setenv("MEDATLAS_DB_CONNECT_TIMEOUT_SECONDS", "1")
    assert main(["integrity", "check"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    # The connection pool logs its own failed attempts (host and port, never a password).
    assert captured.err.strip().splitlines()[-1] == (
        "integrity check not run: the database could not be reached"
    )
    assert "SENTINEL-PW" not in captured.err


def test_a_negative_limit_is_refused_by_the_parser() -> None:
    with pytest.raises(SystemExit) as refused:
        main(["integrity", "check", "--limit", "-1"])
    assert refused.value.code == 2
