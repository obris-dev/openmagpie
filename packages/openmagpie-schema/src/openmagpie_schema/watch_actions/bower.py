"""The bower kind: delivery to an OpenBower custom signal.

An HTTP delivery like the webhook, with OpenBower's push body instead of the
generic one: each item becomes a row whose cells are the item fields its
`columns` map names. Where it sends is a saved signal (`signal_id`, its URL
read from the vault at send time) or its own webhook URL (a step made before
saved signals, or one `connect-bower` writes), which carries the signal's
token: the one secret, masked and restored as the webhook's is.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import ActionResourceKind, WatchActionKind

from ..masking import URL_MASKED_REFUSAL, SecretNotKeptError, looks_redacted_url, redact_url, restore_masked_url
from ..urls import check_delivery_url
from ._delivery import DeliveryConfigBase
from ._inputs import INPUT_MAP_MAX_ENTRIES, InputKey, InputRef, MissingInput
from .base import RESOURCE_ID_MAX, ActionResource, WatchActionConfigBase, WatchActionConfigSummary

# The most of OpenBower's refusal a run keeps (its error code, its detail).
BOWER_REFUSAL_MAX_LENGTH = 500


class BowerConfig(DeliveryConfigBase):
    """Config for a WatchAction with kind == 'bower'.

    POSTs items, as rows, to a saved signal (`signal_id`: `magpie openbower
    signal list`) or to its own `url`, a custom signal's webhook URL: exactly
    one of the two. `columns` maps each of the signal's column keys to the
    input that fills it (`_inputs`:
    an item field, `{"c_subreddit": "subreddit"}`, or another step's output,
    `{"c_company": {"step": <id>, "field": "company"}}`); an item lacking it,
    or holding a list or object there, leaves that cell out. `delivery` /
    `digest_interval_seconds` (from the base) pick instant vs batched.

    Secret-bearing when it has its own `url`: the URL path holds the signal's
    token, so `redacted_dump` masks it and `merge_preserving` carries it
    forward when an edit leaves it masked. A saved signal's URL is never in a
    step's config."""

    INPUT_MAP_FIELD: ClassVar[str] = "columns"
    CONFIG_KIND: ClassVar[str] = WatchActionKind.BOWER.value
    RESOURCE_FIELD: ClassVar[str] = "signal_id"
    OWN_TARGET_FIELDS: ClassVar[tuple[str, ...]] = ("url",)
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {
        "signal_id": "`signal_id: null` with a `url` to send to its own URL",
    }

    url: str | None = None
    columns: dict[InputKey, InputRef] = Field(min_length=1, max_length=INPUT_MAP_MAX_ENTRIES)
    signal_id: StoredStr | None = Field(
        default=None,
        validate_default=True,
        description="A saved OpenBower signal to send to (`magpie openbower signal list`), in place of `url`, "
        "whose webhook URL it reads from Settings. A step has exactly one of `url` and `signal_id`.",
    )

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str | None) -> str | None:
        return None if v is None else check_delivery_url(v)

    @field_validator("signal_id", mode="after")
    @classmethod
    def _one_target(cls, signal_id: str | None, info: ValidationInfo) -> str | None:
        """Exactly one place to send: its own `url`, or a saved signal.
        Checked on `signal_id` (declared last, so `url` is in `info.data`), so
        a refusal is under it."""
        if signal_id is not None and not 0 < len(signal_id) <= RESOURCE_ID_MAX:
            raise ValueError("`signal_id` isn't a saved signal's id; pick one of the account's saved signals")
        if "url" not in info.data:
            return signal_id  # its own check refused the URL: said there
        url = info.data["url"]
        if signal_id is None and url is None:
            raise ValueError("set `url`, or `signal_id` to send to a saved signal")
        if signal_id is not None and url is not None:
            raise ValueError("set `url` or `signal_id`, not both")
        return signal_id

    def input_map(self) -> Mapping[str, InputRef]:
        return self.columns

    def resource(self) -> ActionResource | None:
        """The saved signal it sends to, if it does."""
        return None if self.signal_id is None else ActionResource(ActionResourceKind.OPENBOWER_SIGNAL, self.signal_id)

    def redacted_dump(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        if self.url is not None:
            data["url"] = redact_url(self.url)
        return data

    def summary(self) -> WatchActionConfigSummary:
        if self.url is None:
            return WatchActionConfigSummary(detail=f"a saved OpenBower signal ({self.delivery_label()})")
        host = urlsplit(self.url).hostname or "?"
        return WatchActionConfigSummary(detail=f"OpenBower {host} ({self.delivery_label()})")

    def merge_preserving(self, prior: WatchActionConfigBase) -> BowerConfig:
        """Restore the URL the operator left masked from `prior` (an exact
        match to the masked form shown for it); none to restore when it sends
        to a saved signal. A URL still masked after that (none saved to
        restore it from: a saved signal before, or another URL) is refused,
        as a webhook's own target's is."""
        if self.url is None:
            return self
        prior_url = prior.url if isinstance(prior, BowerConfig) else None
        url = restore_masked_url(self.url, prior_url)
        if looks_redacted_url(url) and url != prior_url:
            raise SecretNotKeptError(URL_MASKED_REFUSAL, "url")
        return self.model_copy(update={"url": url})

    def has_masked_secret(self) -> bool:
        return self.url is not None and looks_redacted_url(self.url)


class BowerResult(BaseModel):
    """Result a bower run writes to WatchActionRun.result: the HTTP status of
    the push and how many rows OpenBower accepted (fewer than sent when it
    already held some, by external_id). A refused push keeps OpenBower's
    `error` code and `detail`, its words, cut to BOWER_REFUSAL_MAX_LENGTH, so
    the run says why; rows that don't fit its columns keep the code alone
    (its words there echo a whole cell value). `missing`: the inputs from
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
