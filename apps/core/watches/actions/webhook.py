"""WebhookAction: deliver feed items to an HTTP endpoint (kind=`webhook`).

Sends one self-describing `WebhookPayload` (watch + window + per-item source)
to the configured URL with the configured method (POST | PUT | PATCH). Instant
is a one-item batch ; digest is N items in one window: ONE payload shape for
both. The attempt and its status handling are `_http_delivery`'s.
"""

from __future__ import annotations

from typing import Any

from openmagpie_schema.watch_actions import (
    WebhookConfig,
    WebhookItem,
    WebhookPayload,
    WebhookResult,
    WebhookSource,
    WebhookWatchRef,
    WebhookWindow,
)
from openmagpie_schema.watch_enums import WatchActionKind, WatchActionRunState
from watches import run_messages
from watches.delivered_item import feed_item_entry
from watches.models import WatchAction

from ._config import load_typed
from ._http_delivery import DeliveryMessages, HttpDelivery, deliver
from ._values import OutgoingItem, outgoing_items, tally
from .protocol import Action, ActionContext, ActionItem, ActionResult


class WebhookAction(Action):
    """Delivers items to a URL ; the response sets the run's result and the
    call is recorded. `run` handles instant (one item) and digest (N items)
    alike."""

    kind = WatchActionKind.WEBHOOK.value

    def run(self, action: WatchAction, *, items: list[ActionItem], context: ActionContext) -> ActionResult:
        config = load_typed(action, WebhookConfig, log_label="webhook")
        if config is None:
            # No call was made: a base result, no OutboundCall to log.
            return ActionResult(state=WatchActionRunState.ERRORED, error=run_messages.CONFIG_INVALID)
        outgoing = outgoing_items(items, config.value_map())
        payload = _build_payload(action, config, items, context, outgoing=outgoing)
        missing = tally(outgoing)
        # Dedup is uniform across cadences: every item carries its `key` in the
        # body (instant is a one-item batch), so there's no separate header.
        delivery = HttpDelivery(
            action_id=str(action.id),
            log_label="webhook",
            url=config.url,
            method=config.method.value,
            headers=dict(config.headers),
            body=payload.model_dump(mode="json"),
            item_count=len(items),
            messages=_MESSAGES,
        )
        return deliver(
            delivery,
            lambda http_status, _response: WebhookResult(http_status=http_status, missing=missing).model_dump(
                mode="json"
            ),
        )

    def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
        """One post's fields as a payload (`_build_payload`) carried them: its
        item by `key`, field -> value as sent."""
        item = feed_item_entry(delivery_body, entries="items", key_field="key", key=key)
        return WebhookItem.model_validate(item).item if item is not None else None

    def delivered_item_order(self, config: WebhookConfig, /) -> list[str]:
        """The order the step lists its fields in (`fields`, else
        `include_fields`): the body's own order isn't kept (stored as jsonb),
        so this is the one the step was given."""
        return list(config.fields) or list(config.include_fields)


_MESSAGES = DeliveryMessages(
    blocked=run_messages.WEBHOOK_BLOCKED,
    redirect=run_messages.WEBHOOK_REDIRECT,
    rejected=lambda _status: run_messages.WEBHOOK_REJECTED,
)


def _build_payload(
    action: WatchAction,
    config: WebhookConfig,
    items: list[ActionItem],
    context: ActionContext,
    *,
    outgoing: list[OutgoingItem] | None = None,
) -> WebhookPayload:
    """The self-describing body for both cadences: watch ref, cadence, the
    digest window (None for instant), and the per-item key/source plus the
    item body: its `fields` map worked out (`outgoing`, built here when not
    given), else its item fields filtered."""
    outgoing = outgoing if outgoing is not None else outgoing_items(items, config.value_map())
    window = (
        WebhookWindow(since=context.window_since, until=context.window_until)
        if context.window_since is not None and context.window_until is not None
        else None
    )
    return WebhookPayload(
        watch=WebhookWatchRef(id=context.watch_id, name=context.watch_name),
        action_id=str(action.id),
        delivery=context.delivery,
        window=window,
        items=[
            WebhookItem(
                key=out.item.key,
                source=WebhookSource(
                    label=out.item.source_label,
                    kind=out.item.source_kind,
                    pattern_id=out.item.source_meta.get("pattern_id"),
                ),
                item=out.values if config.fields else _filtered(out.item.data, config.include_fields),
            )
            for out in outgoing
        ],
    )


def _filtered(item_data: dict, include_fields: list[str]) -> dict[str, Any]:
    """The item dict, narrowed to `include_fields` (empty = send all).
    Unknown field names are silently skipped (the whitelist is advisory)."""
    if not include_fields:
        return item_data
    return {k: item_data[k] for k in include_fields if k in item_data}
