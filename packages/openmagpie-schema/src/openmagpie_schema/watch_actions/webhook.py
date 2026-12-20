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

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import ActionResourceKind, DeliveryCadence, WatchActionKind, WebhookMethod

from ._delivery import DeliveryConfigBase, DeliveryItemFields
from ._inputs import MissingInput
from ._webhook_target import TargetFields, WebhookTarget
from .base import RESOURCE_ID_MAX, ActionResource, WatchActionConfigBase, WatchActionConfigSummary


class WebhookConfig(TargetFields, DeliveryItemFields, DeliveryConfigBase):
    """Config for a WatchAction with kind == 'webhook'.

    Where it sends is one of two: its own target (`url`, `method`,
    `headers`, `auth`: `own_target`), or a saved webhook (`webhook_id`),
    whose target the server reads at send time. `fields` maps each key it
    sends to its input (`_inputs`: an item field, or another step's output by
    `{"step", "field"}`); set, it is exactly what's sent; empty, the item as
    it is (`DeliveryItemFields`, which refuses the older `include_fields`).
    `delivery` / `digest_interval_seconds` (from the base) pick instant vs
    batched delivery.

    Secret-bearing: its own target's secrets are masked by `redacted_dump`
    and carried forward by `merge_preserving` when the operator leaves them
    masked on an edit (`target_redacted` / `target_restored`). A saved
    webhook's secrets are never in a step's config."""

    CONFIG_KIND: ClassVar[str] = WatchActionKind.WEBHOOK.value
    RESOURCE_FIELD: ClassVar[str] = "webhook_id"
    OWN_TARGET_FIELDS: ClassVar[tuple[str, ...]] = ("url", "method", "headers", "auth")
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {
        **TargetFields.KEPT_WHEN_SAVED,
        "webhook_id": "`webhook_id: null` with a `url` to send to its own URL",
        **DeliveryItemFields.KEPT_WHEN_SAVED,
    }

    webhook_id: StoredStr | None = Field(
        default=None,
        validate_default=True,
        description="A saved webhook to send to (`magpie webhook list`), in place of `url`, `method`, `headers` "
        "and `auth`, which it takes from that webhook. A step has exactly one of `url` and `webhook_id`.",
    )

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("webhook_id", mode="after")
    @classmethod
    def _one_target(cls, webhook_id: str | None, info: ValidationInfo) -> str | None:
        """Exactly one place to send: its own `url`, or a saved webhook, which
        brings its own method, headers and auth. Checked on `webhook_id`
        (declared last, so the rest are in `info.data`), so a refusal is under
        it and names what to remove."""
        if webhook_id is not None and not 0 < len(webhook_id) <= RESOURCE_ID_MAX:
            raise ValueError("`webhook_id` isn't a saved webhook's id; pick one of the account's saved webhooks")
        data = info.data
        if "url" not in data:
            return webhook_id  # its own check refused the URL: said there
        if webhook_id is None:
            if data["url"] is None:
                raise ValueError("set `url`, or `webhook_id` to send to a saved webhook")
            return webhook_id
        if data["url"] is not None:
            raise ValueError("set `url` or `webhook_id`, not both")
        own = [
            name
            for name, is_set in (
                ("method", data.get("method", WebhookMethod.POST) is not WebhookMethod.POST),
                ("headers", bool(data.get("headers"))),
                ("auth", data.get("auth") is not None),
            )
            if is_set
        ]
        if own:
            listed = " and ".join(f"`{name}`" for name in own)
            raise ValueError(f"a step that sends to a saved webhook takes its {listed} from it: remove {listed}")
        return webhook_id

    def resource(self) -> ActionResource | None:
        """The saved webhook it sends to, if it does."""
        return None if self.webhook_id is None else ActionResource(ActionResourceKind.WEBHOOK, self.webhook_id)

    def own_target(self) -> WebhookTarget | None:
        """Its own target, or None when it sends to a saved webhook. Its
        fields passed the same checks a `WebhookTarget` makes (`TargetFields`),
        so it's built without checking them twice."""
        if self.url is None:
            return None
        return WebhookTarget.model_construct(url=self.url, method=self.method, headers=self.headers, auth=self.auth)

    def redacted_dump(self) -> dict[str, Any]:
        """The config with its own target's secrets masked (`target_redacted`)."""
        dumped = self.model_dump(mode="json")
        target = self.own_target()
        return dumped if target is None else {**dumped, **target.target_redacted()}

    def summary(self) -> WatchActionConfigSummary:
        if self.url is None:
            return WatchActionConfigSummary(detail=f"a saved webhook ({self.delivery_label()})")
        host = urlsplit(self.url).hostname or "?"
        return WatchActionConfigSummary(detail=f"{self.method.value} {host} ({self.delivery_label()})")

    def merge_preserving(self, prior: WatchActionConfigBase) -> WebhookConfig:
        """Restore the secrets the operator left masked in its own target
        from `prior`'s own target (`target_restored`); none to restore when it
        sends to a saved webhook, or `prior` did (a masked one is refused)."""
        target = self.own_target()
        if target is None:
            return self
        prior_target = prior.own_target() if isinstance(prior, WebhookConfig) else None
        return self.model_copy(update=target.target_restored(prior_target))

    def has_masked_secret(self) -> bool:
        """Used by the core's write path to refuse a masked secret on a new
        step (nothing to restore it from): `target_has_masked`."""
        target = self.own_target()
        return target is not None and target.target_has_masked()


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
