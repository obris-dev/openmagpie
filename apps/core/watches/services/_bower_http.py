"""The outbound calls a bower connect makes to OpenBower (the schema read on a
webhook URL, the create on the connection's API address), both to an
operator-given URL and both synchronous on the request, through
`common.safe_http`'s guarded request (the WEBHOOK_* policy, the pinned
transport, no redirects), as the connection check's (`connections.operations`).
A refused address is a `BowerConnectError` naming the field.
"""

from __future__ import annotations

from typing import Any

import httpx
from django.conf import settings

from common.safe_http import SsrfBlocked, guarded_request, outbound_block_reason

from ._bower_errors import AddressBlocked, BowerConnectError


def address_block_reason(url: str) -> str | None:
    """Why the WEBHOOK_* policy refuses a saved address now (its scheme, an
    IP literal), or None. No DNS lookup: a host that doesn't resolve this
    moment is unreachable, not refused, and where a name resolves is checked
    at connect time (the pinned transport, `SsrfBlocked`)."""
    return outbound_block_reason(url, resolve_dns=False)


def check(url: str, *, field: str) -> None:
    if reason := outbound_block_reason(url):
        raise BowerConnectError(f"{field} rejected: {reason}")


def get(url: str, *, field: str, **kwargs: Any) -> httpx.Response:
    return _send("GET", url, field=field, **kwargs)


def post(url: str, *, field: str, **kwargs: Any) -> httpx.Response:
    return _send("POST", url, field=field, **kwargs)


def _send(method: str, url: str, *, field: str, **kwargs: Any) -> httpx.Response:
    try:
        return guarded_request(method, url, timeout=settings.WEBHOOK_TIMEOUT_SECONDS, **kwargs)
    except SsrfBlocked as exc:
        raise AddressBlocked(f"{field} rejected: it resolves to a blocked address") from exc
