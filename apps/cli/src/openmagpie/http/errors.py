"""The API's errors as the CLI raises them, and the response handling that
turns a non-2xx into one."""

from __future__ import annotations

import json
from typing import Any

import httpx


class ApiError(Exception):
    """HTTP error from the API.

    `status` is the response code; `body` is the parsed response payload
    kept as an attribute for callers that want to introspect.

    `body` is intentionally OMITTED from str(). Response bodies can
    contain tokens (the refresh-rotation path echoes them on success,
    and a misbehaving server might echo them on failure too); bare
    tracebacks / log lines would leak them. Callers that want body info
    access `e.body` explicitly and own the decision to print or redact.
    """

    def __init__(self, status: int, body: Any):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}")


class AuthError(ApiError):
    """401 or refresh failure. The user needs to log in again."""


def _safe_json(resp: httpx.Response) -> Any:
    """Used to format error payloads ; some servers return text/plain
    on errors. Narrow to the json-decode paths so unrelated bugs (e.g.
    a programming error in `resp`) propagate instead of being papered
    over with the raw response text."""
    try:
        return resp.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return resp.text


def _handle(resp: httpx.Response) -> Any:
    if 200 <= resp.status_code < 300:
        if resp.headers.get("content-type", "").startswith("application/json"):
            return resp.json()
        return resp.text
    if resp.status_code == 401:
        raise AuthError(resp.status_code, _safe_json(resp))
    raise ApiError(resp.status_code, _safe_json(resp))
