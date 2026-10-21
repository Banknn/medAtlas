"""The developer commands for terminology: `terminology load` and `eval mapping`.

They run `main()` in this process against a private, freshly migrated database.
"""

import json
from pathlib import Path

import pytest

from medatlas.__main__ import main
from medatlas.platform.db import Database
from medatlas.terminology.service import terminology_service


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, writable_database_url: str) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)
    monkeypatch.setenv("MEDATLAS_AI_PROVIDER", "replay")


def _systems(url: str) -> dict[str, int]:
    database = Database(url, max_size=2)
    database.open()
    try:
        return {s.code: s.concept_count for s in terminology_service.list_systems(database)}
    finally:
        database.close()


def test_load_loads_the_shipped_systems_and_says_so(
    cli_env: None, writable_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["terminology", "load"]) == 0
    out = capsys.readouterr().out
    assert "loaded: medatlas-sample 1 (local_sample), 47 concept(s)" in out
    assert "loaded: ucum 2.2-s1 (external_subset), 52 concept(s)" in out
    assert _systems(writable_database_url) == {"medatlas-sample": 47, "ucum": 52}


def test_load_again_changes_nothing_and_says_so(
    cli_env: None, writable_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["terminology", "load"]) == 0
    capsys.readouterr()
    assert main(["terminology", "load"]) == 0
    out = capsys.readouterr().out
    assert out.count("already loaded:") == 2
    assert _systems(writable_database_url) == {"medatlas-sample": 47, "ucum": 52}


def test_load_takes_a_file_of_the_owners_and_refuses_a_changed_one(
    cli_env: None,
    writable_database_url: str,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    definition = {
        "system": {
            "code": "my-system",
            "version": "1",
            "name": "My system",
            "kind": "local_sample",
            "license_note": "Mine.",
        },
        "concepts": [{"code": "C-1", "display": "Fever", "domain": "condition", "synonyms": []}],
    }
    path = tmp_path / "mine.json"
    path.write_text(json.dumps(definition))
    assert main(["terminology", "load", "--file", str(path)]) == 0
    assert _systems(writable_database_url) == {"my-system": 1}

    definition["concepts"].append(  # type: ignore[attr-defined]
        {"code": "C-2", "display": "Cough", "domain": "condition", "synonyms": []}
    )
    path.write_text(json.dumps(definition))
    capsys.readouterr()
    assert main(["terminology", "load", "--file", str(path)]) == 1
    assert "is loaded with different content" in capsys.readouterr().err
    assert _systems(writable_database_url) == {"my-system": 1}


def test_load_refuses_a_broken_file_without_quoting_it(
    cli_env: None, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{ not json SENTINEL-WORDS")
    assert main(["terminology", "load", "--file", str(path)]) == 1
    err = capsys.readouterr().err
    assert "cannot read terminology file broken.json" in err
    assert "SENTINEL-WORDS" not in err


def test_eval_mapping_loads_what_the_key_needs_and_prints_the_report(
    cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["eval", "mapping"]) == 0
    out = capsys.readouterr().out
    assert "golden set: mapping-golden v1 (48 wordings)" in out
    assert "provider: recorded-golden" in out
    assert "mapped by rules: exact 8, synonym 20" in out
    assert "mapping accuracy 0.895  recall 1.000" in out
    assert "invalid-code rate 0.231" in out
    assert "  cond-model-invented-code: ok (-)" in out
    assert "not the quality of any model" in out
    for wording in ("high blood pressure", "Lantus", "ankle swelling"):
        assert wording not in out


def test_eval_mapping_refuses_a_key_it_cannot_read(
    cli_env: None, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    broken = tmp_path / "golden.json"
    broken.write_text("{")
    assert main(["eval", "mapping", "--golden-file", str(broken)]) == 1
    assert "cannot read golden file golden.json" in capsys.readouterr().err
