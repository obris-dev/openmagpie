"""Opaque keyset cursors for lists ordered by a time, then id.

A list ordered by id alone can page with the last row's id. A list ordered by
a time (an item's publish time, a source's newest post) needs the last row's
time AND id: the time picks the page edge, the id breaks ties so no row is
skipped or repeated when several share a time.

The cursor is opaque to clients (`next_cursor` is sent back verbatim as
`?after=`): urlsafe base64 of `<iso time or empty>|<id>`. An empty time is a
row whose sort time is null (sources that never posted sort last). A bare
26-character ULID is a cursor from before a list was time-ordered; callers
resolve it to that row's own position (`LEGACY_ID`).
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime

from rest_framework import status
from rest_framework.exceptions import APIException

_SEPARATOR = "|"
_ULID_LENGTH = 26


class InvalidCursor(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_cursor"

    def __init__(self) -> None:
        super().__init__(detail={"error": "invalid_cursor", "detail": "`after` is not a cursor this list issued"})


@dataclass(frozen=True)
class Cursor:
    """A page edge: the last row's sort time (None when it sorts as null) and id."""

    at: datetime | None
    id: str


@dataclass(frozen=True)
class LegacyId:
    """A bare row id from before the list was time-ordered."""

    id: str


def encode_cursor(at: datetime | None, row_id: str) -> str:
    raw = f"{at.isoformat() if at else ''}{_SEPARATOR}{row_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(raw: str) -> Cursor | LegacyId:
    """The cursor a client sent back, or InvalidCursor (a 400)."""
    if len(raw) == _ULID_LENGTH and raw.isalnum():
        return LegacyId(raw)
    try:
        decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode()
        at_text, row_id = decoded.split(_SEPARATOR, 1)
        at = datetime.fromisoformat(at_text) if at_text else None
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise InvalidCursor() from None
    if not row_id:
        raise InvalidCursor()
    return Cursor(at=at, id=row_id)
