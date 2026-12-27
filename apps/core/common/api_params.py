"""Shared DRF query-param parsing for the /v1 CRUD views.

`dry_run` and `?limit=` are parsed identically by every list/mutation
endpoint, and `?after=` by every list paged by id (a list ordered by time has
its own keyset cursor, `common/keyset.py`), so the logic lives here once
instead of being copied per app.
"""

from __future__ import annotations

from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from common.fields import is_valid_ulid
from common.keyset import NOT_A_CURSOR

_TRUTHY = {"1", "true", "yes", "on"}

# List-endpoint page-size bounds. A request may ask for fewer; anything
# above the max is clamped (a client can't force an unbounded page). The max
# is sized for the heaviest rows (a feed item with its full payload, ~1-2 KB):
# a full page stays a response of a few MB, while a client walking a whole
# list (the CLI's source read, an activity export) needs few round trips.
DEFAULT_LIMIT = 50
MAX_LIMIT = 1000


def is_truthy(value: str | None) -> bool:
    """True for the usual affirmative query-string spellings. Used for
    `?dry_run=...`. Note this is for QUERY STRINGS (always str|None) ; a
    JSON-body bool should be type-checked directly, not run through here."""
    return value is not None and value.strip().lower() in _TRUTHY


def wants_dry_run(request: Request) -> bool:
    """True when the request asks for a validate-only dry run (`?dry_run=true`).
    The one home for the dry-run query-param name + truthy parsing, shared by
    every create/edit endpoint's preview path so the param name can't drift."""
    return is_truthy(request.query_params.get("dry_run"))


# What a change that has no preview answers a dry run with (a 400 at `detail`).
NO_DRY_RUN = "This change can't be previewed. Send it without dry_run."


def asks_for_dry_run(request: Request) -> bool:
    """True when a request asks for a dry run in either place: the query
    string (`wants_dry_run`) or the body, where `dry_run` is a JSON bool and
    only `true` asks (a string is no bool, never run through `is_truthy`).
    For a change with no preview, which refuses it (`NO_DRY_RUN`) rather than
    write for real."""
    body = request.data if isinstance(request.data, dict) else {}
    return wants_dry_run(request) or body.get("dry_run") is True


def parse_limit(request: Request, *, default: int = DEFAULT_LIMIT, maximum: int = MAX_LIMIT) -> int:
    """Read `?limit=`, clamped to [1, maximum]; falls back to `default`
    when absent or unparseable."""
    raw = request.query_params.get("limit")
    if raw is None:
        return default
    try:
        return max(1, min(maximum, int(raw)))
    except ValueError:
        return default


NOT_A_RANK = "Enter a whole number from 0."


def parse_rank(request: Request) -> int | None:
    """Read `?rank=`, a place in a chain (0 is first); None when absent.
    Anything else is a 400 under `rank`, never a 500 (`int` refuses "²",
    which `str.isdigit` lets through)."""
    raw = request.query_params.get("rank")
    if raw is None:
        return None
    try:
        rank = int(raw)
    except ValueError:
        raise ValidationError({"rank": [NOT_A_RANK]}) from None
    if rank < 0:
        raise ValidationError({"rank": [NOT_A_RANK]})
    return rank


def parse_after(request: Request) -> str | None:
    """Read `?after=`, a list's id cursor (the last row's id, as a page's
    `next_cursor` gave it); None when absent. Anything that isn't an id is a
    400 under `after`, never a query (a NUL in it would fail the database)."""
    after = request.query_params.get("after") or None
    if after is not None and not is_valid_ulid(after):
        raise ValidationError({"after": [NOT_A_CURSOR]})
    return after
