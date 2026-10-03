import hashlib
import stat
from pathlib import Path

import pytest

from medatlas.document.client.blob_store import (
    BlobIntegrityError,
    BlobMissingError,
    BlobStore,
)

DATA = b"Synthetic document bytes."
DIGEST = hashlib.sha256(DATA).hexdigest()


def test_constructing_a_store_touches_nothing_on_disk(tmp_path: Path) -> None:
    root = tmp_path / "not-created-yet"
    BlobStore(root)
    assert not root.exists()


def test_bytes_are_stored_by_content_hash_and_read_back_unchanged(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    blob = store.put(DATA)
    assert blob.sha256 == DIGEST
    assert blob.ref == f"sha256/{DIGEST[:2]}/{DIGEST}"
    assert blob.size_bytes == len(DATA)
    assert (tmp_path / blob.ref).read_bytes() == DATA
    assert store.read(blob.ref, DIGEST) == DATA


def test_storing_the_same_bytes_again_is_a_no_op(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    first = store.put(DATA)
    second = store.put(DATA)
    assert first == second
    stored = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert len(stored) == 1  # one file, and no temporary files left behind


def test_stored_files_are_read_only(tmp_path: Path) -> None:
    blob = BlobStore(tmp_path).put(DATA)
    mode = stat.S_IMODE((tmp_path / blob.ref).stat().st_mode)
    assert mode == 0o444


def test_reading_detects_content_that_no_longer_matches_its_hash(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    blob = store.put(DATA)
    path = tmp_path / blob.ref
    path.chmod(0o644)
    path.write_bytes(b"tampered")
    with pytest.raises(BlobIntegrityError):
        store.read(blob.ref, DIGEST)


def test_a_corrupted_file_is_never_silently_repaired_by_storing_again(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    blob = store.put(DATA)
    path = tmp_path / blob.ref
    path.chmod(0o644)
    path.write_bytes(b"tampered")
    with pytest.raises(BlobIntegrityError):
        store.put(DATA)
    assert path.read_bytes() == b"tampered"  # the evidence is left as found


def test_reading_a_missing_file_is_reported(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    with pytest.raises(BlobMissingError):
        store.read(f"sha256/{DIGEST[:2]}/{DIGEST}", DIGEST)


@pytest.mark.parametrize(
    "ref",
    [
        "../../etc/passwd",
        "sha256/../../etc/passwd",
        "sha256/ab/../../../secret",
        "/etc/passwd",
        f"sha256/{DIGEST[:2]}/{DIGEST.upper()}",
        "sha256/ab/short",
        "",
    ],
)
def test_a_malformed_reference_can_never_name_a_file_outside_the_store(
    tmp_path: Path, ref: str
) -> None:
    with pytest.raises(BlobMissingError):
        BlobStore(tmp_path).read(ref, DIGEST)
