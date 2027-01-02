"""Every call OpenMagpie makes to Slack's Web API, in one place
(`SlackClient`): the methods, what each sends, the shape of each answer, and
what each refusal means (`..exceptions`). A post isn't one of
them: it's a step's delivery (`.post`, sent by `watches.actions._http_delivery`
and logged as one), read with `read_answer` here. Each goes out under the Slack
outbound policy (checked first, no DNS lookup; where a name resolves is
checked at connect time) through `common.safe_http.guarded_request`
(pinned, redirects never followed, a bounded answer)."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

import httpx
from pydantic import BaseModel, ValidationError

from common.safe_http import SsrfBlocked, guarded_request, outbound_block_reason
from integrations.outbound import policy_of
from openmagpie_schema.connections import CONNECTION_NAME_MAX, ConnectionKind
from openmagpie_schema.slack import (
    SLACK_CHANNEL_NAME_MAX,
    SLACK_USER_NAME_MAX,
    SlackChannel,
    SlackChannelListResponse,
    SlackUser,
    SlackUserListResponse,
    is_user_id,
)
from openmagpie_schema.watch_actions.slack import SLACK_REFUSAL_MAX_LENGTH

from ..exceptions import (
    ARCHIVED,
    DEACTIVATED,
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
USERS_LIST = "users.list"
USERS_INFO = "users.info"
# The check runs on every connection save: short.
CHECK_TIMEOUT_SECONDS = 5
# A list (the channels, the users) is read while a person waits on a step's
# picker (the web gives up at 10s): all of it within LIST_BUDGET_SECONDS. A page can take up
# to three times its timeout (`guarded_request`: twice it in all, and a read
# stalled at the end), so each page's timeout is a third of what's left, at
# most LIST_TIMEOUT_SECONDS; with less than LIST_PAGE_MIN_SECONDS left, what
# was read is answered as incomplete.
LIST_BUDGET_SECONDS = 8
LIST_TIMEOUT_SECONDS = 2
LIST_PAGE_MIN_SECONDS = 1.5
CHANNELS_PAGE = 200
CHANNELS_MAX = 1000
USERS_PAGE = 200
USERS_MAX = 2000
# Slackbot: in every workspace's users, but not a bot by its flag.
SLACKBOT_ID = "USLACKBOT"
# What `conversations.list` is asked for: the public channels and the
# private ones the bot is in, not archived, a page at a time.
LIST_PARAMS: dict[str, Any] = {
    "types": "public_channel,private_channel",
    "exclude_archived": "true",
    "limit": CHANNELS_PAGE,
}
# What `users.list` is asked for: a page at a time.
USERS_PARAMS: dict[str, Any] = {"limit": USERS_PAGE}
# The scopes a token has, on every Web API answer; and the ones a Slack
# connection needs: post where the bot is invited or to a user, and list
# the public channels, the private ones it's in, and the workspace's users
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
        channels, complete = self._listed(
            CONVERSATIONS_LIST, LIST_PARAMS, key="channels", read=_channel_in, most=CHANNELS_MAX
        )
        return SlackChannelListResponse(items=channels, complete=complete)

    def users(self) -> SlackUserListResponse:
        """The workspace's users: not deactivated ones, not bots (nor
        Slackbot), by the name people see them by; and whether that's all of
        them, as `channels`. Raises when the first page fails."""
        users, complete = self._listed(USERS_LIST, USERS_PARAMS, key="members", read=_user_in, most=USERS_MAX)
        return SlackUserListResponse(items=users, complete=complete)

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

    def user_name(self, user_id: str, *, timeout: float) -> str:
        """User `user_id`'s name as people see it now (`_user_in`), or ""
        when Slack's answer names none. Raises the error Slack's answer is
        (`user_not_found`), and a deactivated user, whom Slack answers
        `ok`, as `SlackRefused` `DEACTIVATED`."""
        body, _ = self._call(USERS_INFO, params={"user": user_id}, timeout=timeout)
        user = body.get("user")
        if isinstance(user, dict) and user.get("deleted") is True:
            raise SlackRefused(DEACTIVATED)
        found = _user_in(user)
        return found.name if found is not None else ""

    def _listed[Listed: (SlackChannel, SlackUser)](
        self,
        method: str,
        base: dict[str, Any],
        *,
        key: str,
        read: Callable[[object], Listed | None],
        most: int,
    ) -> tuple[list[Listed], bool]:
        """A paged list method's entries (`read`: each as kept, or None to
        leave it out), at most `most`, by name; and whether that's all of
        them (false: `most` reached, the budget spent, or a later page that
        failed: what was read is still answered). Raises when the first page
        fails."""
        deadline = time.monotonic() + LIST_BUDGET_SECONDS
        found: list[Listed] = []
        cursor = ""
        while True:
            left = deadline - time.monotonic()
            if cursor and left < LIST_PAGE_MIN_SECONDS:
                return _by_name(found, most), False
            params = {**base}
            if cursor:
                params["cursor"] = cursor
            try:
                body, _ = self._call(method, params=params, timeout=min(LIST_TIMEOUT_SECONDS, left / 3))
            except (Unreachable, RateLimited, Unavailable):
                if not cursor:
                    raise
                return _by_name(found, most), False
            found.extend(entry for entry in map(read, body.get(key) or []) if entry is not None)
            cursor = str((body.get("response_metadata") or {}).get("next_cursor") or "")
            if not cursor or len(found) >= most:
                return _by_name(found, most), not cursor and len(found) <= most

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


def _by_name[Listed: (SlackChannel, SlackUser)](entries: list[Listed], most: int) -> list[Listed]:
    """At most `most`, by name, case aside (a user's name has capitals)."""
    return sorted(entries, key=lambda entry: entry.name.casefold())[:most]


def _channel_in(entry: object) -> SlackChannel | None:
    """A listed channel, kept only when it reads as one (an entry that
    doesn't is left out, not a failed list)."""
    try:
        return SlackChannel.model_validate(entry)
    except ValidationError:
        return None


def _user_in(entry: object) -> SlackUser | None:
    """A listed user, kept only when it's one a step can post to: not
    deactivated, not a bot (nor Slackbot), with an id the step takes
    (`is_user_id`); an entry that doesn't read as one is left out, not a
    failed list. The name people see them by is their display name, else
    their full name, else their handle."""
    if not isinstance(entry, dict):
        return None
    user = cast("dict[str, Any]", entry)
    user_id = str(user.get("id") or "")
    if user.get("deleted") is True or user.get("is_bot") is True or user_id == SLACKBOT_ID:
        return None
    if not is_user_id(user_id):
        return None
    profile: dict[str, Any] = user["profile"] if isinstance(user.get("profile"), dict) else {}
    handle = _name(user.get("name"), most=SLACK_USER_NAME_MAX)
    real_name = _name(profile.get("real_name") or user.get("real_name"), most=SLACK_USER_NAME_MAX)
    display = _name(profile.get("display_name"), most=SLACK_USER_NAME_MAX)
    try:
        return SlackUser(id=user_id, name=display or real_name or handle, real_name=real_name, handle=handle)
    except ValidationError:
        return None
