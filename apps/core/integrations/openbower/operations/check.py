"""`OpenBowerCheckOperation(settings).run()`: check an OpenBower connection
with one keyed read of the account's signal list
(`OpenBowerClient.check_key`, the cheapest call an API key can make; the
client applies the outbound policy), and say what it answered under the
setting it's about."""

from __future__ import annotations

import time

from integrations.openbower import exceptions
from integrations.openbower.services.client import KeyAnswer, KeyCheck, OpenBowerClient
from openmagpie_schema.connections import ConnectionCheckResponse, OpenBowerSettings

# The settings a refusal is filed under (as a save's 400 names them).
SERVER = OpenBowerSettings.ADDRESS_FIELD
(KEY,) = OpenBowerSettings.SECRET_FIELDS
KEY_REFUSED = "OpenBower didn't accept this key. Check it was copied whole, or create a new one."
NOT_THE_API = "{server} answered, but not as OpenBower's API. Check it's the API's address, not the web app's."
MOVED = "{server} redirects to {address}. Use that address instead."
REDIRECTS = "{server} redirects to {location}, not to OpenBower's API. Check the address."
REDIRECTS_NOWHERE = "{server} answered with a redirect but didn't say where. Check the address."
NO_API = "{server} has no OpenBower API. Check the address."
NOT_CALLABLE = "{server} isn't an address this server can call. Check it."
BLOCKED = "This server can't connect to {server}: {reason}."
OTHER = "OpenBower at {server} answered {status}. Try again in a moment."
UNREACHABLE = (
    "Can't reach OpenBower at {server}. Check the address is how this server reaches it "
    "(in Docker, an OpenBower on this machine is host.docker.internal)."
)


class OpenBowerCheckOperation:
    """`OpenBowerCheckOperation(openbower).run()`: one keyed read of the
    account's signal list, and what it said under the field it's about."""

    def __init__(self, openbower: OpenBowerSettings) -> None:
        self.openbower = openbower

    def run(self) -> ConnectionCheckResponse:
        started = time.monotonic()
        result = self._check()
        return result.model_copy(update={"duration_ms": int((time.monotonic() - started) * 1000)})

    def _check(self) -> ConnectionCheckResponse:
        server = self.openbower.server_url
        try:
            answer = OpenBowerClient(server_url=server, api_key=self.openbower.api_key).check_key()
        except exceptions.InvalidAddress:
            # One the address checks let through but the HTTP client won't
            # call (a row saved before a check got stricter): said, not a 500.
            return _refused(NOT_CALLABLE.format(server=server), SERVER)
        except exceptions.AddressBlocked as exc:
            return _refused(BLOCKED.format(server=server, reason=exc), SERVER)
        except exceptions.Unreachable:
            return _refused(UNREACHABLE.format(server=server), SERVER)
        return _said(server, answer)


def _said(server: str, check: KeyCheck) -> ConnectionCheckResponse:
    """What OpenBower answered, in words, under its field. A 2xx counts only
    as OpenBower's own answer (a list of `items`): anything else that
    answers, a web app or a home page, never tried the key."""
    match check.answer:
        case KeyAnswer.WORKS:
            return ConnectionCheckResponse(ok=True, answered=True)
        case KeyAnswer.NOT_THE_API:
            return _refused(NOT_THE_API.format(server=server), SERVER, answered=True)
        case KeyAnswer.MOVED:
            return _refused(MOVED.format(server=server, address=check.address), SERVER, answered=True)
        case KeyAnswer.REDIRECTS:
            return _refused(REDIRECTS.format(server=server, location=check.location), SERVER, answered=True)
        case KeyAnswer.REDIRECTS_NOWHERE:
            return _refused(REDIRECTS_NOWHERE.format(server=server), SERVER, answered=True)
        case KeyAnswer.KEY_REFUSED:
            return _refused(KEY_REFUSED, KEY, answered=True)
        case KeyAnswer.NO_API:
            return _refused(NO_API.format(server=server), SERVER, answered=True)
        case KeyAnswer.OTHER:
            return _refused(OTHER.format(server=server, status=check.status), SERVER, answered=True)
    raise ValueError(f"no words for the key check's answer {check.answer!r}: add them here")


def _refused(error: str, field: str, *, answered: bool = False) -> ConnectionCheckResponse:
    return ConnectionCheckResponse(ok=False, answered=answered, error=error, field=field)
