"""What a Slack check or channel list says when Slack doesn't give what was
asked (`said`): the words, under the setting they're about. A check's are
the 400 under that setting, where the form is the fix; a channel list's
refusals of the saved token are the coded 409 (`ConnectionNeeded`,
`..operations.channels`), which name no page."""

from __future__ import annotations

from typing import NamedTuple

from openmagpie_schema.slack import SlackSettings

from .exceptions import (
    TOKEN_REVOKED,
    AddressBlocked,
    InvalidAddress,
    NotSlack,
    RateLimited,
    SlackError,
    SlackRefused,
    Unavailable,
    Unreachable,
)

ADDRESS = SlackSettings.ADDRESS_FIELD
(TOKEN,) = SlackSettings.SECRET_FIELDS

TOKEN_REFUSED = (
    "Slack didn't accept this bot token. Copy the Bot User OAuth Token from the app's OAuth & Permissions page again."
)
TOKEN_REVOKED_WORDS = (
    "This bot token no longer works: the app was removed or reinstalled. Copy the app's current Bot User OAuth Token."
)
SCOPES_MISSING = (
    "The Slack app doesn't have {scopes}. Add {them} under OAuth & Permissions (or make the app from "
    "OpenMagpie's manifest), reinstall it, and copy its new bot token."
)
RATE_LIMITED = "Slack asked to slow down. Try again in a minute."
UNAVAILABLE = "Slack can't answer just now. Try again in a few minutes."
NOT_SLACK = "{address} answered, but not as Slack's API. Check the API address."
UNREACHABLE = "Can't reach Slack's API at {address}. Check the API address, and that this server can reach it."
NOT_CALLABLE = "{address} isn't an address this server can call. Check it."
BLOCKED = "This server can't connect to {address}: {reason}."
ANOTHER_WORKSPACE = "This bot token is for another workspace ({workspace}). Add it as a new Slack connection."
OTHER = "Slack refused the bot token ({error}). Copy the app's Bot User OAuth Token again."

# The coded 409's (`ConnectionNeeded`): what's wrong, no page or command.
SAVED_SCOPES_MISSING = "the Slack app doesn't have {scopes}"


class Said(NamedTuple):
    words: str
    field: str
    answered: bool


def said(exc: SlackError, address: str) -> Said:
    """`exc` in words, under its setting, and whether Slack answered."""
    match exc:
        case InvalidAddress():
            return Said(NOT_CALLABLE.format(address=address), ADDRESS, answered=False)
        case AddressBlocked():
            return Said(BLOCKED.format(address=address, reason=exc), ADDRESS, answered=False)
        case Unreachable():
            return Said(UNREACHABLE.format(address=address), ADDRESS, answered=False)
        # Slack's trouble, not the settings': under the address, as not answered.
        case RateLimited():
            return Said(RATE_LIMITED, ADDRESS, answered=False)
        case Unavailable():
            return Said(UNAVAILABLE, ADDRESS, answered=False)
        case NotSlack():
            return Said(NOT_SLACK.format(address=address), ADDRESS, answered=True)
        case SlackRefused() if exc.error == TOKEN_REVOKED:
            return Said(TOKEN_REVOKED_WORDS, TOKEN, answered=True)
        case SlackRefused() if exc.token_refused:
            return Said(TOKEN_REFUSED, TOKEN, answered=True)
        case SlackRefused() if exc.missing_scope:
            return Said(scopes_missing(exc.needed), TOKEN, answered=True)
        case SlackRefused():
            return Said(OTHER.format(error=exc.error), TOKEN, answered=True)
    raise ValueError(f"no words for {type(exc).__name__}")


def named_scopes(scopes: tuple[str, ...]) -> str:
    """The scopes Slack named, or what they are when it named none."""
    return ", ".join(scopes) or "a scope it needs"


def scopes_missing(scopes: tuple[str, ...]) -> str:
    return SCOPES_MISSING.format(scopes=named_scopes(scopes), them="it" if len(scopes) <= 1 else "them")
