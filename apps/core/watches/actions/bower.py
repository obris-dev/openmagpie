"""BowerAction: deliver feed items to an OpenBower custom signal (kind=`bower`).

Rows go to a signal's webhook URL: the step's own, or its saved signal's.
The push itself is the integration's (`SignalPush`): the step hands it a
`PushTarget` (its config in OpenBower's terms) and it resolves the URL,
builds the body and reads the answer. The step keeps the run: its words for
each outcome (`run_messages`, by where the URL is fixed: the step, or the
saved signal in Settings), `HttpDeliveryAction`'s run, and `_http_delivery`'s
attempt.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from integrations.openbower.services.signal_push import (
    PushRefusal,
    PushTarget,
    PushUnavailable,
    PushUnavailableReason,
    SavedSignalTarget,
    SignalPush,
    WebhookUrlTarget,
)
from openmagpie_schema.watch_actions import BowerConfig, BowerResult
from openmagpie_schema.watch_enums import WatchActionKind
from watches import run_messages
from watches.delivered_item import feed_item_entry
from watches.models import WatchAction

from ._delivery_action import HttpDeliveryAction, SendTarget, TargetUnavailableError, TestReading
from ._http_delivery import DeliveryMessages
from .protocol import ActionContext, ActionItem


class BowerAction(HttpDeliveryAction[BowerConfig]):
    """Delivers items to a custom signal as rows."""

    kind = WatchActionKind.BOWER.value
    config_class = BowerConfig
    log_label = "bower"
    # A test says how many rows OpenBower took, or what it kept of a refusal.
    test_reads_answer = True
    # A larger digest drains in slices of one push each.
    max_batch_items = SignalPush.MAX_ROWS
    max_batch_bytes = SignalPush.MAX_BYTES

    def target(self, config: BowerConfig, *, account_id: str) -> SendTarget:
        # The step's config in OpenBower's terms, and the words for a URL
        # refused where it lives: the saved signal's in Settings, or the step's.
        push_target: PushTarget
        if config.signal_id is not None:
            push_target, words = SavedSignalTarget(config.signal_id), _SAVED_SIGNAL
        else:
            assert config.url is not None  # one or the other (`BowerConfig._one_target`)
            push_target, words = WebhookUrlTarget(config.url), _OWN_URL
        try:
            url = SignalPush(account_id=account_id).url(push_target)
        except PushUnavailable as exc:
            raise TargetUnavailableError(_UNAVAILABLE[exc.reason]) from exc
        return SendTarget(url=url, method=SignalPush.METHOD, headers_for=SignalPush.headers, messages=words)

    def body(
        self, action: WatchAction, items: list[ActionItem], context: ActionContext, *, config: BowerConfig
    ) -> dict[str, Any]:
        return SignalPush.body(str(action.id), items)

    def result_for(self, http_status: int, response: httpx.Response | None) -> dict[str, Any]:
        return SignalPush.answer(http_status, response)

    def test_reading(self, result: dict[str, Any]) -> TestReading:
        """The rows OpenBower took, or its words for refusing them (none for
        rows that don't fit: the integration keeps only its code there)."""
        read = BowerResult.model_validate(result)
        return TestReading(accepted=read.accepted, detail=read.detail or None)

    def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
        """One item's cells as the push carried them: its row by key, its
        cells read by the integration (`SignalPush.sent_cells`)."""
        row = feed_item_entry(delivery_body, entries=SignalPush.ROWS, key_field=SignalPush.ROW_KEY, key=key)
        return SignalPush.sent_cells(row) if row is not None else None


# A saved signal that can't be pushed to, said for the run.
_UNAVAILABLE = {
    PushUnavailableReason.SIGNAL_GONE: run_messages.BOWER_SAVED_GONE,
    PushUnavailableReason.URL_UNREADABLE: run_messages.BOWER_SAVED_UNREADABLE,
    PushUnavailableReason.URL_INVALID: run_messages.BOWER_SAVED_INVALID,
}


def _rejected(url_refused: str) -> Callable[[int], str]:
    def rejected(status: int) -> str:
        refusal = SignalPush.refusal(status)
        if refusal is PushRefusal.URL_REFUSED:
            return url_refused
        if refusal is PushRefusal.ROWS_REFUSED:
            return run_messages.BOWER_REJECTED
        raise ValueError(f"no words for push refusal {refusal!r}")

    return rejected


# A URL OpenBower no longer takes, or answers with a redirect, is fixed where
# it lives: the step's own, or the saved signal's in Settings.
_OWN_URL = DeliveryMessages(
    blocked=run_messages.BOWER_BLOCKED,
    redirect=run_messages.BOWER_REDIRECT,
    rejected=_rejected(run_messages.BOWER_URL_GONE),
)
_SAVED_SIGNAL = DeliveryMessages(
    blocked=run_messages.BOWER_BLOCKED,
    redirect=run_messages.BOWER_SAVED_REDIRECT,
    rejected=_rejected(run_messages.BOWER_SAVED_URL_GONE),
)
