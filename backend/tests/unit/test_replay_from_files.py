"""Several recordings files served as one (the default replay provider reads two)."""

import json
from pathlib import Path

import pytest

from medatlas.ai.client.replay_provider import RecordingFileError, ReplayProvider


def _file(path: Path, *inputs: str) -> Path:
    interactions = [
        {"kind": "completion", "input": text, "model": "recorded-model-1", "output": "{}"}
        for text in inputs
    ]
    path.write_text(
        json.dumps({"synthetic": True, "description": "A test file.", "interactions": interactions})
    )
    return path


def test_the_recordings_of_every_file_are_served(tmp_path: Path) -> None:
    provider = ReplayProvider.from_files(
        [_file(tmp_path / "a.json", "one"), _file(tmp_path / "b.json", "two")]
    )
    assert provider.unused_recordings == 2


def test_an_input_recorded_in_two_files_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RecordingFileError, match="same input"):
        ReplayProvider.from_files(
            [_file(tmp_path / "a.json", "same"), _file(tmp_path / "b.json", "same")]
        )


def test_one_unreadable_file_refuses_them_all_and_names_only_the_file(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json SENTINEL")
    with pytest.raises(RecordingFileError) as error:
        ReplayProvider.from_files([_file(tmp_path / "a.json", "one"), broken])
    assert "broken.json" in str(error.value)
    assert "SENTINEL" not in str(error.value)


def test_from_file_is_from_files_of_one(tmp_path: Path) -> None:
    assert ReplayProvider.from_file(_file(tmp_path / "a.json", "one", "two")).unused_recordings == 2
