"""Immutable storage for the original bytes of documents, on a local directory.

All file access for documents is here (docs/ARCHITECTURE.md section 7; ADR-0012). Bytes are
addressed by their SHA-256: the same bytes are one file, a file is never overwritten, and every read
verifies the hash, so corruption or tampering is detected instead of silently served. There is
deliberately no storage interface: it would be added when a second backend (such as object storage)
exists.
"""

import contextlib
import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

_REF_PATTERN = re.compile(r"sha256/[0-9a-f]{2}/[0-9a-f]{64}")


class BlobMissingError(Exception):
    """A stored file that the database refers to is not on disk."""


class BlobIntegrityError(Exception):
    """A stored file does not match its recorded hash."""


@dataclass(frozen=True)
class StoredBlob:
    ref: str
    sha256: str
    size_bytes: int


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BlobStore:
    """A content-addressed directory. Construction touches nothing on disk."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def put(self, data: bytes) -> StoredBlob:
        """Store `data` and return where. Storing bytes that are already stored is a no-op.

        The file is written to a temporary name and then linked into place, so a reader never sees
        a partial file and an existing file is never replaced.
        """
        digest = sha256_hex(data)
        ref = f"sha256/{digest[:2]}/{digest}"
        path = self._path(ref)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".incoming-")
            try:
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temporary, 0o444)  # read-only: stored sources are never modified
                # A concurrent request may have stored the same bytes first; that file stays.
                with contextlib.suppress(FileExistsError):
                    os.link(temporary, path)
            finally:
                os.unlink(temporary)
        self._verified(path, digest)
        return StoredBlob(ref=ref, sha256=digest, size_bytes=len(data))

    def read(self, ref: str, expected_sha256: str) -> bytes:
        """Return the stored bytes after checking they still hash to `expected_sha256`."""
        return self._verified(self._path(ref), expected_sha256)

    def _path(self, ref: str) -> Path:
        # The reference comes from the database, but it is checked anyway so that a bad value can
        # never name a file outside the storage directory.
        if not _REF_PATTERN.fullmatch(ref):
            raise BlobMissingError("malformed storage reference")
        return self._root / ref

    @staticmethod
    def _verified(path: Path, expected_sha256: str) -> bytes:
        try:
            data = path.read_bytes()
        except FileNotFoundError as error:
            raise BlobMissingError("stored file is missing") from error
        if sha256_hex(data) != expected_sha256:
            raise BlobIntegrityError("stored file does not match its recorded hash")
        return data
