"""`SlackNamesOperation(account_id, recipients).run()`: the names of the
channels and users Slack steps post to, as Slack gives them now, for the
name a step's save keeps in its `recipient`, to show it by. Best effort and
bounded: one `conversations.info` a channel and one `users.info` a user (by
the recipient's `kind`), all of them within `BUDGET_SECONDS`. One Slack says is gone (deleted, archived,
deactivated) is `gone`; one it doesn't name in time (not answering, the app
can't see it, a connection that isn't the account's or can't be used) is in
neither, and its step keeps the name it had."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from openmagpie_schema.slack import SlackRecipientKind

from ..exceptions import SlackError, SlackRefused
from ..services.client import SlackClient
from ..services.connection import SlackConnectionUnavailable, slack_settings

logger = logging.getLogger("integrations.slack")

# A save waits on these: all the names within BUDGET_SECONDS, each call's
# timeout a third of what's left (as the channel list's pages), at most
# CALL_TIMEOUT_SECONDS; with less than CALL_MIN_SECONDS left, the rest are
# left out.
BUDGET_SECONDS = 4
CALL_TIMEOUT_SECONDS = 2
CALL_MIN_SECONDS = 1


@dataclass(frozen=True)
class Recipient:
    """One channel or user a step posts to, through connection `connection_id`."""

    connection_id: str
    kind: SlackRecipientKind
    id: str


@dataclass(frozen=True)
class RecipientNames:
    """What Slack said of each channel or user asked about: its name
    (`named`), or that it's gone (`gone`). One in neither went unanswered."""

    named: dict[Recipient, str] = field(default_factory=dict)
    gone: frozenset[Recipient] = frozenset()


class SlackNamesOperation:
    def __init__(self, account_id: str, recipients: Iterable[Recipient]) -> None:
        if not account_id:
            raise ValueError("SlackNamesOperation needs an account_id")
        self.account_id = account_id
        self.recipients = list(dict.fromkeys(recipients))

    def run(self) -> RecipientNames:
        deadline = time.monotonic() + BUDGET_SECONDS
        clients: dict[str, SlackClient | None] = {}
        named: dict[Recipient, str] = {}
        gone: set[Recipient] = set()
        for recipient in self.recipients:
            left = deadline - time.monotonic()
            if left < CALL_MIN_SECONDS:
                break
            if recipient.connection_id not in clients:
                clients[recipient.connection_id] = self._client(recipient.connection_id)
            client = clients[recipient.connection_id]
            if client is None:
                continue
            try:
                name = _name_call(client, recipient.kind)(recipient.id, timeout=min(CALL_TIMEOUT_SECONDS, left / 3))
            except SlackRefused as exc:
                if exc.recipient_gone:
                    gone.add(recipient)
                logger.info("slack recipient %s not named: %s", recipient.id, exc.error)
                continue
            except SlackError as exc:
                logger.info("slack recipient %s not named: %s", recipient.id, type(exc).__name__)
                continue
            if name:
                named[recipient] = name
        return RecipientNames(named=named, gone=frozenset(gone))

    def _client(self, connection_id: str) -> SlackClient | None:
        """The connection's client, or None when it isn't the account's or
        can't be used (its step's save says so, or its run does)."""
        try:
            settings = slack_settings(self.account_id, connection_id)
        except SlackConnectionUnavailable:
            return None
        return SlackClient(api_url=settings.api_url, bot_token=settings.bot_token)


def _name_call(client: SlackClient, kind: SlackRecipientKind) -> Callable[..., str]:
    """The client's call that names a recipient of `kind`; a kind it has none for raises."""
    calls: dict[SlackRecipientKind, Callable[..., str]] = {
        SlackRecipientKind.CHANNEL: client.channel_name,
        SlackRecipientKind.USER: client.user_name,
    }
    if kind not in calls:
        raise ValueError(f"no Slack call names a recipient of kind {kind!r}")
    return calls[kind]
