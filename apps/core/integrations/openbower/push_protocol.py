"""OpenBower's push protocol, translated both ways: the wire format under
`SignalPush` (services/signal_push.py), which is what a watch step reaches.
A push is how rows reach a signal (OpenBower's own word for it):
- our items into its push body (`body_for`): one row per item, its
  `external_id` the item's key, its cells the inputs a cell can hold, a
  request_id a resend repeats; no headers; at most `MAX_ROWS` rows and
  `MAX_BYTES`;
- its answer into our run's result (`run_result`: the rows it took, or its
  refusal), and whether a status says the webhook URL no longer works
  (`url_refused`);
- a row we sent, read back for the run detail (`ROWS`, `ROW_KEY`,
  `sent_cells`)."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Any, Protocol

import httpx

from openmagpie_schema.watch_actions import (
    BOWER_REFUSAL_MAX_LENGTH,
    BowerPush,
    BowerResult,
    BowerRow,
)

# A request_id is this prefix and this many hex characters of a digest.
REQUEST_ID_PREFIX = "magpie-"
REQUEST_ID_DIGEST_LENGTH = 32
# OpenBower takes at most this many rows in one push; a delivery never sends
# more (a digest slice is capped at it, checked where the body is built).
MAX_ROWS = 1000
# OpenBower refuses a push past its bus message size (4 MiB by default) with
# a 413 no retry fixes, so a digest slice keeps its items' data under this,
# leaving room for the envelope and OpenBower's own overhead.
MAX_BYTES = 3 * 1024 * 1024
# OpenBower's answers for a webhook URL that no longer works (unauthorized,
# forbidden, not found): rotated, so its token is unknown, or the signal gone.
URL_GONE_STATUSES = frozenset({401, 403, 404})
# Where a push's rows sit, and what keys each row (`BowerPush.rows`,
# `BowerRow.external_id`).
ROWS = "rows"
ROW_KEY = "external_id"
# OpenBower's code for rows that don't fit the signal's columns (a 400). Its
# words there name a row index and echo the whole cell value, which a person
# can't act on, so a run keeps the code and not the words.
ROWS_INVALID = "ingest_invalid"


class PushItem(Protocol):
    """An item as a push carries it (a watch's `ActionItem`): its stable key
    and its inputs, keyed by column."""

    @property
    def key(self) -> str: ...

    @property
    def inputs(self) -> dict[str, Any]: ...


def headers(_body: bytes) -> dict[str, str]:
    """A push carries no headers of its own: the webhook URL is its secret."""
    return {}


def sent_cells(row: dict[str, Any]) -> dict[str, str]:
    """A sent row's cells, column -> value, as the push carried them. A blank
    mapped field isn't in a row (`_cells` leaves it out), so a column that
    went blank is absent. Raises pydantic's ValidationError when it isn't a
    row."""
    return dict(BowerRow.model_validate(row).cells)


def url_refused(status: int) -> bool:
    """Whether OpenBower's refusal says the webhook URL no longer works (a
    rotated or deleted signal's)."""
    return status in URL_GONE_STATUSES


def body_for(action_id: str, items: Sequence[PushItem]) -> BowerPush:
    """The envelope for a batch. Its request_id is derived from the action and
    the batch's item keys, so a resend of the same batch is the same request."""
    if len(items) > MAX_ROWS:
        raise ValueError(f"a push carries at most {MAX_ROWS} rows; got {len(items)}")
    rows = [BowerRow(external_id=it.key, cells=_cells(it.inputs)) for it in items]
    return BowerPush(request_id=_request_id(action_id, items), rows=rows)


def _cells(inputs: dict[str, Any]) -> dict[str, str]:
    """Each column's input (`ActionItem.inputs`, keyed by column) the item has
    as a scalar. A missing or empty one (another step's output not there yet
    is None), or a list or object, leaves the cell out (the row lands with it
    blank)."""
    cells: dict[str, str] = {}
    for key, value in inputs.items():
        if value is None or isinstance(value, (list, dict)):
            continue
        text = str(value)
        if text:
            cells[key] = text
    return cells


def _request_id(action_id: str, items: Sequence[PushItem]) -> str:
    keys = sorted(it.key for it in items)
    material = "\n".join([action_id, *keys])
    digest = hashlib.sha256(material.encode())
    return REQUEST_ID_PREFIX + digest.hexdigest()[:REQUEST_ID_DIGEST_LENGTH]


def run_result(http_status: int, response: httpx.Response | None) -> dict[str, Any]:
    """A push's run result from OpenBower's answer: the status, and the rows
    it took or its refusal's code and words."""
    if response is None:
        result = BowerResult(http_status=http_status)
    elif response.is_success:
        result = BowerResult(http_status=http_status, accepted=_accepted(response))
    else:
        error, detail = _refusal(response)
        result = BowerResult(http_status=http_status, error=error, detail=detail)
    return result.model_dump(mode="json")


def _refusal(response: httpx.Response) -> tuple[str, str]:
    """OpenBower's error code and its words for a refusal, cut to a bound;
    empty when its body carries neither, and no words for rows that don't fit
    (`ROWS_INVALID`)."""
    try:
        body = response.json()
    except ValueError:
        return "", ""
    if not isinstance(body, dict):
        return "", ""
    error = body.get("error")
    detail = body.get("detail")
    error_text = error if isinstance(error, str) else ""
    detail_text = detail if isinstance(detail, str) and error_text != ROWS_INVALID else ""
    return error_text[:BOWER_REFUSAL_MAX_LENGTH], detail_text[:BOWER_REFUSAL_MAX_LENGTH]


def _accepted(response: httpx.Response) -> int | None:
    """The row count OpenBower reports taking; None when its answer has none
    (a 2xx is a success whatever the body says)."""
    try:
        body = response.json()
    except ValueError:
        return None
    accepted = body.get("accepted") if isinstance(body, dict) else None
    return accepted if isinstance(accepted, int) else None
