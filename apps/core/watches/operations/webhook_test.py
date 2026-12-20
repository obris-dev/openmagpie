"""The test sends. Settings | Webhooks' (`WebhookTestOperation`, `send_to`):
one sample delivery to a target, through the same sender a step uses
(`watches.actions._http_delivery.deliver`: the send-time URL check, the call,
the status), in the shape a step sends (`sample_payload`). A step's own test
(`step_test`) sends through `send_test`, which also reads the answer, as the
step's run would. Neither is recorded as a delivery: nothing ran. What came
back is said in a few words, the way the test result line shows it.

It lives with the steps (the sender and the payload are theirs); the saved
webhooks app calls it from its `/v1/webhooks/test` view, and its models and
services never import `watches`, so a step can point at a saved webhook."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

import ulid

from openmagpie_schema.configs import HackerNewsFeedSourceSpec
from openmagpie_schema.watch import StepTestResponse
from openmagpie_schema.watch_actions import (
    WebhookItem,
    WebhookPayload,
    WebhookSource,
    WebhookTarget,
    WebhookWatchRef,
)
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionRunState
from openmagpie_schema.webhooks import WebhookTestResponse
from sources.connectors.hackernews.payloads import HackerNewsFeedPayload

from ..actions._delivery_action import DeliveryAction, SendTarget, TestReading
from ..actions._http_delivery import DeliveryMessages, HttpDelivery, deliver
from ..delivery_key import delivery_key_of

# A test waits less than a step's delivery (each phase of the call: connect,
# send, the status line); the person is watching the button.
TEST_TIMEOUT_SECONDS = 5

# What a test that got no answer to show says (one with a status shows it).
BLOCKED = "This URL isn't allowed here."
REDIRECTED = "It redirects: use the URL it redirects to."
UNREACHABLE = "Couldn't reach it."

# The sample's source: a real kind (Hacker News, Show HN), so a receiver
# routing on it takes it.
_SOURCE_KIND = HackerNewsFeedSourceSpec.SOURCE_KIND
_SOURCE_LABEL = "Show HN"

_MESSAGES = DeliveryMessages(blocked=BLOCKED, redirect=REDIRECTED, rejected=lambda _status: "")

# The test's watch name, and a header only a test carries: how a receiver
# tells a test from a real delivery (and skips storing its sample item).
TEST_WATCH_NAME = "Test from OpenMagpie"
TEST_HEADER = "X-OpenMagpie-Test"

# How the test send's own log lines name it (a test has no step id).
_LOG_LABEL = "webhook test"
_LOG_ACTION_ID = "test"


def sample_payload() -> WebhookPayload:
    """A delivery as a step sends one, with one item as the Hacker News
    connector gives it, whole (a step with no `fields` map sends every
    field): the connector's own sample, made current, ids shaped as real
    ones, and a key in the real `<kind>:<id>` form, new on each send so a
    receiver that drops repeats still takes the next test."""
    external_id = str(time.time_ns())
    item = HackerNewsFeedPayload.sample().model_copy(
        update={
            "external_id": external_id,
            "occurred_at": datetime.now(UTC),
            "title": "Show HN: A test from OpenMagpie",
            "content": "A sample item, sent by Send a test.",
            "url": f"https://example.com/openmagpie-test/{external_id}",
            "external_url": "https://example.com",
            "author": "openmagpie",
            "points": 1,
            "num_comments": 0,
            "feed": "show",
        }
    )
    return WebhookPayload(
        watch=WebhookWatchRef(id=ulid.ulid(), name=TEST_WATCH_NAME),
        action_id=ulid.ulid(),
        delivery=DeliveryCadence.INSTANT,
        items=[
            WebhookItem(
                key=delivery_key_of(_SOURCE_KIND, external_id),
                source=WebhookSource(label=_SOURCE_LABEL, kind=_SOURCE_KIND),
                item=item.model_dump(mode="json"),
            )
        ],
    )


class WebhookTestOperation:
    """`WebhookTestOperation(target).run()`: send the sample to `target` and
    say what came back."""

    def __init__(self, target: WebhookTarget) -> None:
        self.target = target

    def run(self) -> WebhookTestResponse:
        return send_to(self.target, sample_payload().model_dump(mode="json"), item_count=1)


def send_to(target: WebhookTarget, body: dict[str, Any], *, item_count: int) -> WebhookTestResponse:
    """Send `body` to `target` as a test (marked `TEST_HEADER`, a short wait,
    the status only) and say what came back. Shared with a step's test
    (`StepTestOperation`)."""
    started = time.monotonic()
    result = deliver(
        HttpDelivery(
            action_id=_LOG_ACTION_ID,
            log_label=_LOG_LABEL,
            url=target.url,
            method=target.method.value,
            headers_for=lambda content: {**target.sent_headers(content), TEST_HEADER: "1"},
            body=body,
            item_count=item_count,
            messages=_MESSAGES,
            timeout_seconds=TEST_TIMEOUT_SECONDS,
            read_response=False,
        ),
        lambda _status, _response: {},
    )
    duration_ms = round((time.monotonic() - started) * 1000)
    status = result.outbound.http_status
    if result.state == WatchActionRunState.SUCCEEDED:
        return WebhookTestResponse(ok=True, http_status=status, duration_ms=duration_ms)
    if status is not None and not 300 <= status < 400:
        # The status says it (401, 503): nothing to add.
        return WebhookTestResponse(ok=False, http_status=status, duration_ms=duration_ms)
    # No status to show (blocked, unreachable) or a redirect: say what to do.
    error = result.error if result.error in (BLOCKED, REDIRECTED) else UNREACHABLE
    return WebhookTestResponse(ok=False, http_status=status, error=error, duration_ms=duration_ms)


def send_test(action: DeliveryAction[Any], target: SendTarget, body: dict[str, Any]) -> StepTestResponse:
    """Send `body` to `target` as a step's test (marked `TEST_HEADER`, a short
    wait, the answer read as the step's run reads it: `action.result_for`)
    and say what came back: what the receiver took (`action.test_reading`);
    a refusal in the step's own words (`target.messages`) and the receiver's;
    a failure the run would retry by its status alone, or "Couldn't reach
    it." with none (never the run's "will retry")."""
    started = time.monotonic()
    result = deliver(
        HttpDelivery(
            action_id=_LOG_ACTION_ID,
            log_label=f"{action.log_label} test",
            url=target.url,
            method=target.method,
            headers_for=lambda content: {**target.headers_for(content), TEST_HEADER: "1"},
            body=body,
            item_count=1,
            messages=target.messages,
            timeout_seconds=TEST_TIMEOUT_SECONDS,
        ),
        action.result_for,
    )
    duration_ms = round((time.monotonic() - started) * 1000)
    status = result.outbound.http_status
    if result.state == WatchActionRunState.SUCCEEDED:
        reading = action.test_reading(result.result)
        return StepTestResponse(
            ok=True, http_status=status, duration_ms=duration_ms, accepted=reading.accepted, detail=reading.detail
        )
    if result.state == WatchActionRunState.ERRORED:
        # Permanent (blocked, a redirect, a refusal): the step's words for it,
        # and the receiver's when it answered (its answer read by `result_for`).
        reading = action.test_reading(result.result) if status is not None else TestReading()
        return StepTestResponse(
            ok=False, http_status=status, error=result.error or None, duration_ms=duration_ms, detail=reading.detail
        )
    if result.state == WatchActionRunState.FAILED:
        # One a run would retry (5xx, 429, no answer): the status says it, else unreachable.
        return StepTestResponse(
            ok=False, http_status=status, error=None if status is not None else UNREACHABLE, duration_ms=duration_ms
        )
    raise ValueError(f"no test answer for a delivery that ended {result.state!r}")
