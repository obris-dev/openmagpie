"""A push to an OpenBower signal (`SignalPush`): what a watch step hands the
integration to send rows, in OpenBower's terms (a `PushTarget`, never a
step's config). The integration owns the push end to end on OpenBower's
side: which URL it goes to (a saved signal's, read from the vault and checked
as an import checks one, or one given as is), the body, how OpenBower's
answer reads, and what a refusal means. The step owns the run: the HTTP attempt
(`watches.actions._http_delivery`), the run's state, and the words a run
shows. The wire format itself is `push_protocol`'s."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, assert_never

import httpx

from vault.box import SecretsUnreadable
from vault.services import SecretOwnerGone

from .. import push_protocol
from .signals import OpenBowerSignalService

logger = logging.getLogger("integrations.openbower")


@dataclass(frozen=True)
class SavedSignalTarget:
    """A push to a saved signal: its webhook URL read from the vault when the
    push is sent."""

    signal_id: str


@dataclass(frozen=True)
class WebhookUrlTarget:
    """A push to a webhook URL given as is."""

    webhook_url: str


# Where a push goes. A closed set: `SignalPush.url` matches it exhaustively.
PushTarget = SavedSignalTarget | WebhookUrlTarget


class PushUnavailableReason(StrEnum):
    """Why a push to a saved signal can't be sent."""

    SIGNAL_GONE = "signal_gone"  # not the account's saved signal (never was, or deleted)
    URL_UNREADABLE = "url_unreadable"  # its URL can't be opened with this server's key
    URL_INVALID = "url_invalid"  # its URL no longer passes today's checks


class PushUnavailable(Exception):
    """A push that can't be sent; `reason` says why."""

    def __init__(self, reason: PushUnavailableReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


class PushRefusal(StrEnum):
    """What a refused push means, by OpenBower's status."""

    URL_REFUSED = "url_refused"  # the webhook URL no longer works (a rotated token, a deleted signal)
    ROWS_REFUSED = "rows_refused"  # OpenBower took the URL but refused the rows (its answer says why)


class SignalPush:
    """OpenBower's push for one account: where a target's push goes (`url`,
    the account's saved signals read through it), and, the same for every
    signal, its caps, the body, the answer and what a refusal means (class
    level: a step reads them without an account). The one way `watches`
    reaches the push: `push_protocol` is this's."""

    METHOD = "POST"
    # The most rows, and the most bytes, OpenBower takes in one push.
    MAX_ROWS = push_protocol.MAX_ROWS
    MAX_BYTES = push_protocol.MAX_BYTES
    # Where a sent body holds its rows, and what keys each to its item.
    ROWS = push_protocol.ROWS
    ROW_KEY = push_protocol.ROW_KEY

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("SignalPush needs an account_id")
        self.account_id = account_id

    def url(self, target: PushTarget) -> str:
        """The webhook URL `target`'s push goes to, read now. Raises
        `PushUnavailable` when a saved signal is gone, or its URL can't be
        read with this server's key or no longer passes today's checks."""
        match target:
            case WebhookUrlTarget(webhook_url=url):
                return url
            case SavedSignalTarget(signal_id=signal_id):
                return self._saved_signal_url(signal_id)
            case _:
                assert_never(target)

    def _saved_signal_url(self, signal_id: str) -> str:
        signals = OpenBowerSignalService(account_id=self.account_id)
        try:
            return signals.sendable_url_by_id(signal_id)
        except SecretOwnerGone as exc:
            raise PushUnavailable(PushUnavailableReason.SIGNAL_GONE) from exc
        except SecretsUnreadable as exc:
            logger.warning("openbower signal %s: its saved webhook URL can't be read with this server's key", signal_id)
            raise PushUnavailable(PushUnavailableReason.URL_UNREADABLE) from exc
        except ValueError as exc:
            # Never the URL itself: its path holds the signal's token.
            logger.warning("openbower signal %s: its saved webhook URL doesn't pass today's checks", signal_id)
            raise PushUnavailable(PushUnavailableReason.URL_INVALID) from exc

    @staticmethod
    def headers(body: bytes) -> dict[str, str]:
        """The headers for the bytes sent (none: the URL is the push's secret)."""
        return push_protocol.headers(body)

    @staticmethod
    def body(action_id: str, items: Sequence[push_protocol.PushItem]) -> dict[str, Any]:
        """The push body for `items`, as JSON: a row per item, keyed by the
        item's key; a resend of the same batch is the same request."""
        return push_protocol.body_for(action_id, items).model_dump(mode="json")

    @staticmethod
    def answer(http_status: int, response: httpx.Response | None) -> dict[str, Any]:
        """OpenBower's answer as a run's result: the status, and the rows it
        took or its refusal's code and words."""
        return push_protocol.run_result(http_status, response)

    @staticmethod
    def refusal(http_status: int) -> PushRefusal:
        """What a refused push's status means."""
        return PushRefusal.URL_REFUSED if push_protocol.url_refused(http_status) else PushRefusal.ROWS_REFUSED

    @staticmethod
    def sent_cells(row: dict[str, Any]) -> dict[str, str]:
        """A sent row's cells, column -> value, as the push carried them.
        Raises pydantic's ValidationError when it isn't a row."""
        return push_protocol.sent_cells(row)
