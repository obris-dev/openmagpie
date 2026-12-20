"""Send a test from Settings | Webhooks (`WebhookTestOperation`): the sample
delivery (`sample_payload`, in the shape a step sends) to a target typed in
the drawer or a saved webhook, through the one test send
(`send_test.send_test`), the status only (`STATUS_ONLY`), in Settings' own
few words. A step's test is `step_test`; it sends this sample too when its
watch has no items yet.

It lives with the steps (the sender and the payload are theirs); the saved
webhooks app calls it from its `/v1/webhooks/test` view, and its models and
services never import `watches`, so a step can point at a saved webhook."""

from __future__ import annotations

import time
from datetime import UTC, datetime

import ulid

from openmagpie_schema.configs import HackerNewsFeedSourceSpec
from openmagpie_schema.watch_actions import (
    WebhookItem,
    WebhookPayload,
    WebhookSource,
    WebhookTarget,
    WebhookWatchRef,
)
from openmagpie_schema.watch_enums import DeliveryCadence
from openmagpie_schema.webhooks import WebhookTestResponse
from sources.connectors.hackernews.payloads import HackerNewsFeedPayload

from ..actions._delivery_action import SendTarget
from ..actions._http_delivery import DeliveryMessages
from ..delivery_key import delivery_key_of
from .send_test import STATUS_ONLY, send_test

# What Settings' test says when it got no status to show (one with a status shows it).
BLOCKED = "This URL isn't allowed here."
REDIRECTED = "It redirects: use the URL it redirects to."

# The sample's source: a real kind (Hacker News, Show HN), so a receiver
# routing on it takes it.
_SOURCE_KIND = HackerNewsFeedSourceSpec.SOURCE_KIND
_SOURCE_LABEL = "Show HN"

# A refusal is said by its status alone.
_MESSAGES = DeliveryMessages(blocked=BLOCKED, redirect=REDIRECTED, rejected=lambda _status: "")

# The sample's watch name.
TEST_WATCH_NAME = "Test from OpenMagpie"

_LOG_LABEL = "webhook test"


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
        target = self.target
        sent = SendTarget(
            url=target.url, method=target.method.value, headers_for=target.sent_headers, messages=_MESSAGES
        )
        answer = send_test(sent, sample_payload().model_dump(mode="json"), reader=STATUS_ONLY, log_label=_LOG_LABEL)
        # Settings' answer: the status, its words and the time, nothing a receiver said.
        return WebhookTestResponse.model_validate(answer.model_dump(include=set(WebhookTestResponse.model_fields)))
