"""Every call OpenMagpie makes to OpenBower's API, in one place
(`OpenBowerClient`): its routes, what each request sends, the shape of each
answer, and what each status means. Callers turn the named errors into
their own refusals (the connection check into words under a setting, a
bower connect into its 400 / 409 / 502); none of them sees a route.

Every call is checked against the WEBHOOK_* outbound policy before it goes
(scheme and an IP literal, no DNS lookup: where a name resolves is checked
at connect time, by the pinned transport) and goes through
`common.safe_http.guarded_request` (pinned, redirects never followed, a
bounded answer). Pushing rows to a signal is a step's delivery
(`watches/actions/bower.py`), not an API call, so it isn't here.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from django.conf import settings
from pydantic import BaseModel, ValidationError

from common.safe_http import RETRY_LATER_4XX, SsrfBlocked, guarded_request, outbound_block_reason
from openmagpie_schema.watch_actions import BOWER_URL_GONE_STATUSES

logger = logging.getLogger("integrations.openbower")

SIGNALS_PATH = "/v1/signals"
# The cheapest keyed read (an API key has no "who am I"): one row of the
# account's signal list.
CHECK_ROUTE = "/v1/sheets"
CHECK_PATH = f"{CHECK_ROUTE}?kind=log&limit=1"
# The key check runs on every connection save: short.
CHECK_TIMEOUT_SECONDS = 5
CUSTOM_SIGNAL_TYPE = "custom"
# The most of OpenBower's own refusal relayed to a caller.
RELAYED_DETAIL_MAX_LENGTH = 300
# A signal's webhook URL path: /v1/signals/<id>/ingest/<token>.
_WEBHOOK_PATH = re.compile(r"/v1/signals/(?P<signal_id>[^/]+)/ingest/[^/]+/?$")


def _is_outage(status: int) -> bool:
    """OpenBower can't answer now (a 5xx, or a 4xx a delivery would retry)."""
    return status >= httpx.codes.INTERNAL_SERVER_ERROR or status in RETRY_LATER_4XX


class OpenBowerError(Exception):
    """A call to OpenBower that didn't give what was asked. Its message never
    carries a key or a webhook URL."""


class AddressBlocked(OpenBowerError):
    """The outbound policy refuses the address: its scheme or IP literal, or
    where it resolved at connect time (the pinned transport's `SsrfBlocked`).
    Its message is the reason, in words."""


class InvalidAddress(OpenBowerError):
    """An address the policy let through but the HTTP client won't call (a
    row saved before a check got stricter). Its message never carries the
    address (a webhook URL's path holds its token)."""


class Unreachable(OpenBowerError):
    """No answer (`status` None: the transport's error is `reason`), or one
    saying OpenBower can't answer now (`status`, an outage)."""

    def __init__(self, reason: str, *, status: int | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status = status


class KeyRefused(OpenBowerError):
    """OpenBower didn't accept the API key (401 / 403)."""


class Refused(OpenBowerError):
    """OpenBower refused the request: its `status` and its own words
    (`detail`, bounded). `gone` when a webhook URL no longer works (a
    rotated or deleted signal's)."""

    def __init__(self, status: int, detail: str, *, gone: bool = False) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail
        self.gone = gone


class AnsweredOddly(OpenBowerError):
    """A success whose body isn't what the route answers."""


class SignalColumn(BaseModel):
    key: str
    label: str
    type: str


class CreatedSheet(BaseModel):
    id: str
    label: str
    columns: list[SignalColumn]


class CreatedSignal(BaseModel):
    """The part of OpenBower's create answer OpenMagpie reads."""

    sheet: CreatedSheet
    webhook_url: str


class _SignalSchema(BaseModel):
    """The part of a signal's push schema OpenMagpie reads."""

    columns: list[SignalColumn]


class KeyAnswer(StrEnum):
    """What the key check's read said."""

    WORKS = "works"
    NOT_THE_API = "not_the_api"  # a 2xx that isn't OpenBower's list
    MOVED = "moved"  # a redirect keeping the API's route: `address`
    REDIRECTS = "redirects"  # a redirect elsewhere: `location`
    REDIRECTS_NOWHERE = "redirects_nowhere"
    KEY_REFUSED = "key_refused"
    NO_API = "no_api"  # 404
    OTHER = "other"  # any other status: `status`


@dataclass(frozen=True)
class KeyCheck:
    answer: KeyAnswer
    status: int
    address: str = ""
    location: str = ""


class OpenBowerClient:
    """Calls to one OpenBower server with an API key made in it. The calls
    a signal's webhook URL makes alone (it's its own credential) are
    `Global`'s."""

    class Global:
        """Calls that need no account's key."""

        @staticmethod
        def signal_id_of(webhook_url: str) -> str | None:
            """The signal id in a webhook URL's path, or None when the path
            isn't a signal's webhook URL."""
            found = _WEBHOOK_PATH.search(urlsplit(webhook_url).path)
            return found.group("signal_id") if found else None

        @staticmethod
        def read_columns(webhook_url: str) -> list[SignalColumn]:
            """A signal's pushable columns, from a GET on its webhook URL (the
            token in its path the only credential). Raises `AddressBlocked`,
            `InvalidAddress`, `Unreachable`, `Refused` (`gone` for a URL that
            no longer works) or `AnsweredOddly`."""
            try:
                response = _get(webhook_url)
            except httpx.HTTPError as exc:
                logger.warning("openbower: signal read failed %s", type(exc).__name__)
                raise Unreachable(type(exc).__name__) from exc
            status = response.status_code
            if _is_outage(status):
                raise Unreachable(f"answered {status}", status=status)
            if status != httpx.codes.OK:
                raise Refused(status, _detail(response), gone=status in BOWER_URL_GONE_STATUSES)
            try:
                return _SignalSchema.model_validate(response.json()).columns
            except (ValueError, ValidationError) as exc:
                raise AnsweredOddly("the webhook URL's answer was not a signal's columns") from exc

    def __init__(self, *, server_url: str, api_key: str) -> None:
        self.server_url = server_url
        self.api_key = api_key

    def check_key(self) -> KeyCheck:
        """One keyed read of the account's signal list. Raises
        `AddressBlocked`, `InvalidAddress` or `Unreachable` when there's no
        answer; otherwise says what the answer was."""
        try:
            response = _get(self.server_url + CHECK_PATH, timeout=CHECK_TIMEOUT_SECONDS, headers=self._bearer())
        except httpx.HTTPError as exc:
            logger.info("openbower check: %s at %s", type(exc).__name__, self.server_url)
            raise Unreachable(type(exc).__name__) from exc
        status = response.status_code
        if httpx.codes.is_success(status):
            answer = KeyAnswer.WORKS if _is_signal_list(response) else KeyAnswer.NOT_THE_API
            return KeyCheck(answer, status)
        if httpx.codes.is_redirect(status):
            return _redirect(self.server_url, response.headers.get("location", ""), status)
        if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            return KeyCheck(KeyAnswer.KEY_REFUSED, status)
        if status == httpx.codes.NOT_FOUND:
            return KeyCheck(KeyAnswer.NO_API, status)
        return KeyCheck(KeyAnswer.OTHER, status)

    def create_signal(self, *, label: str, columns: list[tuple[str, str]]) -> CreatedSignal:
        """A new custom signal with these `(label, type)` columns. Raises
        `AddressBlocked`, `InvalidAddress`, `Unreachable`, `KeyRefused`,
        `Refused` or `AnsweredOddly`."""
        body = {
            "type": CUSTOM_SIGNAL_TYPE,
            "label": label,
            "columns": [{"label": column_label, "type": column_type} for column_label, column_type in columns],
        }
        try:
            response = _post(self.server_url + SIGNALS_PATH, json=body, headers=self._bearer())
        except httpx.HTTPError as exc:
            logger.warning("openbower: create failed %s", type(exc).__name__)
            raise Unreachable(type(exc).__name__) from exc
        status = response.status_code
        if _is_outage(status):
            raise Unreachable(f"answered {status}", status=status)
        if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            raise KeyRefused(str(status))
        if status != httpx.codes.CREATED:
            raise Refused(status, _detail(response))
        try:
            return CreatedSignal.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise AnsweredOddly("the create's answer was not a signal") from exc

    def _bearer(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}


def _get(url: str, *, timeout: float | None = None, **kwargs: Any) -> httpx.Response:
    return _send("GET", url, timeout=timeout, **kwargs)


def _post(url: str, *, timeout: float | None = None, **kwargs: Any) -> httpx.Response:
    return _send("POST", url, timeout=timeout, **kwargs)


def _send(method: str, url: str, *, timeout: float | None, **kwargs: Any) -> httpx.Response:
    """The one way a call goes out: the outbound policy first (no DNS
    lookup), then the guarded request."""
    if reason := outbound_block_reason(url, resolve_dns=False):
        raise AddressBlocked(reason)
    try:
        return guarded_request(method, url, timeout=timeout or settings.WEBHOOK_TIMEOUT_SECONDS, **kwargs)
    except SsrfBlocked as exc:
        raise AddressBlocked("it resolves to a blocked address") from exc
    except httpx.InvalidURL as exc:
        raise InvalidAddress("this server can't call that address") from exc


def _redirect(server_url: str, location: str, status: int) -> KeyCheck:
    """A redirect, never followed (the key stays with the address checked):
    one keeping the API's route names the address to use instead."""
    if not location:
        return KeyCheck(KeyAnswer.REDIRECTS_NOWHERE, status)
    target = urlsplit(urljoin(server_url + CHECK_PATH, location))
    if target.path.endswith(CHECK_ROUTE):
        address = urlunsplit((target.scheme, target.netloc, target.path.removesuffix(CHECK_ROUTE), "", ""))
        return KeyCheck(KeyAnswer.MOVED, status, address=address)
    return KeyCheck(KeyAnswer.REDIRECTS, status, location=urlunsplit(target))


def _is_signal_list(response: httpx.Response) -> bool:
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and isinstance(body.get("items"), list)


def _detail(response: httpx.Response) -> str:
    """OpenBower's own words for a refusal: its `detail` or `error` string,
    bounded. Nothing else of the body is relayed, so an answer never echoes
    what an address that isn't OpenBower sent back."""
    try:
        body = response.json()
    except ValueError:
        return response.reason_phrase
    detail = body.get("detail") or body.get("error") if isinstance(body, dict) else None
    if isinstance(detail, str) and detail:
        return detail[:RELAYED_DETAIL_MAX_LENGTH]
    return response.reason_phrase
