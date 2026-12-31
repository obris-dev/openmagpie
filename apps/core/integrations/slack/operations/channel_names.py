"""`SlackChannelNamesOperation(account_id, channels).run()`: the names of the
channels Slack steps post to, as Slack gives them now, for what a step's
save keeps beside its `channel_id`, to show it by. Best effort and bounded:
one `conversations.info` a channel, all of them within `BUDGET_SECONDS`. A
channel Slack says is gone (deleted, archived) is `gone`; one it doesn't
name in time (not answering, the app can't see it, a connection that isn't
the account's or can't be used) is in neither, and its step keeps the name
it had."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass, field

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

# One channel: (connection id, channel id).
Channel = tuple[str, str]


@dataclass(frozen=True)
class ChannelNames:
    """What Slack said of each channel asked about: its name (`named`), or
    that it's gone (`gone`). A channel in neither went unanswered."""

    named: dict[Channel, str] = field(default_factory=dict)
    gone: frozenset[Channel] = frozenset()


class SlackChannelNamesOperation:
    def __init__(self, account_id: str, channels: Iterable[Channel]) -> None:
        if not account_id:
            raise ValueError("SlackChannelNamesOperation needs an account_id")
        self.account_id = account_id
        self.channels = list(dict.fromkeys(channels))

    def run(self) -> ChannelNames:
        deadline = time.monotonic() + BUDGET_SECONDS
        clients: dict[str, SlackClient | None] = {}
        named: dict[Channel, str] = {}
        gone: set[Channel] = set()
        for connection_id, channel_id in self.channels:
            left = deadline - time.monotonic()
            if left < CALL_MIN_SECONDS:
                break
            if connection_id not in clients:
                clients[connection_id] = self._client(connection_id)
            client = clients[connection_id]
            if client is None:
                continue
            try:
                name = client.channel_name(channel_id, timeout=min(CALL_TIMEOUT_SECONDS, left / 3))
            except SlackRefused as exc:
                if exc.channel_gone:
                    gone.add((connection_id, channel_id))
                logger.info("slack channel %s not named: %s", channel_id, exc.error)
                continue
            except SlackError as exc:
                logger.info("slack channel %s not named: %s", channel_id, type(exc).__name__)
                continue
            if name:
                named[(connection_id, channel_id)] = name
        return ChannelNames(named=named, gone=frozenset(gone))

    def _client(self, connection_id: str) -> SlackClient | None:
        """The connection's client, or None when it isn't the account's or
        can't be used (its step's save says so, or its run does)."""
        try:
            settings = slack_settings(self.account_id, connection_id)
        except SlackConnectionUnavailable:
            return None
        return SlackClient(api_url=settings.api_url, bot_token=settings.bot_token)
