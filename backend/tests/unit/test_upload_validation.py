import hashlib

import pytest

from medatlas.document.service.upload_validation import (
    FALLBACK_FILENAME,
    MAX_FILENAME_LENGTH,
    resolve_media_type,
    sanitize_filename,
    validate_upload,
)
from medatlas.document.type.document import UploadedFile
from medatlas.platform.errors import AppError

LIMIT = 1024


def _upload(
    data: bytes = b"Synthetic text.",
    filename: str | None = "note.txt",
    content_type: str | None = "text/plain",
) -> UploadedFile:
    return UploadedFile(filename=filename, content_type=content_type, data=data)


def _error_code(upload: UploadedFile, limit: int = LIMIT) -> tuple[str, int]:
    with pytest.raises(AppError) as error:
        validate_upload(upload, limit)
    return error.value.code, error.value.status_code


def test_a_plain_text_upload_is_accepted_with_its_hash() -> None:
    checked = validate_upload(_upload(b"Synthetic text."), LIMIT)
    assert checked.media_type == "text/plain"
    assert checked.filename == "note.txt"
    assert checked.sha256 == hashlib.sha256(b"Synthetic text.").hexdigest()


def test_a_declared_charset_parameter_is_ignored() -> None:
    checked = validate_upload(_upload(content_type="text/markdown; charset=utf-8"), LIMIT)
    assert checked.media_type == "text/markdown"


@pytest.mark.parametrize(
    ("filename", "expected"),
    [("note.md", "text/markdown"), ("note.markdown", "text/markdown"), ("NOTE.TXT", "text/plain")],
)
def test_a_generic_declared_type_falls_back_to_the_extension(filename: str, expected: str) -> None:
    for generic in (None, "", "application/octet-stream"):
        assert resolve_media_type(generic, filename) == expected


def test_a_generic_declared_type_with_an_unknown_extension_is_refused() -> None:
    assert resolve_media_type("application/octet-stream", "archive.zip") is None
    assert resolve_media_type(None, "no-extension") is None


@pytest.mark.parametrize("declared", ["application/pdf", "image/png", "text/html", "text/csv"])
def test_a_declared_type_outside_the_allowlist_is_refused_even_with_a_text_extension(
    declared: str,
) -> None:
    assert _error_code(_upload(content_type=declared, filename="note.txt")) == (
        "unsupported_media_type",
        415,
    )


def test_an_empty_file_is_refused() -> None:
    assert _error_code(_upload(b"")) == ("empty_file", 422)


def test_a_file_over_the_limit_is_refused_but_one_at_the_limit_is_not() -> None:
    assert _error_code(_upload(b"x" * (LIMIT + 1))) == ("file_too_large", 413)
    assert validate_upload(_upload(b"x" * LIMIT), LIMIT).media_type == "text/plain"


def test_the_size_limit_is_checked_before_anything_else() -> None:
    oversized_binary = _upload(b"\x00" * (LIMIT + 1), content_type="image/png")
    assert _error_code(oversized_binary) == ("file_too_large", 413)


@pytest.mark.parametrize("data", [b"abc\x00def", b"\xff\xfe\xfa", b"\x89PNG\r\n\x1a\n\x00"])
def test_content_that_is_not_utf8_text_is_refused_whatever_it_claims(data: bytes) -> None:
    assert _error_code(_upload(data)) == ("unsupported_media_type", 415)


def test_non_ascii_text_is_accepted() -> None:
    text = "บันทึกสังเคราะห์ — synthetic note".encode()
    assert validate_upload(_upload(text), LIMIT).sha256 == hashlib.sha256(text).hexdigest()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("..\\..\\windows\\system32\\config", "config"),
        ("C:\\Users\\someone\\note.txt", "note.txt"),
        ("/absolute/path/note.md", "note.md"),
        ("a\x00b\nc\t.txt", "abc.txt"),
        ("  spaced   out  .txt ", "spaced out .txt"),
        ("..", FALLBACK_FILENAME),
        ("...", FALLBACK_FILENAME),
        ("", FALLBACK_FILENAME),
        (None, FALLBACK_FILENAME),
        ("บันทึก.txt", "บันทึก.txt"),
    ],
)
def test_filenames_are_reduced_to_a_safe_display_name(raw: str | None, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_overlong_filenames_are_truncated() -> None:
    assert len(sanitize_filename("a" * 1000 + ".txt")) == MAX_FILENAME_LENGTH
