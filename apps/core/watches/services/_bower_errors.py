"""Why a bower connect did not complete: what went wrong, in the service's
terms. The HTTP status and body each answers with are the view's
(`watches/views/bower.py`). A connect that needs the account's OpenBower
connection and can't use it stops on the connections app's
`ConnectionNeeded` instead, rendered by `connections.api`."""

from __future__ import annotations


class BowerConnectError(Exception):
    """A connect that did not complete. The message is operator-facing and
    never carries the key or a webhook URL; the status each kind answers is
    the view's (`watches/views/bower.py` `_STATUS`, a 400 when unlisted)."""


class BowerAddressBlocked(BowerConnectError):
    """An address that resolved, at connect time, to one the outbound policy
    blocks (the pinned transport's `SsrfBlocked`)."""


class NoItemFields(BowerConnectError):
    pass


class BowerUnreachable(BowerConnectError):
    """OpenBower did not answer, or answered that it could not now."""


class BowerRefused(BowerConnectError):
    """OpenBower answered the create with a refusal; the message carries its
    detail (a wrong key, a label it refused)."""


class BowerAnsweredOddly(BowerConnectError):
    """OpenBower answered with something it shouldn't have."""


class ActionNotAdded(BowerConnectError):
    """The signal exists in OpenBower but the action could not be added."""
