"""WebhookAction: deliver feed items to an HTTP endpoint (kind=`webhook`).

Sends one self-describing `WebhookPayload` (watch + window + per-item source)
to where the step sends (its own URL, or its saved webhook's: `WatchActionService.step_target`)
with its method (POST | PUT | PATCH). Instant is a one-item batch ; digest is
N items in one window: ONE payload shape for both. The attempt and its status handling are `_http_delivery`'s.
"""

from __future__ import annotations

from typing import Any

import httpx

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
from watches.services import WatchActionService
from watches.services.watches._step_targets import TargetUnavailableError

from ._config import load_typed
from ._http_delivery import DeliveryMessages, HttpDelivery, deliver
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
        try:
            target = WatchActionService(account_id=str(action.account_id)).step_target(config)
        except TargetUnavailableError as exc:
            return ActionResult(state=WatchActionRunState.ERRORED, error=str(exc))
        payload = build_payload(action, items, context)
        # Dedup is uniform across cadences: every item carries its `key` in the
        # body (instant is a one-item batch), so there's no separate header.
        delivery = HttpDelivery(
            action_id=str(action.id),
            log_label="webhook",
            url=target.url,
            method=target.method.value,
            headers_for=target.sent_headers,
            body=payload.model_dump(mode="json"),
            item_count=len(items),
            messages=_MESSAGES,
        )
        return deliver(delivery, _result_for)

    def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
        """One post's fields as a payload (`build_payload`) carried them: its
        item by `key`, field -> value as sent."""
        item = feed_item_entry(delivery_body, entries="items", key_field="key", key=key)
        return WebhookItem.model_validate(item).item if item is not None else None


_MESSAGES = DeliveryMessages(
    blocked=run_messages.WEBHOOK_BLOCKED,
    redirect=run_messages.WEBHOOK_REDIRECT,
    rejected=lambda _status: run_messages.WEBHOOK_REJECTED,
)


def _result_for(http_status: int, _response: httpx.Response | None) -> dict[str, Any]:
    return WebhookResult(http_status=http_status).model_dump(mode="json")


def build_payload(action: WatchAction, items: list[ActionItem], context: ActionContext) -> WebhookPayload:
    """The self-describing body (shared with a step's test, `step_test`) for both cadences: watch ref, cadence, the
    digest window (None for instant), and the per-item key/source plus the
    item body: its inputs (`ActionItem.inputs`)."""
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
                key=it.key,
                source=WebhookSource(
                    label=it.source_label, kind=it.source_kind, pattern_id=it.source_meta.get("pattern_id")
                ),
                item=it.inputs,
            )
            for it in items
        ],
    )
