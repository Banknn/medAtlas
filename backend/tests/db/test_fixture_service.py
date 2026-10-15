"""The hand-authored synthetic fixtures load through the real services and are clearly synthetic."""

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from medatlas import __main__ as cli
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.subject.service import subject_service
from medatlas.synthetic.service import fixture_service
from medatlas.synthetic.service.fixture_service import (
    DEFAULT_FIXTURES_DIR,
    FixtureError,
    load_fixture_set,
    load_manifest,
)

MAX_BYTES = 1024 * 1024


@pytest.fixture
def db(writable_database_url: str) -> Iterator[Database]:
    database = Database(writable_database_url)
    database.open()
    yield database
    database.close()


@pytest.fixture
def store(tmp_path: Path) -> BlobStore:
    return BlobStore(tmp_path / "storage")


def _all_documents(db: Database) -> list:  # type: ignore[type-arg]
    return document_service.list_documents(
        db, limit=100, cursor=None, subject_id=None, subject_state=None
    ).items


def test_the_fixture_set_loads_with_its_subjects_and_documents(
    db: Database, store: BlobStore
) -> None:
    manifest = load_manifest(DEFAULT_FIXTURES_DIR)
    result = load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES)

    assert result.loaded is True
    assert result.batch.label == manifest.label
    assert result.batch.source == "hand_authored"
    assert (result.subjects, result.documents) == (len(manifest.subjects), len(manifest.documents))

    subjects = subject_service.list_subjects(db, 100, None).items
    assert len(subjects) == len(manifest.subjects)
    assert all(s.is_synthetic and s.synthetic_batch_id == result.batch.id for s in subjects)

    documents = _all_documents(db)
    assert len(documents) == len(manifest.documents)
    assert all(d.is_synthetic and d.synthetic_batch_id == result.batch.id for d in documents)


def test_every_fixture_document_is_recorded_with_the_date_it_shows(
    db: Database, store: BlobStore
) -> None:
    """The recorded date is one the document itself states, so a fixture never invents a date."""
    manifest = load_manifest(DEFAULT_FIXTURES_DIR)
    load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES)
    recorded = {
        d.latest_version.original_filename: d.latest_version.document_date
        for d in _all_documents(db)
    }
    for fixture in manifest.documents:
        assert fixture.document_date is not None, fixture.file
        name = Path(fixture.file).name
        stored = recorded[name]
        assert stored is not None
        assert (stored.to_text(), stored.precision) == (
            fixture.document_date.value,
            fixture.document_date.precision,
        )
        text = (DEFAULT_FIXTURES_DIR / fixture.file).read_text(encoding="utf-8")
        assert fixture.document_date.value in text, fixture.file


def test_one_fixture_document_is_deliberately_left_unassigned(
    db: Database, store: BlobStore
) -> None:
    load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES)
    unassigned = [d for d in _all_documents(db) if d.subject_state == "unassigned"]
    assert [d.latest_version.original_filename for d in unassigned] == [
        "unattributed-discharge-summary.txt"
    ]


def test_assigned_fixture_documents_have_an_assignment_history(
    db: Database, store: BlobStore
) -> None:
    load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES)
    for document in _all_documents(db):
        history = document_service.list_assignments(db, document.id)
        assert len(history) == (1 if document.subject_state == "assigned" else 0)


def test_loading_the_same_set_again_changes_nothing(db: Database, store: BlobStore) -> None:
    first = load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES)
    second = load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES)
    assert second.loaded is False
    assert second.batch.id == first.batch.id
    assert len(_all_documents(db)) == first.documents
    assert len(subject_service.list_subjects(db, 100, None).items) == first.subjects


def test_a_file_that_would_not_pass_upload_validation_fails_before_anything_is_written(
    db: Database, store: BlobStore
) -> None:
    with pytest.raises(AppError) as error:
        load_fixture_set(db, store, get_actor(), max_bytes=10)
    assert error.value.code == "file_too_large"
    assert _all_documents(db) == []
    assert subject_service.list_subjects(db, 100, None).items == []


def _copy_fixtures(tmp_path: Path) -> Path:
    target = tmp_path / "fixtures"
    shutil.copytree(DEFAULT_FIXTURES_DIR, target)
    return target


def test_a_manifest_that_names_an_unknown_subject_is_rejected_up_front(
    db: Database, store: BlobStore, tmp_path: Path
) -> None:
    directory = _copy_fixtures(tmp_path)
    manifest = json.loads((directory / "manifest.json").read_text())
    manifest["documents"][0]["subject"] = "no-such-subject"
    (directory / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(FixtureError, match="unknown subject key"):
        load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES, directory=directory)
    assert _all_documents(db) == []


def test_a_manifest_that_names_a_missing_file_is_rejected_up_front(
    db: Database, store: BlobStore, tmp_path: Path
) -> None:
    directory = _copy_fixtures(tmp_path)
    (directory / "documents" / "clinic-note-syn-0003.md").unlink()
    with pytest.raises(FixtureError, match="file not found"):
        load_fixture_set(db, store, get_actor(), max_bytes=MAX_BYTES, directory=directory)
    assert _all_documents(db) == []


# --- the fixtures themselves ----------------------------------------------------------------------


def test_every_fixture_file_is_listed_in_the_manifest_and_nothing_else_is() -> None:
    listed = {d.file for d in load_manifest(DEFAULT_FIXTURES_DIR).documents}
    on_disk = {
        f"documents/{p.name}" for p in (DEFAULT_FIXTURES_DIR / "documents").iterdir() if p.is_file()
    }
    assert listed == on_disk


def test_every_fixture_document_states_that_it_is_synthetic() -> None:
    for document in load_manifest(DEFAULT_FIXTURES_DIR).documents:
        first_line = (DEFAULT_FIXTURES_DIR / document.file).read_text("utf-8").splitlines()[0]
        assert "synthetic document" in first_line.lower(), document.file


def test_the_fixture_readme_says_everything_is_synthetic() -> None:
    readme = (DEFAULT_FIXTURES_DIR / "README.md").read_text("utf-8").lower()
    assert "everything in this directory is synthetic" in readme
    assert "no real person" in readme


def test_every_fixture_subject_label_is_clearly_a_pseudonym() -> None:
    for subject in load_manifest(DEFAULT_FIXTURES_DIR).subjects:
        assert subject.display_label.startswith("SYN-")


# --- the `seed` command ---------------------------------------------------------------------------


def test_the_seed_command_loads_the_fixtures_once(
    writable_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)
    monkeypatch.setenv("MEDATLAS_STORAGE_DIR", str(tmp_path / "storage"))

    assert cli.main(["seed"]) == 0
    assert "loaded fixture set" in capsys.readouterr().out
    assert cli.main(["seed"]) == 0
    assert "already loaded" in capsys.readouterr().out
    assert fixture_service.DEFAULT_FIXTURES_DIR.is_dir()
