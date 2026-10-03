"""Validation of an uploaded file: size, media type, content, and a safe display filename.

Document content is untrusted input (docs/ARCHITECTURE.md section 12): it is only ever stored and
returned as bytes, never executed or interpreted. Nothing here logs the filename or the content.
"""

import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath

from medatlas.document.client.blob_store import sha256_hex
from medatlas.document.type.document import MediaType, UploadedFile
from medatlas.platform.errors import AppError

# The only types M2 accepts: text-based documents. Others (such as PDF) are added when a milestone
# can actually use them.
ALLOWED_MEDIA_TYPES: tuple[MediaType, ...] = ("text/plain", "text/markdown")
_GENERIC_MEDIA_TYPES = {"", "application/octet-stream"}
_MEDIA_TYPE_BY_EXTENSION: dict[str, MediaType] = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}
MAX_FILENAME_LENGTH = 255
FALLBACK_FILENAME = "document"


@dataclass(frozen=True)
class ValidatedUpload:
    data: bytes
    media_type: MediaType
    filename: str
    sha256: str


def validate_upload(upload: UploadedFile, max_bytes: int) -> ValidatedUpload:
    """Return the upload with its resolved media type and safe filename, or raise AppError."""
    if len(upload.data) > max_bytes:
        raise AppError(
            "file_too_large", "The file is larger than the allowed size", status_code=413
        )
    if not upload.data:
        raise AppError("empty_file", "The file is empty", status_code=422)
    filename = sanitize_filename(upload.filename)
    media_type = resolve_media_type(upload.content_type, filename)
    if media_type is None or not _is_utf8_text(upload.data):
        raise AppError(
            "unsupported_media_type",
            "Only UTF-8 text and Markdown files are accepted",
            status_code=415,
        )
    return ValidatedUpload(
        data=upload.data,
        media_type=media_type,
        filename=filename,
        sha256=sha256_hex(upload.data),
    )


def resolve_media_type(declared: str | None, filename: str) -> MediaType | None:
    """The accepted media type for an upload, or None.

    The client's declared type is used when it is an accepted one. Browsers often send nothing
    useful for Markdown files, so for a generic or missing type the filename extension decides. A
    declared type that is something else entirely is refused rather than overridden.
    """
    base = (declared or "").split(";")[0].strip().lower()
    for allowed in ALLOWED_MEDIA_TYPES:
        if base == allowed:
            return allowed
    if base in _GENERIC_MEDIA_TYPES:
        return _MEDIA_TYPE_BY_EXTENSION.get(PurePosixPath(filename.lower()).suffix)
    return None


def _is_utf8_text(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def sanitize_filename(raw: str | None) -> str:
    """A display-only filename: no directories, no control characters, at most 255 characters.

    The filename is metadata. It is never used to build a path on disk (storage is by content hash),
    so this is about not carrying surprises into headers, logs, and the UI.
    """
    name = (raw or "").replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFC", name)
    name = "".join(character for character in name if character.isprintable())
    name = " ".join(name.split()).strip(". ")
    return name[:MAX_FILENAME_LENGTH].rstrip() or FALLBACK_FILENAME
