"""Why a bower connect did not complete: what went wrong, in the service's
terms. The HTTP status and body each answers with are the view's
(`watches/views/bower.py`)."""

from __future__ import annotations

import httpx

from openmagpie_schema.connections import ConnectionProblem, OpenBowerSettings

# Statuses that say OpenBower could not answer now (the ones a delivery
# retries), so trying again later may work and the request is not at fault.
_OUTAGE_4XX = frozenset({httpx.codes.REQUEST_TIMEOUT, httpx.codes.TOO_MANY_REQUESTS})


def is_outage(status: int) -> bool:
    return status >= httpx.codes.INTERNAL_SERVER_ERROR or status in _OUTAGE_4XX


class BowerConnectError(Exception):
    """A connect that did not complete. The message is operator-facing and
    never carries the key or a webhook URL; the status each kind answers is
    the view's (`watches/views/bower.py` `_STATUS`, a 400 when unlisted)."""


class AddressBlocked(BowerConnectError):
    """An address that resolved, at connect time, to one the outbound policy
    blocks (the pinned transport's `SsrfBlocked`)."""


class NoItemFields(BowerConnectError):
    pass


class NotConnected(BowerConnectError):
    """A new signal asked for with no usable OpenBower connection: why
    (`problem`), which connection (`connection_id`, None when there's none)
    and the settings to enter again (`fields`). The message says what's
    wrong; the client says how to fix it, so it names no command and no page."""

    def __init__(
        self,
        detail: str,
        *,
        problem: ConnectionProblem,
        connection_id: str | None = None,
        fields: tuple[str, ...] = (),
    ) -> None:
        super().__init__(detail)
        self.problem = problem
        self.connection_id = connection_id
        self.fields = fields or OPENBOWER_FIELDS


# Every OpenBower setting: what a missing connection, or one to enter again
# whole, asks for.
OPENBOWER_FIELDS = (OpenBowerSettings.ADDRESS_FIELD, *OpenBowerSettings.SECRET_FIELDS)


class BowerUnreachable(BowerConnectError):
    """OpenBower did not answer, or answered that it could not now."""


class BowerRefused(BowerConnectError):
    """OpenBower answered the create with a refusal; the message carries its
    detail (a wrong key, a label it refused)."""


class BowerAnsweredOddly(BowerConnectError):
    """OpenBower answered with something it shouldn't have."""


class ActionNotAdded(BowerConnectError):
    """The signal exists in OpenBower but the action could not be added."""
