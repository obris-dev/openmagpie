import dataclasses
import json
from unittest import mock

import httpx
import ulid
from django.test import SimpleTestCase

from integrations.openbower.services.signal_push import SignalPush
from openmagpie_schema.masking import REDACTED
from openmagpie_schema.watch_actions import (
    BOWER_REFUSAL_MAX_LENGTH,
    BowerConfig,
)
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionRunState
from watches import run_messages
from watches.actions.bower import BowerAction
from watches.actions.protocol import ActionContext, ActionItem, ActionResult, OutboundActionResult
from watches.models import WatchAction
from watches.policy import PolicyError, enforce_action_policy
from watches.services.step_inputs import StepInputsService

URL = "https://api.example.io/v1/signals/01ABC/ingest/tok_secret"
COLUMNS = {"title": "title", "subreddit": "subreddit", "posted_at": "occurred_at", "points": "points"}


def _item(external_id: str, **data: object) -> ActionItem:
    return ActionItem(
        data={"external_id": external_id, **data},
        key=f"reddit_subreddit:{external_id}",
        source_label="r/saas",
        source_kind="reddit_subreddit",
    )


def _config(**overrides: object) -> BowerConfig:
    return BowerConfig.model_validate({"url": URL, "columns": COLUMNS, **overrides})


def _for(config: BowerConfig, item: ActionItem) -> ActionItem:
    """`item` carrying `config`'s inputs for it (its columns), as a real run builds it."""
    inputs = StepInputsService.item_inputs(config.input_map(), item.data).inputs
    return dataclasses.replace(item, inputs=inputs)


class BowerPushTests(SimpleTestCase):
    """The envelope a bower action sends: OpenBower's push body."""

    def test_a_row_per_item_keyed_on_the_item_and_carrying_mapped_scalars(self) -> None:
        # FAILS if external_id is not the item key (a resend would land twice)
        # or if a list field rides as a cell (OpenBower refuses the push).
        item = _item(
            "abc",
            title="Looking for a CRM",
            subreddit="saas",
            occurred_at="2026-11-16T12:00:00Z",
            points=42,
            categories=["a", "b"],
            content="not mapped",
        )
        config = _config(columns={**COLUMNS, "tags": "categories", "missing": "nope"})
        push = SignalPush.body("act_1", [_for(config, item)])
        self.assertEqual(len(push["rows"]), 1)
        self.assertEqual(push["rows"][0]["external_id"], "reddit_subreddit:abc")
        self.assertEqual(
            push["rows"][0]["cells"],
            {"title": "Looking for a CRM", "subreddit": "saas", "posted_at": "2026-11-16T12:00:00Z", "points": "42"},
        )

    def test_request_id_is_the_same_for_a_resent_batch_and_differs_for_another(self) -> None:
        # FAILS if request_id varies for the same batch: a retry after a lost
        # answer would be a new request rather than the one already taken.
        one, two = _item("a", title="A"), _item("b", title="B")
        first = SignalPush.body("act_1", [one, two])["request_id"]
        self.assertEqual(first, SignalPush.body("act_1", [two, one])["request_id"])
        self.assertNotEqual(first, SignalPush.body("act_1", [one])["request_id"])
        self.assertNotEqual(first, SignalPush.body("act_2", [one, two])["request_id"])
        self.assertRegex(first, r"^magpie-[0-9a-f]{32}$")

    def test_a_batch_past_the_push_cap_is_refused(self) -> None:
        items = [_item(str(n)) for n in range(SignalPush.MAX_ROWS + 1)]
        with self.assertRaises(ValueError):
            SignalPush.body("act_1", items)

    def test_a_digest_slice_is_never_larger_than_one_push(self) -> None:
        # FAILS if the flush could gather a slice SignalPush.body refuses.
        self.assertEqual(BowerAction.max_batch_items, SignalPush.MAX_ROWS)
        # FAILS if a slice could outgrow the push size OpenBower takes.
        self.assertEqual(BowerAction.max_batch_bytes, SignalPush.MAX_BYTES)


class BowerRunTests(SimpleTestCase):
    """The run: the POST it makes and how OpenBower's answer settles it."""

    def _run(self, status: int, body: object = None) -> tuple[ActionResult, dict]:
        action = WatchAction(id=ulid.ulid(), account_id="acct", kind="bower", config={"url": URL, "columns": COLUMNS})
        context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
        captured: dict = {}

        def fake_request(method, url, **kwargs):
            # The body goes out as bytes (serialized once); read it back as JSON.
            captured.update(method=method, url=url, json=json.loads(kwargs["content"]), **kwargs)
            return httpx.Response(status, json=body, request=httpx.Request(method, url))

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.request", side_effect=fake_request),
        ):
            result = BowerAction().run(action, items=[_for(_config(), _item("abc", title="T"))], context=context)
        return result, captured

    def test_success_posts_the_envelope_and_records_what_was_accepted(self) -> None:
        result, sent = self._run(202, {"request_id": "x", "accepted": 1})
        self.assertEqual(sent["method"], "POST")
        self.assertEqual(sent["url"], URL)
        self.assertEqual(sent["headers"], {"Content-Type": "application/json"})
        self.assertEqual(set(sent["json"]), {"request_id", "rows"})
        self.assertEqual(sent["json"]["rows"], [{"external_id": "reddit_subreddit:abc", "cells": {"title": "T"}}])
        self.assertEqual(result.state, WatchActionRunState.SUCCEEDED)
        self.assertEqual(result.result, {"http_status": 202, "accepted": 1, "error": "", "detail": "", "missing": []})
        assert isinstance(result, OutboundActionResult)
        self.assertEqual(result.outbound.item_count, 1)
        self.assertEqual(result.outbound.request_payload, sent["json"])

    def test_a_refusal_errors_and_a_server_failure_retries(self) -> None:
        refused, _ = self._run(400, {"error": "ingest_invalid", "detail": 'row 0: c_n: "T" is not a number'})
        self.assertEqual(refused.state, WatchActionRunState.ERRORED)
        # FAILS if a bower refusal reads as a webhook's, or its code is dropped; rows
        # that don't fit keep the code alone (OpenBower's words echo the cell's value).
        self.assertEqual(refused.error, run_messages.BOWER_REJECTED)
        self.assertEqual((refused.result["error"], refused.result["detail"]), ("ingest_invalid", ""))
        too_big, _ = self._run(413, {"error": "ingest_too_large", "detail": "The push is over 4 MiB."})
        # FAILS if OpenBower's reason is dropped for any other refusal.
        self.assertEqual(too_big.result["detail"], "The push is over 4 MiB.")
        gone, _ = self._run(404)
        self.assertEqual(gone.state, WatchActionRunState.ERRORED)
        # FAILS if a rotated URL is not told apart from refused rows.
        self.assertEqual(gone.error, run_messages.BOWER_URL_GONE)
        down, _ = self._run(503)
        self.assertEqual(down.state, WatchActionRunState.FAILED)
        self.assertEqual(down.error, run_messages.TRANSIENT)

    def test_a_long_refusal_is_cut_to_its_bound(self) -> None:
        refused, _ = self._run(400, {"error": "e", "detail": "x" * (BOWER_REFUSAL_MAX_LENGTH + 50)})
        self.assertEqual(len(refused.result["detail"]), BOWER_REFUSAL_MAX_LENGTH)

    def test_a_blocked_destination_uses_the_bower_message(self) -> None:
        action = WatchAction(id=ulid.ulid(), account_id="acct", kind="bower", config={"url": URL, "columns": COLUMNS})
        context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
        with mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value="private address"):
            result = BowerAction().run(action, items=[_for(_config(), _item("abc", title="T"))], context=context)
        self.assertEqual(result.error, run_messages.BOWER_BLOCKED)


class BowerConfigTests(SimpleTestCase):
    """The URL is the one secret: masked on read, restored on an edit."""

    def test_the_url_is_masked_and_an_exact_masked_echo_restores_it(self) -> None:
        # FAILS if the read leaks the token, or an edit that leaves the URL
        # masked stores the mask.
        prior = _config()
        shown = prior.redacted_dump()
        self.assertEqual(shown["url"], f"https://api.example.io/{REDACTED}")
        self.assertNotIn("tok_secret", str(shown))
        edited = BowerConfig.model_validate({**shown, "columns": {"title": "title"}})
        self.assertTrue(edited.has_masked_secret())
        merged = edited.merge_preserving(prior)
        self.assertEqual(merged.url, URL)
        self.assertEqual(merged.columns, {"title": "title"})

    def test_a_masked_url_shown_for_another_url_is_refused(self) -> None:
        # Not the masked form of the prior URL: nothing to restore, and saved
        # as typed it would send to `/***` (as a webhook's own URL is refused).
        masked = _config(url=f"https://api.example.io/{REDACTED}")
        with self.assertRaises(ValueError):
            masked.merge_preserving(_config(url="https://other.example.io/x"))

    def test_an_empty_field_map_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            _config(columns={})

    def test_the_write_time_url_policy_applies(self) -> None:
        with self.settings(WEBHOOK_BLOCK_PRIVATE_IPS=True), self.assertRaises(PolicyError):
            enforce_action_policy(_config(url="http://10.0.0.5/v1/signals/x/ingest/t"))
