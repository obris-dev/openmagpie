"""BowerAction: deliver feed items to an OpenBower custom signal (kind=`bower`).

POSTs OpenBower's push envelope to the signal's webhook URL. The push both
ways (the envelope, its caps and headers, a sent row read back, what
OpenBower's answer says) is the integration's (`integrations.openbower.push`);
this is the step. The attempt and its status handling are `_http_delivery`'s.
"""

from __future__ import annotations

from typing import Any

from integrations.openbower import push
from openmagpie_schema.watch_actions import BowerConfig
from openmagpie_schema.watch_enums import WatchActionKind, WatchActionRunState
from watches import run_messages
from watches.delivered_item import feed_item_entry
from watches.models import WatchAction

from ._config import load_typed
from ._http_delivery import DeliveryMessages, HttpDelivery, deliver
from .protocol import Action, ActionContext, ActionItem, ActionResult


class BowerAction(Action):
    """Delivers items to a custom signal as rows. `run` handles instant (one
    item) and digest (N items) alike."""

    kind = WatchActionKind.BOWER.value
    # A larger digest drains in slices of one push each.
    max_batch_items = push.MAX_ROWS
    max_batch_bytes = push.MAX_BYTES

    def run(self, action: WatchAction, *, items: list[ActionItem], context: ActionContext) -> ActionResult:
        config = load_typed(action, BowerConfig, log_label="bower")
        if config is None:
            return ActionResult(state=WatchActionRunState.ERRORED, error=run_messages.CONFIG_INVALID)
        envelope = push.build_push(str(action.id), items)
        delivery = HttpDelivery(
            action_id=str(action.id),
            log_label="bower",
            url=config.url,
            method="POST",
            headers_for=push.headers,
            body=envelope.model_dump(mode="json"),
            item_count=len(items),
            messages=_MESSAGES,
        )
        return deliver(delivery, push.result_of)

    def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
        """One item's cells as the push carried them: its row by key, read by
        the integration beside the envelope it built (`push.row_cells`)."""
        row = feed_item_entry(delivery_body, entries=push.ROWS, key_field=push.ROW_KEY, key=key)
        return push.row_cells(row) if row is not None else None


def _rejected(status: int) -> str:
    return run_messages.BOWER_URL_GONE if push.url_gone(status) else run_messages.BOWER_REJECTED


_MESSAGES = DeliveryMessages(
    blocked=run_messages.BOWER_BLOCKED, redirect=run_messages.BOWER_REDIRECT, rejected=_rejected
)
