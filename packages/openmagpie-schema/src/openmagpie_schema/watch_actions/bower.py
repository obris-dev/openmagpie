"""The bower kind: delivery to an OpenBower custom signal's webhook URL.

An HTTP delivery like the webhook, with OpenBower's push body instead of the
generic one: each item becomes a row whose cells are the item fields its
`columns` map names. The URL carries the signal's token, so it is the one
secret, masked and restored as the webhook's is.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from openmagpie_schema.watch_enums import WatchActionKind

from ..masking import looks_redacted_url, redact_url
from ..urls import check_delivery_url
from ._delivery import DeliveryConfigBase
from ._inputs import INPUT_MAP_MAX_ENTRIES, InputKey, InputRef, MissingInput
from ._url import restore_masked_url
from .base import WatchActionConfigBase, WatchActionConfigSummary

# OpenBower takes at most this many rows in one push; a delivery never sends
# more (a digest slice is capped at it, checked where the body is built).
BOWER_MAX_ROWS_PER_PUSH = 1000
# OpenBower refuses a push past its bus message size (4 MiB by default) with
# a 413 no retry fixes, so a digest slice keeps its items' data under this,
# leaving room for the envelope and OpenBower's own overhead.
BOWER_MAX_PUSH_BYTES = 3 * 1024 * 1024
# OpenBower's answers for a webhook URL that no longer works (unauthorized,
# forbidden, not found): rotated, so its token is unknown, or the signal gone.
BOWER_URL_GONE_STATUSES = frozenset({401, 403, 404})
# The most of OpenBower's refusal a run keeps (its error code, its detail).
BOWER_REFUSAL_MAX_LENGTH = 500


class BowerConfig(DeliveryConfigBase):
    """Config for a WatchAction with kind == 'bower'.

    POSTs items to `url`, a custom signal's webhook URL, as rows. `columns`
    maps each of the signal's column keys to the input that fills it (`_inputs`:
    an item field, `{"c_subreddit": "subreddit"}`, or another step's output,
    `{"c_company": {"step": <id>, "field": "company"}}`); an item lacking it,
    or holding a list or object there, leaves that cell out. `delivery` /
    `digest_interval_seconds` (from the base) pick instant vs batched.

    Secret-bearing: the URL path holds the signal's token, so `redacted_dump`
    masks it and `merge_preserving` carries it forward when an edit leaves it
    masked."""

    INPUT_MAP_FIELD: ClassVar[str] = "columns"
    CONFIG_KIND: ClassVar[str] = WatchActionKind.BOWER.value

    url: str
    columns: dict[InputKey, InputRef] = Field(min_length=1, max_length=INPUT_MAP_MAX_ENTRIES)

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return check_delivery_url(v)

    def input_map(self) -> Mapping[str, InputRef]:
        return self.columns

    def redacted_dump(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        data["url"] = redact_url(self.url)
        return data

    def summary(self) -> WatchActionConfigSummary:
        host = urlsplit(self.url).hostname or "?"
        return WatchActionConfigSummary(detail=f"OpenBower {host} ({self.delivery_label()})")

    def merge_preserving(self, prior: WatchActionConfigBase) -> BowerConfig:
        """Restore the URL the operator left masked from `prior` (an exact
        match to the masked form shown for it)."""
        prior_url = prior.url if isinstance(prior, BowerConfig) else None
        return self.model_copy(update={"url": restore_masked_url(self.url, prior_url)})

    def has_masked_secret(self) -> bool:
        return looks_redacted_url(self.url)


class BowerResult(BaseModel):
    """Result a bower run writes to WatchActionRun.result: the HTTP status of
    the push and how many rows OpenBower accepted (fewer than sent when it
    already held some, by external_id). A refused push keeps OpenBower's
    `error` code and `detail` (which column, which row), cut to
    BOWER_REFUSAL_MAX_LENGTH, so the run says why. `missing`: the inputs from
    other steps it went without (their cells left out), and why."""

    http_status: int
    accepted: int | None = None
    error: str = Field(default="", max_length=BOWER_REFUSAL_MAX_LENGTH)
    detail: str = Field(default="", max_length=BOWER_REFUSAL_MAX_LENGTH)
    missing: list[MissingInput] = Field(default_factory=list)


# ── Outbound payload contract (OpenBower's push envelope) ──────────────────


class BowerRow(BaseModel):
    """One row: the item's stable key as the row's `external_id` (a resend
    lands once) and its mapped fields as `cells`."""

    external_id: str
    cells: dict[str, str] = Field(default_factory=dict)


class BowerPush(BaseModel):
    """The body POSTed to a custom signal's webhook URL. `request_id` is the
    same for a resent batch, so OpenBower treats the resend as the request it
    already took."""

    request_id: str
    rows: list[BowerRow] = Field(default_factory=list)
