"""Cursor (keyset) pagination for lists ordered newest first.

A page is requested with a `limit` and an opaque `cursor`. The cursor encodes the (created_at, id)
of the last row already seen, so paging is stable while rows are added. Repositories fetch
`limit + 1` rows with `(created_at, id) < cursor`; `build_page` turns that into a page.
"""

import base64
import binascii
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from medatlas.platform.errors import AppError

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class PageCursor:
    created_at: datetime
    id: UUID


@dataclass(frozen=True)
class Page[T]:
    items: list[T]
    next_cursor: str | None


def encode_cursor(cursor: PageCursor) -> str:
    raw = json.dumps({"t": cursor.created_at.isoformat(), "i": str(cursor.id)})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(token: str) -> PageCursor:
    """Parse a cursor produced by `encode_cursor`. A malformed one is a client error."""
    try:
        padded = token + "=" * (-len(token) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        created_at = datetime.fromisoformat(data["t"])
        if created_at.tzinfo is None:
            raise ValueError("cursor time has no time zone")
        return PageCursor(created_at=created_at, id=UUID(data["i"]))
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422) from error


def build_page[T](rows: Sequence[T], limit: int, position: Callable[[T], PageCursor]) -> Page[T]:
    """Turn up to `limit + 1` fetched rows into a page; the extra row only signals a next page."""
    items = list(rows[:limit])
    next_cursor = encode_cursor(position(items[-1])) if len(rows) > limit and items else None
    return Page(items=items, next_cursor=next_cursor)
