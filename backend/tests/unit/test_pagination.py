import base64
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from medatlas.platform.errors import AppError
from medatlas.platform.pagination import (
    Page,
    PageCursor,
    build_page,
    decode_cursor,
    encode_cursor,
)


def _cursor(seconds: int = 0) -> PageCursor:
    return PageCursor(
        created_at=datetime(2026, 10, 3, 12, 0, seconds, 123456, tzinfo=UTC), id=uuid4()
    )


def _position(row: tuple[PageCursor, str]) -> PageCursor:
    return row[0]


def test_a_cursor_survives_a_round_trip_exactly() -> None:
    cursor = _cursor()
    assert decode_cursor(encode_cursor(cursor)) == cursor


def test_a_cursor_is_url_safe() -> None:
    token = encode_cursor(_cursor())
    assert all(c.isalnum() or c in "-_" for c in token)


@pytest.mark.parametrize(
    "token",
    [
        "not-a-cursor",
        "",
        base64.urlsafe_b64encode(b"not json").decode(),
        base64.urlsafe_b64encode(b"{}").decode(),
        base64.urlsafe_b64encode(
            json.dumps({"t": "2026-10-03T12:00:00", "i": str(uuid4())}).encode()
        ).decode(),
        base64.urlsafe_b64encode(
            json.dumps({"t": "2026-10-03T12:00:00+00:00", "i": "nope"}).encode()
        ).decode(),
    ],
)
def test_a_malformed_cursor_is_a_client_error_not_a_crash(token: str) -> None:
    with pytest.raises(AppError) as error:
        decode_cursor(token)
    assert (error.value.code, error.value.status_code) == ("invalid_cursor", 422)


def test_a_page_with_more_rows_than_the_limit_points_to_the_next_page() -> None:
    rows = [(_cursor(i), f"row-{i}") for i in range(3)]
    page = build_page(rows, 2, _position)
    assert [r[1] for r in page.items] == ["row-0", "row-1"]
    assert page.next_cursor is not None
    assert decode_cursor(page.next_cursor) == rows[1][0]  # the last row actually returned


def test_the_last_page_has_no_next_cursor() -> None:
    rows = [(_cursor(i), f"row-{i}") for i in range(2)]
    page = build_page(rows, 2, _position)
    assert len(page.items) == 2
    assert page.next_cursor is None


def test_an_empty_result_is_an_empty_page() -> None:
    page: Page[tuple[PageCursor, str]] = build_page([], 10, _position)
    assert page.items == []
    assert page.next_cursor is None


def test_cursor_ids_are_real_uuids() -> None:
    assert isinstance(decode_cursor(encode_cursor(_cursor())).id, UUID)
