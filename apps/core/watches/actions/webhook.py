"""WebhookAction: deliver feed items to an HTTP endpoint (kind=`webhook`).

Sends one self-describing `WebhookPayload` (watch + window + per-item source)
to where the step sends (its own URL, or its saved webhook's: `webhook_target`)
with its method (POST | PUT | PATCH). Instant is a one-item batch ; digest is
N items in one window: ONE payload shape for both. The attempt and its status handling are `_http_delivery`'s.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import ValidationError

from openmagpie_schema.watch_actions import (
    WebhookConfig,
    WebhookItem,
    WebhookPayload,
    WebhookResult,
    WebhookSource,
    WebhookTarget,
    WebhookWatchRef,
    WebhookWindow,
)
from openmagpie_schema.watch_enums import WatchActionKind
from vault.box import SecretsUnreadable
from vault.services import SecretOwnerGone
from watches import run_messages
from watches.delivered_item import feed_item_entry
from watches.models import WatchAction
from webhooks.services import WebhookService

from ._delivery_action import HttpDeliveryAction, SendTarget, TargetUnavailableError
from ._http_delivery import DeliveryMessages
from .protocol import ActionContext, ActionItem

logger = logging.getLogger("watches")


class WebhookAction(HttpDeliveryAction[WebhookConfig]):
    """Delivers items to a URL ; the response sets the run's result and the
    call is recorded."""

    kind = WatchActionKind.WEBHOOK.value
    config_class = WebhookConfig
    log_label = "webhook"

    def target(self, config: WebhookConfig, *, account_id: str) -> SendTarget:
        target = webhook_target(config, account_id=account_id)
        # A refusal is fixed where the target lives: the step, or the saved
        # webhook in Settings.
        messages = _OWN_TARGET if config.webhook_id is None else _SAVED_WEBHOOK
        return SendTarget(
            url=target.url, method=target.method.value, headers_for=target.sent_headers, messages=messages
        )

    def body(
        self, action: WatchAction, items: list[ActionItem], context: ActionContext, *, config: WebhookConfig
    ) -> dict[str, Any]:
        # Dedup is uniform across cadences: every item carries its `key` in the
        # body (instant is a one-item batch), so there's no separate header.
        return build_payload(action, items, context).model_dump(mode="json")

    def result_for(self, http_status: int, response: httpx.Response | None) -> dict[str, Any]:
        return WebhookResult(http_status=http_status).model_dump(mode="json")

    def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
        """One post's fields as a payload (`build_payload`) carried them: its
        item by `key`, field -> value as sent."""
        item = feed_item_entry(delivery_body, entries="items", key_field="key", key=key)
        return WebhookItem.model_validate(item).item if item is not None else None


_OWN_TARGET = DeliveryMessages(
    blocked=run_messages.WEBHOOK_BLOCKED,
    redirect=run_messages.WEBHOOK_REDIRECT,
    rejected=lambda _status: run_messages.WEBHOOK_REJECTED,
)
_SAVED_WEBHOOK = DeliveryMessages(
    blocked=run_messages.WEBHOOK_BLOCKED,
    redirect=run_messages.WEBHOOK_SAVED_REDIRECT,
    rejected=lambda _status: run_messages.WEBHOOK_SAVED_REJECTED,
)


def webhook_target(config: WebhookConfig, *, account_id: str) -> WebhookTarget:
    """Where a webhook step with `config` sends, read now (its `target`, which
    a send and a step's Send a test both read): its own target, or its saved webhook's, checked in
    full as a send needs. Raises `TargetUnavailableError` when the saved
    webhook is gone, can't be read with this server's key, or no longer
    passes today's checks."""
    own = config.own_target()
    if own is not None:
        return own
    assert config.webhook_id is not None  # one or the other (`WebhookConfig._one_target`)
    try:
        return WebhookService(account_id=account_id).sendable_target_by_id(config.webhook_id)
    except SecretOwnerGone as exc:
        raise TargetUnavailableError(run_messages.WEBHOOK_SAVED_GONE) from exc
    except SecretsUnreadable as exc:
        logger.warning("webhook %s: its saved target can't be read with this server's key", config.webhook_id)
        raise TargetUnavailableError(run_messages.WEBHOOK_SAVED_UNREADABLE) from exc
    except ValidationError as exc:
        # Where it fails, never what's there: the target's values are secrets.
        failing = ", ".join(".".join(str(part) for part in error["loc"]) for error in exc.errors())
        logger.warning("webhook %s: its saved target doesn't pass today's checks (%s)", config.webhook_id, failing)
        raise TargetUnavailableError(run_messages.WEBHOOK_SAVED_INVALID) from exc


def build_payload(action: WatchAction, items: list[ActionItem], context: ActionContext) -> WebhookPayload:
    """The self-describing body (its `body`, which a step's test sends too) for both cadences: watch ref, cadence, the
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
