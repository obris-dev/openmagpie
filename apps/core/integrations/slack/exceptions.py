"""What goes wrong talking to Slack's Web API (`SlackError` and below), for
this package's check and views to say in words (`..words`). Slack answers a
refusal as a 200 with `ok: false` and a code (`error`), so these are read
off the body, not the status. No message carries the bot token."""

from __future__ import annotations


class SlackError(Exception):
    """A call to Slack that didn't give what was asked."""


class AddressBlocked(SlackError):
    """The outbound policy refuses the API address (its message is why)."""


class InvalidAddress(SlackError):
    """An address the policy let through but the HTTP client won't call."""


class Unreachable(SlackError):
    """No answer, or one saying Slack can't answer now (a 5xx: `status`)."""

    def __init__(self, reason: str, *, status: int | None = None) -> None:
        super().__init__(reason)
        self.status = status


class RateLimited(SlackError):
    """Slack asked to slow down (429, or `ratelimited`); `retry_after` in
    seconds when it said."""

    def __init__(self, retry_after: int | None = None) -> None:
        super().__init__("rate limited")
        self.retry_after = retry_after


class Unavailable(SlackError):
    """Slack answered that it can't serve the call now (an outage code,
    `UNAVAILABLE_ERRORS`): its code in `error`. Worth trying again."""

    def __init__(self, error: str) -> None:
        super().__init__(error)
        self.error = error


class NotSlack(SlackError):
    """An answer that isn't Slack's API (not JSON with `ok`), or a status
    Slack's API doesn't answer a method with."""

    def __init__(self, status: int) -> None:
        super().__init__(f"answered {status}, not as Slack's API")
        self.status = status


class SlackRefused(SlackError):
    """Slack's `ok: false`: its code (`error`, bounded) and, for a missing
    scope, the scopes it needed (`needed`)."""

    def __init__(self, error: str, *, needed: tuple[str, ...] = ()) -> None:
        super().__init__(error)
        self.error = error
        self.needed = needed

    @property
    def token_refused(self) -> bool:
        """The token itself isn't accepted (wrong, revoked, the app removed)."""
        return self.error in TOKEN_REFUSED_ERRORS

    @property
    def missing_scope(self) -> bool:
        return self.error == MISSING_SCOPE

    @property
    def not_in_channel(self) -> bool:
        """The app isn't in the channel it was asked about."""
        return self.error in NOT_IN_CHANNEL_ERRORS

    @property
    def recipient_gone(self) -> bool:
        """No such channel or person (deleted, or never in the workspace), an
        archived channel, or a deactivated person."""
        return self.error in RECIPIENT_GONE_ERRORS


# Slack's codes for a token it won't take.
TOKEN_REVOKED = "token_revoked"
TOKEN_REFUSED_ERRORS = frozenset(
    {"invalid_auth", "not_authed", "account_inactive", "token_expired", TOKEN_REVOKED, "not_allowed_token_type"}
)
MISSING_SCOPE = "missing_scope"
# Slack's codes for a channel or person a call can't reach, by what they mean.
NOT_IN_CHANNEL_ERRORS = frozenset({"not_in_channel"})
# `channel_not_found`: a post's (to a person's id too) and
# `conversations.info`'s; `user_not_found`: `users.info`'s; `is_archived`: a
# post's refusal, and `conversations.info`'s `is_archived` flag read as one
# (`ARCHIVED`), as that call answers an archived channel `ok`; `DEACTIVATED`:
# `users.info`'s `deleted` flag read as one, as it answers such a person `ok`,
# and a post's refusal (`user_disabled`).
ARCHIVED = "is_archived"
DEACTIVATED = "user_disabled"
RECIPIENT_GONE_ERRORS = frozenset({"channel_not_found", "user_not_found", ARCHIVED, DEACTIVATED})
RATELIMITED = "ratelimited"
# Slack's codes for its own trouble, not the call's: try again later.
UNAVAILABLE_ERRORS = frozenset({"internal_error", "fatal_error", "service_unavailable", "request_timeout"})
