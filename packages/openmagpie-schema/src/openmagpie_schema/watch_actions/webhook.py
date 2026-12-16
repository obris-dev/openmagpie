"""The webhook kind: HTTP delivery config + result (POST | PUT | PATCH).

The first SECRET-BEARING kind: its target (`_webhook_target`: the URL
path/query, header values and the `auth` secret) can carry tokens, so this is
the module that exercises the `redacted_dump` / `merge_preserving` machinery
(see `_secrets`).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, ClassVar
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionKind

from ._delivery import DeliveryConfigBase, DeliveryItemFields
from ._inputs import MissingInput
from ._webhook_target import WebhookTargetFields
from .base import WatchActionConfigBase, WatchActionConfigSummary


class WebhookConfig(WebhookTargetFields, DeliveryItemFields, DeliveryConfigBase):
    """Config for a WatchAction with kind == 'webhook'.

    Where it sends and how it signs in are its target (`WebhookTargetFields`:
    `url`, `method`, `headers`, `auth`). `fields` maps each key it sends to
    its input (`_inputs`: an item field, or another step's output by
    `{"step", "field"}`); set, it is exactly what's sent; empty, the item as
    it is (`DeliveryItemFields`, which refuses the older `include_fields`).
    `delivery` / `digest_interval_seconds` (from the base) pick instant vs
    batched delivery.

    Secret-bearing: the target's secrets are masked by `redacted_dump` and
    carried forward by `merge_preserving` when the operator leaves them
    masked on an edit (`target_redacted` / `target_restored`)."""

    CONFIG_KIND: ClassVar[str] = WatchActionKind.WEBHOOK.value
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {
        **WebhookTargetFields.KEPT_WHEN_SAVED,
        **DeliveryItemFields.KEPT_WHEN_SAVED,
    }

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    def redacted_dump(self) -> dict[str, Any]:
        """The config with its target's secrets masked (`target_redacted`)."""
        return {**self.model_dump(mode="json"), **self.target_redacted()}

    def summary(self) -> WatchActionConfigSummary:
        host = urlsplit(self.url).hostname or "?"
        return WatchActionConfigSummary(detail=f"{self.method.value} {host} ({self.delivery_label()})")

    def merge_preserving(self, prior: WatchActionConfigBase) -> WebhookConfig:
        """Restore the target's secrets the operator left masked from `prior`
        (`target_restored`)."""
        prior_webhook = prior if isinstance(prior, WebhookConfig) else None
        return self.model_copy(update=self.target_restored(prior_webhook))

    def has_masked_secret(self) -> bool:
        """Used by the core's write path to refuse a masked secret on a new
        step (nothing to restore it from): `target_has_masked`."""
        return self.target_has_masked()


class WebhookResult(BaseModel):
    """Result a webhook run writes to WatchActionRun.result: the HTTP status
    of the call that SUCCEEDED (a 2xx ; a non-2xx raises and the run is
    FAILED instead), and the inputs from other steps it went without, and why."""

    http_status: int
    missing: list[MissingInput] = Field(default_factory=list)


# ── Outbound payload contract (the body sent to the receiver) ──────────────


class WebhookWatchRef(BaseModel):
    """Identifies the watch a delivery came from, so a receiver can label the
    source listener (the fix for the "(unnamed listener)" digest)."""

    id: str
    name: str


class WebhookWindow(BaseModel):
    """The time window a digest batch covers. Null on instant delivery (a
    single item, no window)."""

    since: datetime
    until: datetime


class WebhookSource(BaseModel):
    """Which feed source an item came from: the source's display `label`, its
    connector `kind`, and the optional operator-supplied `pattern_id` tag
    (yield attribution: which listening pattern produced this item).
    `pattern_id` is None when the source carries no pattern tag (e.g. a
    non-listening source) ; receivers map it to their pattern-attribution
    field when present."""

    label: str
    kind: str
    pattern_id: str | None = None


class WebhookItem(BaseModel):
    """One delivered item: its stable `key` (source:external_id), the
    originating `source`, and the `item` body: the step's inputs for it (its
    `fields`, or every item field)."""

    key: str
    source: WebhookSource
    item: dict[str, Any] = Field(default_factory=dict)


class WebhookPayload(BaseModel):
    """The HTTP body delivered for BOTH cadences. Instant is a one-item batch
    with `window` null ; digest carries N items plus the window bounds. The
    shape is self-describing: a receiver renders it (which watch, which window,
    per-item source) without out-of-band knowledge."""

    watch: WebhookWatchRef
    action_id: str
    delivery: DeliveryCadence
    window: WebhookWindow | None = None
    items: list[WebhookItem] = Field(default_factory=list)
