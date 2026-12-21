"""Opaque keyset cursors for lists ordered by a time, then id.

A list ordered by id alone can page with the last row's id. A list ordered by
a time (a feed's items, by publish time) needs the last row's time AND id: the
time picks the page edge, the id breaks ties so no row is skipped or repeated
when several share a time.

The cursor is opaque to clients (`next_cursor` is sent back verbatim as
`?after=`): urlsafe base64 of `<iso time>|<id>`. Anything else, a bare id
included, is a 400 `invalid_cursor`.
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime

from rest_framework import status
from rest_framework.exceptions import APIException

from common.fields import is_valid_ulid

_SEPARATOR = "|"


# What a list says of a cursor it didn't issue, whichever kind it pages by
# (an id here, `common.api_params.parse_after`; a time and an id, below).
NOT_A_CURSOR = "the cursor isn't one a list gave: send back its next_cursor"


class InvalidCursor(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_cursor"

    def __init__(self) -> None:
        super().__init__(detail={"error": "invalid_cursor", "detail": NOT_A_CURSOR})


@dataclass(frozen=True)
class Cursor:
    """A page edge: the last row's sort time and id."""

    at: datetime
    id: str


def encode_cursor(at: datetime, row_id: str) -> str:
    raw = f"{at.isoformat()}{_SEPARATOR}{row_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(raw: str) -> Cursor:
    """The cursor a client sent back, or InvalidCursor (a 400)."""
    try:
        decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode()
        at_text, row_id = decoded.split(_SEPARATOR, 1)
        at = datetime.fromisoformat(at_text)
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise InvalidCursor() from None
    # Cursors this module issues always carry a UTC offset; a hand-made one
    # without it would be compared in a guessed timezone. The id goes into a
    # query, so anything that isn't one (a NUL fails the database) is refused.
    if not is_valid_ulid(row_id) or at.tzinfo is None:
        raise InvalidCursor()
    return Cursor(at=at, id=row_id)
