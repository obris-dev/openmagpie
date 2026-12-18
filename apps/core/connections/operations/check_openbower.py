"""`OpenBowerCheckOperation(settings).run()`: check an OpenBower connection by reading one row of the account's signal list
with the key (`GET /v1/sheets?kind=log&limit=1`), the cheapest call an
OpenBower API key can make (it has no "who am I"), through
`common.safe_http`'s guarded request, as the bower connect's calls: the
WEBHOOK_* policy first, the pinned transport, redirects never followed (one
is said, `_redirect_said`). Its timeout is short: it runs on every save."""

from __future__ import annotations

import logging
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from common.safe_http import SsrfBlocked, guarded_request, outbound_block_reason
from openmagpie_schema.connections import ConnectionCheckResponse, OpenBowerSettings

logger = logging.getLogger("connections")

CHECK_ROUTE = "/v1/sheets"
CHECK_PATH = f"{CHECK_ROUTE}?kind=log&limit=1"
CHECK_TIMEOUT_SECONDS = 5
# The settings a refusal is filed under (as a save's 400 names them).
SERVER = OpenBowerSettings.ADDRESS_FIELD
(KEY,) = OpenBowerSettings.SECRET_FIELDS
KEY_REFUSED = "OpenBower didn't accept this key. Check it was copied whole, or create a new one."
NOT_THE_API = "{server} answered, but not as OpenBower's API. Check it's the API's address, not the web app's."
MOVED = "{server} redirects to {address}. Use that address instead."
REDIRECTS = "{server} redirects to {location}, not to OpenBower's API. Check the address."
REDIRECTS_NOWHERE = "{server} answered with a redirect but didn't say where. Check the address."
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
        url = server + CHECK_PATH
        if blocked := outbound_block_reason(url):
            return _refused(f"This server can't connect to {server}: {blocked}.", SERVER)
        try:
            response = guarded_request(
                "GET", url, timeout=CHECK_TIMEOUT_SECONDS, headers={"Authorization": f"Bearer {self.openbower.api_key}"}
            )
        except httpx.InvalidURL:
            # One the address checks let through but the HTTP client won't
            # call (a row saved before a check got stricter): said, not a 500.
            return _refused(f"{server} isn't an address this server can call. Check it.", SERVER)
        except SsrfBlocked:
            return _refused(f"This server can't connect to {server}: it resolves to a blocked address.", SERVER)
        except httpx.HTTPError as exc:
            logger.info("openbower check: %s at %s", type(exc).__name__, server)
            return _refused(UNREACHABLE.format(server=server), SERVER)
        return self._answer(response)

    def _answer(self, response: httpx.Response) -> ConnectionCheckResponse:
        """What OpenBower said, in words, under its field. A 2xx counts only
        as OpenBower's own answer (a list of `items`): anything else that
        answers, a web app or a home page, never tried the key."""
        server = self.openbower.server_url
        status = response.status_code
        if httpx.codes.is_success(status):
            if _is_signal_list(response):
                return ConnectionCheckResponse(ok=True)
            return _refused(NOT_THE_API.format(server=server), SERVER)
        if httpx.codes.is_redirect(status):
            return _refused(_redirect_said(server, response.headers.get("location", "")), SERVER)
        if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            return _refused(KEY_REFUSED, KEY)
        if status == httpx.codes.NOT_FOUND:
            return _refused(f"{server} has no OpenBower API. Check the address.", SERVER)
        return _refused(f"OpenBower at {server} answered {status}. Try again in a moment.", SERVER)


def _redirect_said(server: str, location: str) -> str:
    """Where a redirect points, never followed: the key stays with the
    address that was checked. One that keeps the API's route (http to https,
    a www host) names the address to use instead; one that doesn't (a web
    app's login page) says it isn't the API."""
    if not location:
        return REDIRECTS_NOWHERE.format(server=server)
    target = urlsplit(urljoin(server + CHECK_PATH, location))
    if target.path.endswith(CHECK_ROUTE):
        address = urlunsplit((target.scheme, target.netloc, target.path.removesuffix(CHECK_ROUTE), "", ""))
        return MOVED.format(server=server, address=address)
    return REDIRECTS.format(server=server, location=urlunsplit(target))


def _is_signal_list(response: httpx.Response) -> bool:
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and isinstance(body.get("items"), list)


def _refused(error: str, field: str) -> ConnectionCheckResponse:
    return ConnectionCheckResponse(ok=False, error=error, field=field)
