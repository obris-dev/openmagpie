"""One HTTP delivery attempt for the URL-bound delivery kinds (webhook, bower, slack)
and every Send a test (`watches.operations.send_test`): the
send-time SSRF re-check, the call, and the status classification. Each
caller builds its own body and result; how a response maps to a run state is
the same for every destination.
  - 2xx                                  -> SUCCEEDED, unless the caller
    reads a refusal in its answer (`answer_refusal`: Slack's `ok: false`),
    which picks the state and says why
  - 5xx / 408 / 429 / connect / timeout  -> FAILED (transient ; the run stays
    retryable, so a later attempt makes a NEW delivery row)
  - blocked destination / 3xx / other 4xx -> ERRORED (permanent)
Redirects are NOT followed (a redirect Location is an unvetted SSRF hop).

Every outcome returns an `OutboundActionResult` carrying an `OutboundCall`, so
the operations layer logs a step's as a WatchActionDelivery (a test send
isn't logged: nothing ran). Logs never carry the
URL (its path/query can carry a token).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
from django.conf import settings

from common.outbound_policy import WEBHOOK_POLICY
from common.safe_http import RETRY_LATER_4XX, outbound_block_reason
from openmagpie_schema.watch_enums import WatchActionRunState
from watches import run_messages

from .protocol import OutboundActionResult, OutboundCall

logger = logging.getLogger("watches")

# A run result from the HTTP status and the response (None when none came back).
ResultFor = Callable[[int, httpx.Response | None], dict[str, Any]]


@dataclass(frozen=True)
class DeliveryMessages:
    """A caller's errors for the permanent outcomes, in its own words (a
    step's are run_messages constants): a blocked destination, a redirect,
    and a refusal by status, since what a 4xx means depends on the receiver;
    and, for a receiver that asks to slow down with a 429, its words for that
    (None: the run's `TRANSIENT`)."""

    blocked: str
    redirect: str
    rejected: Callable[[int], str]
    slow_down: str | None = None


@dataclass(frozen=True)
class AnswerRefusal:
    """A 2xx whose answer says the receiver refused the delivery: the run's
    state (ERRORED, or FAILED to try again) and its words."""

    state: WatchActionRunState
    error: str


# What reads a refusal in a 2xx answer, None when there's none.
AnswerRefusalReader = Callable[[httpx.Response], AnswerRefusal | None]


@dataclass(frozen=True)
class ReadLimit:
    """How much of an answer is read: at most `max_bytes`, and nothing once
    `max_seconds` have passed since the call began, however the receiver paces
    it (a call's own timeout bounds each wait, not the whole)."""

    max_bytes: int
    max_seconds: float


@dataclass(frozen=True)
class HttpDelivery:
    """What one attempt sends: where, how, and the body, already built.
    `headers_for` gives the headers for the exact bytes sent (`body_bytes`),
    so an auth that signs the body signs what goes out. `timeout_seconds`
    (None: `WEBHOOK_TIMEOUT_SECONDS`) bounds each phase of the call; with
    `read_response` off only the status is read, never the body, and with a
    `read_limit` the body is read only so far (a test, in a request).
    `answer_refusal` reads a refusal in a 2xx answer, for a receiver that
    refuses with one (it needs the body read)."""

    action_id: str
    log_label: str
    url: str
    method: str
    headers_for: Callable[[bytes], dict[str, str]]
    body: dict[str, Any]
    item_count: int
    messages: DeliveryMessages
    timeout_seconds: float | None = None
    read_response: bool = True
    read_limit: ReadLimit | None = None
    answer_refusal: AnswerRefusalReader | None = None

    def __post_init__(self) -> None:
        if self.answer_refusal is not None and not self.read_response:
            raise ValueError("a refusal is read in the answer, so the answer must be read (read_response)")


_JSON = "application/json"


def body_bytes(body: dict[str, Any]) -> bytes:
    """`body` as sent: compact UTF-8 JSON, serialized once, so what's signed
    is what goes out (as httpx's own `json=` encodes it)."""
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def deliver(delivery: HttpDelivery, result_for: ResultFor) -> OutboundActionResult:
    target_host = urlsplit(delivery.url).hostname or ""

    def make_call(http_status: int | None) -> OutboundCall:
        """The attempt record, shared across every outcome branch."""
        return OutboundCall(
            target_host=target_host,
            method=delivery.method,
            http_status=http_status,
            item_count=delivery.item_count,
            request_payload=delivery.body,
        )

    # Send-time SSRF re-check (the shared WEBHOOK_* policy, DNS resolved):
    # the write-time policy only caught IP literals ; a hostname resolving to
    # an internal address is caught here. A blocked destination is permanent
    # -> ERRORED.
    reason = outbound_block_reason(delivery.url, policy=WEBHOOK_POLICY)
    if reason:
        logger.warning("%s: blocked destination for action=%s: %s", delivery.log_label, delivery.action_id, reason)
        return OutboundActionResult(
            state=WatchActionRunState.ERRORED, error=delivery.messages.blocked, outbound=make_call(None)
        )

    content = body_bytes(delivery.body)
    # The step's own Content-Type wins, in any case; JSON is only the
    # default (as httpx's `json=` did). A plain dict would keep both spellings
    # and send two Content-Type headers.
    headers = httpx.Headers(delivery.headers_for(content))
    headers.setdefault("Content-Type", _JSON)
    try:
        response = _send(delivery, content, headers)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return _classify_status(delivery, exc.response, result_for, make_call)
    except httpx.HTTPError as exc:
        # Connect / timeout / etc: transient, no status. URL-free log (the
        # raw httpx str carries the url, a secret carrier).
        logger.warning("%s: action=%s transient %s", delivery.log_label, delivery.action_id, type(exc).__name__)
        return OutboundActionResult(
            state=WatchActionRunState.FAILED, error=run_messages.TRANSIENT, outbound=make_call(None)
        )

    result = result_for(response.status_code, response)
    refusal = delivery.answer_refusal(response) if delivery.answer_refusal is not None else None
    if refusal is not None:
        logger.warning(
            "%s: action=%s refused in a %s answer", delivery.log_label, delivery.action_id, response.status_code
        )
        return OutboundActionResult(
            state=refusal.state, result=result, error=refusal.error, outbound=make_call(response.status_code)
        )
    return OutboundActionResult(
        state=WatchActionRunState.SUCCEEDED, result=result, outbound=make_call(response.status_code)
    )


def _send(delivery: HttpDelivery, content: bytes, headers: httpx.Headers) -> httpx.Response:
    """The call. With `read_response` off, the response is closed once its
    status is in: a receiver can't hold the worker by trickling a body."""
    request: dict[str, Any] = {
        "method": delivery.method,
        "url": delivery.url,
        "content": content,
        "headers": headers,
        "timeout": delivery.timeout_seconds or settings.WEBHOOK_TIMEOUT_SECONDS,
    }
    limit = delivery.read_limit
    if delivery.read_response and limit is None:
        return httpx.request(**request)
    started = time.monotonic()
    with httpx.stream(**request) as response:
        if not delivery.read_response:
            return response
        assert limit is not None  # read in full above when there's none
        return _read_limited(response, limit, started)


# What a body read here no longer is once it's in memory: decoded, whole.
_STREAM_HEADERS = frozenset({"content-encoding", "content-length", "transfer-encoding"})


def _read_limited(response: httpx.Response, limit: ReadLimit, started: float) -> httpx.Response:
    """`response` with its body read no further than `limit` allows (a body
    cut short reads as the receiver's words cut short), as a response a
    caller's `result_for` reads like any other."""
    kept = bytearray()
    for chunk in response.iter_bytes():
        kept += chunk[: limit.max_bytes - len(kept)]
        if len(kept) >= limit.max_bytes or time.monotonic() - started >= limit.max_seconds:
            break
    headers = [(name, value) for name, value in response.headers.items() if name.lower() not in _STREAM_HEADERS]
    return httpx.Response(response.status_code, headers=headers, content=bytes(kept), request=response.request)


def _classify_status(
    delivery: HttpDelivery,
    response: httpx.Response,
    result_for: ResultFor,
    make_call: Callable[[int | None], OutboundCall],
) -> OutboundActionResult:
    """A non-2xx response -> the right result + an OutboundCall carrying the
    status. follow_redirects stays False, so a 3xx arrives here too."""
    status = response.status_code
    result = result_for(status, response)
    if 300 <= status < 400:
        # A redirect never reaches the receiver and re-redirects on retry:
        # a permanent misconfig (endpoint moved / wrong URL) -> ERRORED.
        logger.warning("%s: action=%s redirect %s (not followed)", delivery.log_label, delivery.action_id, status)
        return OutboundActionResult(
            state=WatchActionRunState.ERRORED,
            result=result,
            error=delivery.messages.redirect,
            outbound=make_call(status),
        )
    if 400 <= status < 500 and status not in RETRY_LATER_4XX:
        # Permanent client error (bad url / auth / payload): no retry.
        logger.warning("%s: action=%s permanent %s", delivery.log_label, delivery.action_id, status)
        return OutboundActionResult(
            state=WatchActionRunState.ERRORED,
            result=result,
            error=delivery.messages.rejected(status),
            outbound=make_call(status),
        )
    # Transient with a status (5xx / 408 / 429): retryable FAILED.
    logger.warning("%s: action=%s transient %s", delivery.log_label, delivery.action_id, status)
    slow_down = delivery.messages.slow_down if status == _TOO_MANY else None
    return OutboundActionResult(
        state=WatchActionRunState.FAILED, error=slow_down or run_messages.TRANSIENT, outbound=make_call(status)
    )


_TOO_MANY = 429
