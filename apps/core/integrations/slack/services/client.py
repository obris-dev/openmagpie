"""Every call OpenMagpie makes to Slack's Web API, in one place
(`SlackClient`): the methods, what each sends, the shape of each answer, and
what each refusal means (`..exceptions`). A post to a channel isn't one of
them: it's a step's delivery (`.post`, sent by `watches.actions._http_delivery`
and logged as one), read with `read_answer` here. Each goes out under the Slack
outbound policy (checked first, no DNS lookup; where a name resolves is
checked at connect time) through `common.safe_http.guarded_request`
(pinned, redirects never followed, a bounded answer)."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from common.safe_http import SsrfBlocked, guarded_request, outbound_block_reason
from integrations.outbound import policy_of
from openmagpie_schema.connections import CONNECTION_NAME_MAX, ConnectionKind
from openmagpie_schema.slack import SLACK_CHANNEL_NAME_MAX, SlackChannel, SlackChannelListResponse
from openmagpie_schema.watch_actions.slack import SLACK_REFUSAL_MAX_LENGTH

from ..exceptions import (
    ARCHIVED,
    RATELIMITED,
    UNAVAILABLE_ERRORS,
    AddressBlocked,
    InvalidAddress,
    NotSlack,
    RateLimited,
    SlackRefused,
    Unavailable,
    Unreachable,
)

logger = logging.getLogger("integrations.slack")

AUTH_TEST = "auth.test"
CONVERSATIONS_LIST = "conversations.list"
CONVERSATIONS_INFO = "conversations.info"
# The check runs on every connection save: short.
CHECK_TIMEOUT_SECONDS = 5
# The channel list is read while a person waits on a step's picker (the web
# gives up at 10s): all of it within LIST_BUDGET_SECONDS. A page can take up
# to three times its timeout (`guarded_request`: twice it in all, and a read
# stalled at the end), so each page's timeout is a third of what's left, at
# most LIST_TIMEOUT_SECONDS; with less than LIST_PAGE_MIN_SECONDS left, what
# was read is answered as incomplete.
LIST_BUDGET_SECONDS = 8
LIST_TIMEOUT_SECONDS = 2
LIST_PAGE_MIN_SECONDS = 1.5
CHANNELS_PAGE = 200
CHANNELS_MAX = 1000
# What `conversations.list` is asked for: the public channels and the
# private ones the bot is in, not archived, a page at a time.
LIST_PARAMS: dict[str, Any] = {
    "types": "public_channel,private_channel",
    "exclude_archived": "true",
    "limit": CHANNELS_PAGE,
}
# The scopes a token has, on every Web API answer; and the ones a Slack
# connection needs: post where the bot is invited or to a person, and list
# the public channels, the private ones it's in, and the workspace's people
# (the manifest's, all of them).
SCOPES_HEADER = "x-oauth-scopes"
NEEDED_SCOPES = ("chat:write", "channels:read", "groups:read", "users:read")
# What's kept of what Slack (or whatever answers at the API address) says:
# a code or an id of Slack's shape, a few scopes, a name this long.
_CODE = re.compile(rf"[A-Za-z0-9_]{{1,{SLACK_REFUSAL_MAX_LENGTH}}}")
_SCOPE = re.compile(r"[a-z0-9_.:]{1,64}")
SCOPES_RELAYED_MAX = 10
NAME_MAX = CONNECTION_NAME_MAX
UNKNOWN_ERROR = "unknown_error"
_POLICY = policy_of(ConnectionKind.SLACK)


@dataclass(frozen=True)
class Workspace:
    """What `auth.test` said: the workspace's name and id, the bot's name,
    and the needed scopes the token lacks (none when Slack didn't list its
    scopes)."""

    team: str
    team_id: str
    bot: str
    missing_scopes: tuple[str, ...] = ()


class _AuthTest(BaseModel):
    """What `auth.test` answers that's read: the workspace's name and id,
    and the bot's name."""

    team: str = ""
    team_id: str = ""
    user: str = ""


class SlackClient:
    """Calls to one Slack workspace's API with its bot token."""

    def __init__(self, *, api_url: str, bot_token: str) -> None:
        self.api_url = api_url
        self.bot_token = bot_token

    def auth_test(self) -> Workspace:
        """Who the token is: raises an `..exceptions.SlackError` when Slack
        doesn't say."""
        body, headers = self._call(AUTH_TEST, timeout=CHECK_TIMEOUT_SECONDS)
        try:
            said = _AuthTest.model_validate(body)
        except ValidationError:
            raise NotSlack(httpx.codes.OK) from None
        granted = headers.get(SCOPES_HEADER)
        return Workspace(
            team=_name(said.team),
            team_id=said.team_id if _CODE.fullmatch(said.team_id) else "",
            bot=_name(said.user),
            missing_scopes=() if granted is None else _missing(granted),
        )

    def channels(self) -> SlackChannelListResponse:
        """The channels the bot can see (public ones, and private ones it's
        in), not archived, by name; and whether that's all of them (false:
        `CHANNELS_MAX` reached, the budget spent, or a later page that
        failed: what was read is still answered, `complete` false). Raises
        when the first page fails."""
        deadline = time.monotonic() + LIST_BUDGET_SECONDS
        channels: list[SlackChannel] = []
        cursor = ""
        while True:
            left = deadline - time.monotonic()
            if cursor and left < LIST_PAGE_MIN_SECONDS:
                return _listed(channels, complete=False)
            params = {**LIST_PARAMS}
            if cursor:
                params["cursor"] = cursor
            try:
                body, _ = self._call(CONVERSATIONS_LIST, params=params, timeout=min(LIST_TIMEOUT_SECONDS, left / 3))
            except (Unreachable, RateLimited, Unavailable):
                if not cursor:
                    raise
                return _listed(channels, complete=False)
            channels.extend(_channels_in(body))
            cursor = str((body.get("response_metadata") or {}).get("next_cursor") or "")
            if not cursor or len(channels) >= CHANNELS_MAX:
                return _listed(channels, complete=not cursor and len(channels) <= CHANNELS_MAX)

    def channel_name(self, channel_id: str, *, timeout: float) -> str:
        """Channel `channel_id`'s name as Slack gives it now, or "" when its
        answer names none. Raises the error Slack's answer is (a channel it
        can't see: `SlackRefused`, `channel_not_found`), and an archived
        channel, which Slack answers `ok`, as `SlackRefused` `is_archived`."""
        body, _ = self._call(CONVERSATIONS_INFO, params={"channel": channel_id}, timeout=timeout)
        channel = body.get("channel")
        if isinstance(channel, dict) and channel.get("is_archived") is True:
            raise SlackRefused(ARCHIVED)
        return _name(channel.get("name"), most=SLACK_CHANNEL_NAME_MAX) if isinstance(channel, dict) else ""

    def _call(
        self, method: str, *, timeout: float, params: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any], httpx.Headers]:
        """One Web API method: Slack's answer when `ok`, else the error it is."""
        url = f"{self.api_url}/{method}"
        if reason := outbound_block_reason(url, resolve_dns=False, policy=_POLICY):
            raise AddressBlocked(reason)
        try:
            response = guarded_request(
                "GET",
                url,
                params=params,
                headers={"Authorization": f"Bearer {self.bot_token}"},
                timeout=timeout,
                policy=_POLICY,
            )
        except SsrfBlocked as exc:
            raise AddressBlocked("it resolves to a blocked address") from exc
        except httpx.InvalidURL as exc:
            raise InvalidAddress("this server can't call that address") from exc
        except httpx.HTTPError as exc:
            logger.info("slack %s: %s at %s", method, type(exc).__name__, self.api_url)
            raise Unreachable(type(exc).__name__) from exc
        return read_answer(response), response.headers


def read_answer(response: httpx.Response) -> dict[str, Any]:
    """A Web API method's answer: its body when `ok`, else the
    `..exceptions.SlackError` it is (Slack refuses with a 200 and `ok:
    false`, so a 2xx alone isn't a success). Reads nothing but `response`."""
    status = response.status_code
    if status == httpx.codes.TOO_MANY_REQUESTS:
        raise RateLimited(_retry_after(response))
    if status >= httpx.codes.INTERNAL_SERVER_ERROR:
        raise Unreachable(f"answered {status}", status=status)
    if status != httpx.codes.OK:
        raise NotSlack(status)
    try:
        body = response.json()
    except ValueError:
        raise NotSlack(status) from None
    if not isinstance(body, dict) or not isinstance(body.get("ok"), bool):
        raise NotSlack(status)
    if body["ok"]:
        return body
    error = _code(body.get("error"))
    if error == RATELIMITED:
        raise RateLimited(_retry_after(response))
    if error in UNAVAILABLE_ERRORS:
        raise Unavailable(error)
    raise SlackRefused(error, needed=_scopes(body.get("needed")))


def _code(value: object) -> str:
    """Slack's error code as relayed: one of its own shape, else `unknown_error`."""
    code = str(value or "")
    return code if _CODE.fullmatch(code) else UNKNOWN_ERROR


def _scopes(value: object) -> tuple[str, ...]:
    """The scopes Slack said it needs: those of a scope's shape, a few."""
    scopes = (scope.strip() for scope in str(value or "").split(","))
    return tuple(scope for scope in scopes if _SCOPE.fullmatch(scope))[:SCOPES_RELAYED_MAX]


def _name(value: object, *, most: int = NAME_MAX) -> str:
    """A name Slack gave (a workspace's, a channel's), as it can be kept: no control
    characters, trimmed, bounded (a connection's name by default)."""
    text = "".join(char for char in str(value or "") if char.isprintable())
    return text.strip()[:most]


def _missing(granted: str) -> tuple[str, ...]:
    have = {scope.strip() for scope in granted.split(",")}
    return tuple(scope for scope in NEEDED_SCOPES if scope not in have)


def _retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("retry-after", "")
    return int(value) if value.isdigit() else None


def _listed(channels: list[SlackChannel], *, complete: bool) -> SlackChannelListResponse:
    """At most `CHANNELS_MAX`, by name."""
    by_name = sorted(channels, key=lambda channel: channel.name)[:CHANNELS_MAX]
    return SlackChannelListResponse(items=by_name, complete=complete)


def _channels_in(body: dict[str, Any]) -> list[SlackChannel]:
    """The channels in one page, each kept only when it reads as one (an
    entry that doesn't is left out, not a failed list)."""
    found = []
    for entry in body.get("channels") or []:
        try:
            found.append(SlackChannel.model_validate(entry))
        except ValidationError:
            continue
    return found
