"""The developer commands: `ai show`, `ai purge`, and `eval run`.

They run `main()` in this process against a private, freshly migrated database.
"""

import json
from pathlib import Path
from uuid import uuid4

import pytest

from medatlas.__main__ import main
from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import structured_output
from medatlas.evaluation.service.smoke_task import DATASET_FILE, RECORDINGS_FILE
from medatlas.platform.db import Database
from tests.ai_support import ECHO, completion, key


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, writable_database_url: str) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)
    monkeypatch.delenv("MEDATLAS_AI_PAYLOAD_RETENTION_DAYS", raising=False)


@pytest.fixture
def database(writable_database_url: str) -> Database:
    return Database(writable_database_url, max_size=2)


def first_invocation_id(database: Database) -> str:
    database.open()
    try:
        with database.transaction() as conn:
            row = conn.execute(
                "SELECT i.id FROM ai_invocation AS i JOIN eval_result AS r "
                "ON r.ai_invocation_id = i.id JOIN eval_case AS c ON c.id = r.eval_case_id "
                "WHERE c.case_key = 'single-item'"
            ).fetchone()
    finally:
        database.close()
    assert row is not None
    return str(row["id"])


# --- eval run -----------------------------------------------------------------------------------


def test_eval_run_prints_the_scores_and_each_cases_outcome(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["eval", "run"]) == 0
    out = capsys.readouterr().out
    assert "dataset: toy-structured-output v1 (8 cases)" in out
    assert "provider: replay" in out
    assert "outcomes: ok=5 refused=1 schema_invalid=1 unparseable=1" in out
    assert "retried: 4" in out
    assert "parse rate: 0.750" in out
    assert "schema-valid rate: 0.625" in out
    assert "  single-item: ok (1 attempt(s))" in out
    assert "  wrong-type: schema_invalid (2 attempt(s))" in out
    assert "recording(s) were not used" not in out


def test_eval_run_twice_loads_the_dataset_once_and_scores_the_same(
    cli_env: None, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    assert main(["eval", "run"]) == 0
    first = capsys.readouterr().out
    assert main(["eval", "run"]) == 0
    second = capsys.readouterr().out

    def scores(text: str) -> list[str]:
        return [line for line in text.splitlines() if not line.startswith("evaluation run:")]

    assert scores(first) == scores(second)
    database.open()
    try:
        with database.transaction() as conn:
            counts = conn.execute(
                "SELECT (SELECT count(*) FROM eval_dataset) AS datasets, "
                "(SELECT count(*) FROM eval_run) AS runs, "
                "(SELECT count(*) FROM eval_result) AS results"
            ).fetchone()
    finally:
        database.close()
    assert counts == {"datasets": 1, "runs": 2, "results": 16}


def test_eval_run_with_a_broken_recordings_file_stops_with_a_short_error(
    cli_env: None, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = tmp_path / "recordings.json"
    bad.write_text('{"synthetic": true, "SENTINEL-IN-FILE": 1}', encoding="utf-8")
    assert main(["eval", "run", "--recordings-file", str(bad)]) == 1
    err = capsys.readouterr().err
    assert "cannot read recordings file recordings.json" in err
    assert "SENTINEL-IN-FILE" not in err


def test_eval_run_with_a_changed_dataset_under_the_same_version_stops(
    cli_env: None, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(["eval", "run"]) == 0
    capsys.readouterr()
    edited = json.loads(DATASET_FILE.read_text())
    edited["cases"][0]["input"] += " (edited)"
    path = tmp_path / "edited.json"
    path.write_text(json.dumps(edited), encoding="utf-8")
    assert main(["eval", "run", "--dataset-file", str(path)]) == 1
    assert "without a new version" in capsys.readouterr().err


def test_eval_run_reports_recordings_that_nothing_used(
    cli_env: None, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    data = json.loads(RECORDINGS_FILE.read_text())
    data["interactions"].append(
        {
            "kind": "completion",
            "input": "a stale input",
            "model": "recorded-model-1",
            "output": "{}",
        }
    )
    path = tmp_path / "recordings.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["eval", "run", "--recordings-file", str(path)]) == 0
    assert "note: 1 recording(s) were not used by this dataset" in capsys.readouterr().out


# --- ai show ------------------------------------------------------------------------------------


def test_ai_show_prints_the_record_and_not_the_model_text(
    cli_env: None, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    main(["eval", "run"])
    capsys.readouterr()
    invocation_id = first_invocation_id(database)

    assert main(["ai", "show", invocation_id]) == 0
    out = capsys.readouterr().out
    assert f"invocation: {invocation_id}" in out
    for line in ("provider: replay", "model: recorded-model-1", "outcome: ok", "attempt: 1"):
        assert line in out
    assert "payload_state: retained" in out
    assert "plum jam" not in out  # the model's words and the input are not in the record


def test_ai_show_prints_the_payload_only_on_request(
    cli_env: None, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    main(["eval", "run", "--capture-input"])
    capsys.readouterr()
    invocation_id = first_invocation_id(database)

    assert main(["ai", "show", invocation_id, "--payload"]) == 0
    out = capsys.readouterr().out
    assert "--- raw model output (untrusted; control characters shown as escapes) ---" in out
    assert '{"items": [{"name": "plum jam", "quantity": 4}]}' in out
    assert "--- captured input ---" in out
    assert "Shelf A holds 4 jars of plum jam." in out


def test_ai_show_says_when_the_payload_was_purged(
    cli_env: None, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    main(["eval", "run"])
    main(["ai", "purge", "--older-than-days", "0"])
    capsys.readouterr()
    assert main(["ai", "show", first_invocation_id(database), "--payload"]) == 0
    out = capsys.readouterr().out
    assert "payload_state: purged" in out
    assert "payload: purged at" in out
    assert "plum jam" not in out


def test_ai_show_for_an_unknown_invocation_is_an_error(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    unknown = uuid4()
    assert main(["ai", "show", str(unknown)]) == 1
    assert f"no AI invocation {unknown}" in capsys.readouterr().err


def test_ai_show_needs_an_id_that_is_a_uuid(cli_env: None) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["ai", "show", "not-an-id"])
    assert stop.value.code == 2


# --- ai purge -----------------------------------------------------------------------------------


def test_ai_purge_without_any_window_does_nothing_and_says_why(
    cli_env: None, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    main(["eval", "run"])
    capsys.readouterr()
    assert main(["ai", "purge"]) == 2
    assert "no retention window" in capsys.readouterr().err
    assert count_purged(database) == 0


def test_ai_purge_uses_the_retention_setting_when_no_window_is_given(
    cli_env: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    database: Database,
) -> None:
    main(["eval", "run"])
    capsys.readouterr()
    monkeypatch.setenv("MEDATLAS_AI_PAYLOAD_RETENTION_DAYS", "1")
    assert main(["ai", "purge"]) == 0
    assert "purged the stored text of 0 AI call(s) older than 1 day(s)" in capsys.readouterr().out
    assert count_purged(database) == 0  # everything is newer than a day


def test_ai_purge_clears_old_payloads_and_a_second_purge_changes_nothing(
    cli_env: None, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    main(["eval", "run", "--capture-input"])
    capsys.readouterr()
    assert main(["ai", "purge", "--older-than-days", "0"]) == 0
    assert "purged the stored text of 12 AI call(s)" in capsys.readouterr().out
    assert main(["ai", "purge", "--older-than-days", "0"]) == 0
    assert "purged the stored text of 0 AI call(s)" in capsys.readouterr().out
    assert count_purged(database) == 12


def test_ai_purge_rejects_a_negative_window(cli_env: None) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["ai", "purge", "--older-than-days", "-1"])
    assert stop.value.code == 2


def count_purged(database: Database) -> int:
    database.open()
    try:
        with database.transaction() as conn:
            row = conn.execute(
                "SELECT count(*) AS n FROM ai_invocation_payload WHERE purged_at IS NOT NULL"
            ).fetchone()
    finally:
        database.close()
    assert row is not None
    n: int = row["n"]
    return n


def test_the_commands_log_in_the_safe_json_format_and_never_the_text(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["eval", "run", "--capture-input"])
    err = capsys.readouterr().err
    lines = [json.loads(line) for line in err.splitlines() if line.startswith("{")]
    assert any(line["message"] == "ai invocation" for line in lines)
    assert any(line["message"] == "evaluation run finished" for line in lines)
    for text in ("plum jam", "Shelf", "vinegar", "I cannot help with that request."):
        assert text not in err


def test_ai_show_never_sends_control_characters_from_the_model_to_the_terminal(
    cli_env: None, capsys: pytest.CaptureFixture[str], writable_database_url: str
) -> None:
    hostile = "\x1b[2J\x1b[31mRED\x1b[0m\rovertyped \u202eevil\x9b31m"
    topic = "\x1b]0;a title\x07 and \u200bmore"
    database = Database(writable_database_url, max_size=2)
    database.open()
    try:
        result = structured_output.generate(
            database,
            FakeProvider({key(topic): [completion(hostile)]}),
            ECHO,
            {"topic": topic},
            max_attempts=1,
            capture_input=True,
        )
    finally:
        database.close()

    assert main(["ai", "show", str(result.final.id), "--payload"]) == 0
    out = capsys.readouterr().out
    assert "\\x1b[2J\\x1b[31mRED\\x1b[0m\\x0dovertyped \\u202eevil\\x9b31m" in out
    assert "\\x1b]0;a title\\x07 and \\u200bmore" in out
    for dangerous in ("\x1b", "\r", "\x07", "\u202e", "\u200b", "\x9b"):
        assert dangerous not in out
