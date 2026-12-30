"""`SlackChannelsOperation(connection_id, settings).run()`: the channels a
Slack connection's bot can see, by name, for a step's channel picker. What
keeps it from listing them is the coded 409 (`ConnectionNeeded`: Slack
doesn't take the saved bot token, or the app lacks a scope) or
`SlackUnavailable` (Slack not answering, with how long it asked to wait)."""

from __future__ import annotations

from openmagpie_schema.connection_refusals import ConnectionProblem
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase
from openmagpie_schema.slack import SlackChannelListResponse, SlackSettings

from ...services import ConnectionNeeded
from ..exceptions import RateLimited, SlackError, SlackRefused
from ..services.client import SlackClient
from ..words import SAVED_SCOPES_MISSING, TOKEN, named_scopes, said

# What the 409 says the list was for.
LISTING = "list its channels"


class SlackUnavailable(Exception):
    """Slack didn't give the list: why, in words; `rate_limited` when it
    asked to slow down, for `retry_after` seconds when it said."""

    def __init__(self, words: str, *, rate_limited: bool = False, retry_after: int | None = None) -> None:
        super().__init__(words)
        self.rate_limited = rate_limited
        self.retry_after = retry_after


class SlackChannelsOperation:
    def __init__(self, connection_id: str, settings: ConnectionSettingsBase) -> None:
        if not isinstance(settings, SlackSettings):
            raise ValueError(f"a Slack connection read as {type(settings).__name__}")
        self.connection_id = connection_id
        self.slack = settings

    def run(self) -> SlackChannelListResponse:
        try:
            return SlackClient(api_url=self.slack.api_url, bot_token=self.slack.bot_token).channels()
        except SlackRefused as exc:
            if exc.token_refused:
                raise ConnectionNeeded.key_not_accepted(
                    ConnectionKind.SLACK, self.connection_id, doing=LISTING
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
