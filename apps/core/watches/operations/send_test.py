"""The one test send, for every Send a test: a step's (`step_test`) and
Settings | Webhooks' (`webhook_test`). One delivery through the sender a step
uses (`watches.actions._http_delivery.deliver`: the send-time URL check, the
call, the status), marked as a test, with a short wait. What differs between
callers is passed in: where it goes and the words for its permanent outcomes
(a `SendTarget`), and what reads the answer (an `AnswerReader`: a step's own
action, or `STATUS_ONLY`). Only a reader that asks for it reads the body, and
then only so far (`ReadLimit`): a test runs inside a request. Never recorded
as a delivery: nothing ran."""

from __future__ import annotations

import time
from typing import Any, ClassVar, Protocol

import httpx

from openmagpie_schema.watch import StepTestResponse
from openmagpie_schema.watch_enums import WatchActionRunState
from watches import run_messages

from ..actions._delivery_action import SendTarget, TestReading
from ..actions._http_delivery import AnswerRefusalReader, HttpDelivery, ReadLimit, deliver

# A test waits less than a step's delivery (each phase of the call: connect,
# send, the status line); the person is watching the button.
TEST_TIMEOUT_SECONDS = 5

# How much of an answer a test reads, when its reader reads one: enough for
# a receiver's JSON verdict, and never past the test's own wait.
_TEST_READ_LIMIT = ReadLimit(max_bytes=64 * 1024, max_seconds=TEST_TIMEOUT_SECONDS)

# The one rate every Send a test shares (Settings' and each step's, by
# either route), per user: each is a request out from the server. Its rate is
# `DEFAULT_THROTTLE_RATES[TEST_THROTTLE_SCOPE]` in settings.
TEST_THROTTLE_SCOPE = "webhook_test"

# A header only a test carries: how a receiver tells a test from a real
# delivery (and skips storing its item).
TEST_HEADER = "X-OpenMagpie-Test"

# What a test that got no answer at all says (one with a status shows it).
UNREACHABLE = "Couldn't reach it."

# How a test's own log lines name it (a test has no run).
_LOG_ACTION_ID = "test"


class AnswerReader(Protocol):
    """What reads a test's answer: whether it reads the body at all
    (`test_reads_answer`), a refusal in a 2xx one (`answer_refusal`, as a
    run's), the result it makes of the status and the body (`result_for`,
    as a run's), and what the receiver said in it (`test_reading`). A step's
    `HttpDeliveryAction` is one."""

    test_reads_answer: ClassVar[bool]
    answer_refusal: ClassVar[AnswerRefusalReader | None]

    def result_for(self, http_status: int, response: httpx.Response | None, /) -> dict[str, Any]: ...

    def test_reading(self, result: dict[str, Any], /) -> TestReading: ...


class _StatusOnly:
    """The status alone: the body is never read, and nothing said in it."""

    test_reads_answer: ClassVar[bool] = False
    answer_refusal: ClassVar[AnswerRefusalReader | None] = None

    def result_for(self, http_status: int, response: httpx.Response | None, /) -> dict[str, Any]:
        return {}

    def test_reading(self, result: dict[str, Any], /) -> TestReading:
        return TestReading()


STATUS_ONLY: AnswerReader = _StatusOnly()


def send_test(target: SendTarget, body: dict[str, Any], *, reader: AnswerReader, log_label: str) -> StepTestResponse:
    """Send `body` to `target` as a test and say what came back: a 2xx with
    what the receiver took (`reader.test_reading`); a permanent refusal
    (blocked, a redirect, a 4xx, or one read in a 2xx answer) in `target`'s
    or the reader's words, and the receiver's when it gave some; a failure a
    run would retry by its status alone (5xx, 429), in the reader's words
    when it was read in a 2xx answer (Slack asking to slow down), or
    `UNREACHABLE` with no answer at all (never a run's "will retry")."""
    started = time.monotonic()
    result = deliver(
        HttpDelivery(
            action_id=_LOG_ACTION_ID,
            log_label=log_label,
            url=target.url,
            method=target.method,
            headers_for=lambda content: {**target.headers_for(content), TEST_HEADER: "1"},
            body=body,
            item_count=1,
            messages=target.messages,
            timeout_seconds=TEST_TIMEOUT_SECONDS,
            read_response=reader.test_reads_answer,
            read_limit=_TEST_READ_LIMIT,
            answer_refusal=type(reader).answer_refusal,
        ),
        reader.result_for,
    )
    duration_ms = round((time.monotonic() - started) * 1000)
    status = result.outbound.http_status
    if result.state == WatchActionRunState.SUCCEEDED:
        reading = reader.test_reading(result.result)
        return StepTestResponse(
            ok=True, http_status=status, duration_ms=duration_ms, accepted=reading.accepted, detail=reading.detail
        )
    if result.state == WatchActionRunState.ERRORED:
        # The receiver's words come with a status only (its answer read by `result_for`).
        reading = reader.test_reading(result.result) if status is not None else TestReading()
        return StepTestResponse(
            ok=False, http_status=status, error=result.error or None, duration_ms=duration_ms, detail=reading.detail
        )
    if result.state == WatchActionRunState.FAILED:
        # A failure in the receiver's own words (Slack asking to slow down) says why; a status alone says the rest.
        said = result.error if result.error and result.error != run_messages.TRANSIENT else None
        return StepTestResponse(
            ok=False, http_status=status, error=said if status is not None else UNREACHABLE, duration_ms=duration_ms
        )
    raise ValueError(f"no test answer for a delivery that ended {result.state!r}")
