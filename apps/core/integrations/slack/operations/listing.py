"""What a Slack connection lists for a Slack step's pickers, the channels
its bot can see (`SlackChannelsOperation`) and the workspace's users
(`SlackUsersOperation`), each `(connection_id, settings).run()`. What
keeps either from listing is the same: the coded 409 (`ConnectionNeeded`:
Slack doesn't take the saved bot token, or the app lacks a scope) or
`SlackUnavailable` (Slack not answering, with how long it asked to wait)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from openmagpie_schema.connection_refusals import ConnectionProblem
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase
from openmagpie_schema.slack import SlackChannelListResponse, SlackSettings, SlackUserListResponse

from ...services import ConnectionNeeded
from ..exceptions import RateLimited, SlackError, SlackRefused
from ..services.client import SlackClient
from ..words import SAVED_SCOPES_MISSING, TOKEN, named_scopes, said


class SlackUnavailable(Exception):
    """Slack didn't give the list: why, in words; `rate_limited` when it
    asked to slow down, for `retry_after` seconds when it said."""

    def __init__(self, words: str, *, rate_limited: bool = False, retry_after: int | None = None) -> None:
        super().__init__(words)
        self.rate_limited = rate_limited
        self.retry_after = retry_after


class _SlackListOperation[Listing: (SlackChannelListResponse, SlackUserListResponse)](ABC):
    """One list of a Slack connection's: `_list` reads it through the
    client, `DOING` is what the 409 says it was for."""

    DOING: ClassVar[str]

    def __init__(self, connection_id: str, settings: ConnectionSettingsBase) -> None:
        if not isinstance(settings, SlackSettings):
            raise ValueError(f"a Slack connection read as {type(settings).__name__}")
        self.connection_id = connection_id
        self.slack = settings

    @abstractmethod
    def _list(self, client: SlackClient) -> Listing: ...

    def run(self) -> Listing:
        client = SlackClient(api_url=self.slack.api_url, bot_token=self.slack.bot_token)
        try:
            return self._list(client)
        except SlackRefused as exc:
            if exc.token_refused:
                raise ConnectionNeeded.key_not_accepted(
                    ConnectionKind.SLACK, self.connection_id, doing=self.DOING
                ) from exc
            if exc.missing_scope:
                raise self._scopes_missing(exc.needed) from exc
            raise self._unavailable(exc) from exc
        except SlackError as exc:
            raise self._unavailable(exc) from exc

    def _scopes_missing(self, scopes: tuple[str, ...]) -> ConnectionNeeded:
        return ConnectionNeeded(
            ConnectionKind.SLACK,
            SAVED_SCOPES_MISSING.format(scopes=named_scopes(scopes)),
            problem=ConnectionProblem.RECONNECT,
            connection_id=self.connection_id,
            fields=(TOKEN,),
        )

    def _unavailable(self, exc: SlackError) -> SlackUnavailable:
        words = said(exc, self.slack.api_url).words
        if isinstance(exc, RateLimited):
            return SlackUnavailable(words, rate_limited=True, retry_after=exc.retry_after)
        return SlackUnavailable(words)


class SlackChannelsOperation(_SlackListOperation[SlackChannelListResponse]):
    """The channels the bot can see, by name, for a step's channel picker."""

    DOING = "list its channels"

    def _list(self, client: SlackClient) -> SlackChannelListResponse:
        return client.channels()


class SlackUsersOperation(_SlackListOperation[SlackUserListResponse]):
    """The workspace's users, by name, for a step's person picker."""

    DOING = "list its users"

    def _list(self, client: SlackClient) -> SlackUserListResponse:
        return client.users()
