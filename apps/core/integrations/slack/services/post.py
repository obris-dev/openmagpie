"""A post to a Slack channel or person (`SlackPost`): what a watch step hands
the integration to post a message of cards through one of the account's
Slack connections. The integration owns the post on Slack's side: where it goes
(`chat.postMessage` at the connection's API address) and with which token
(the connection's, read from the vault when it's sent), the body
(`..message`), how Slack's answer reads and what a refusal means (Slack
refuses with a 200 and `ok: false`). The step owns the run: the HTTP attempt
(`watches.actions._http_delivery`), its state and the words it shows. A post
isn't a `SlackClient` call: it's the step's delivery, logged as one.
Delivery is at least once: a post Slack took whose answer never came back
(a timeout) is sent again, as it has no key Slack could tell it by."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import httpx

from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.watch_actions import SlackResult

from ...services import ConnectionService
from ..exceptions import (
    RATELIMITED,
    TOKEN_REFUSED_ERRORS,
    NotSlack,
    RateLimited,
    SlackError,
    SlackRefused,
    Unavailable,
    Unreachable,
)
from ..message import CARDS_MAX, SlackMessage, card_lines, post_body
from .client import read_answer
from .connection import slack_settings

POST_MESSAGE = "chat.postMessage"


@dataclass(frozen=True)
class PostTarget:
    """Where a post goes, read now: the connection's API address
    (`chat.postMessage` there, `url`), with its bot token."""

    api_url: str
    bot_token: str = field(repr=False)

    @property
    def url(self) -> str:
        return f"{self.api_url}/{POST_MESSAGE}"


class PostRefusal(StrEnum):
    """What Slack's refusal of a post means."""

    NOT_IN_CHANNEL = "not_in_channel"  # the app isn't in the channel
    RECIPIENT_GONE = "recipient_gone"  # no such channel or person, archived, or deactivated
    TOKEN_REFUSED = "token_refused"  # the bot token isn't accepted
    SCOPE_MISSING = "scope_missing"  # the app lacks a scope
    RATE_LIMITED = "rate_limited"  # Slack asked to slow down: try again later
    UNAVAILABLE = "unavailable"  # Slack's own trouble: try again later
    NOT_SLACK = "not_slack"  # the answer isn't Slack's API
    REFUSED = "refused"  # any other refusal (its code is on the run)


class SlackPost:
    """Slack's post for one account: where a connection's post goes
    (`target`, the account's Slack connections read through it), and, the
    same for every connection, the most cards a post carries, the body, the
    answer and what a refusal means (class level: a step reads them without
    an account). The one way `watches` posts to Slack."""

    METHOD = "POST"
    MAX_CARDS = CARDS_MAX

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("SlackPost needs an account_id")
        self.account_id = account_id

    def target(self, connection_id: str) -> PostTarget:
        """Where a post through Slack connection `connection_id` goes, read
        now. Raises `SlackConnectionUnavailable` when it isn't one of the
        account's, or can't be used as saved."""
        settings = slack_settings(self.account_id, connection_id)
        return PostTarget(api_url=settings.api_url, bot_token=settings.bot_token)

    def token_refused(self, connection_id: str) -> None:
        """A post's answer said Slack no longer takes the connection's bot
        token: the connection is made due for a check, so what's kept of it
        says so before its next turn."""
        ConnectionService(account_id=self.account_id).reports.due_now(ConnectionKind.SLACK, connection_id)

    @staticmethod
    def headers(target: PostTarget) -> Callable[[bytes], dict[str, str]]:
        """The headers for a post to `target`: its bot token, and JSON."""

        def headers_for(_body: bytes) -> dict[str, str]:
            return {"Authorization": f"Bearer {target.bot_token}", "Content-Type": "application/json; charset=utf-8"}

        return headers_for

    @staticmethod
    def body(message: SlackMessage) -> dict[str, Any]:
        return post_body(message)

    @staticmethod
    def answer(http_status: int, response: httpx.Response | None) -> dict[str, Any]:
        """Slack's answer as a run's result: the status, and Slack's code
        when it refused the post."""
        error = ""
        if response is not None:
            try:
                read_answer(response)
            except (SlackRefused, Unavailable) as exc:
                error = exc.error
            except RateLimited:
                error = RATELIMITED
            except SlackError:
                pass  # no code of Slack's to keep (not its API, or no answer it could give)
        return SlackResult(http_status=http_status, error=error).model_dump(mode="json")

    @staticmethod
    def refused_token(result: dict[str, Any]) -> bool:
        """Whether a post's result (`answer`'s) is Slack refusing the bot token."""
        return SlackResult.model_validate(result).error in TOKEN_REFUSED_ERRORS

    @staticmethod
    def sent_card(body: dict[str, Any], *, key: str) -> dict[str, str] | None:
        """What a sent post's card for item `key` showed (`card_lines`)."""
        return card_lines(body, key=key)

    @staticmethod
    def refusal(response: httpx.Response) -> PostRefusal | None:
        """What Slack's answer refuses, None when it took the post."""
        try:
            read_answer(response)
        except RateLimited:
            return PostRefusal.RATE_LIMITED
        except (Unavailable, Unreachable):
            return PostRefusal.UNAVAILABLE
        except NotSlack:
            return PostRefusal.NOT_SLACK
        except SlackRefused as exc:
            return _refusal_of(exc)
        return None


def _refusal_of(exc: SlackRefused) -> PostRefusal:
    if exc.not_in_channel:
        return PostRefusal.NOT_IN_CHANNEL
    if exc.recipient_gone:
        return PostRefusal.RECIPIENT_GONE
    if exc.token_refused:
        return PostRefusal.TOKEN_REFUSED
    if exc.missing_scope:
        return PostRefusal.SCOPE_MISSING
    return PostRefusal.REFUSED
