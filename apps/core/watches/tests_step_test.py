"""Send a test from a webhook step (`POST /v1/watches/<id>/actions/test`):
what the step would send, to where it sends, marked as a test; a saved
step's masked secrets kept, a new step's refused. An OpenBower step's test,
and a saved step's by its own id, are `tests_step_test_bower`."""

import contextlib
import json
import time
from datetime import timedelta
from typing import Any
from unittest import mock

import httpx
import ulid
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch_enums import WatchActionKind
from watches import run_messages
from watches.actions.registry import delivery_action_for
from watches.models import Watch, WatchFeed
from watches.operations.send_test import TEST_HEADER

OWN_URL = "https://own.example.com/hook"
SAVED_URL = "https://hooks.example.com/in/T0K3N"
BEARER = {"kind": "bearer", "token": "s3cret-tok"}
_LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "step-test"}}


def _never_read():
    """A body that fails the test if anything reads it."""
    raise AssertionError("a webhook step's test read the receiver's body")
    yield b""  # a generator: raises only when read


@override_settings(CACHES=_LOCMEM)
class StepTestTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="steptest@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        made = self.client.post("/v1/watches", {"name": "Hiring watch", "feed_ids": [], "actions": []}, format="json")
        self.watch = made.json()
        self.account_id = str(Watch.objects.get(id=self.watch["id"]).account_id)

    def _test(self, config: dict[str, Any], *, status: int = 200, **extra: Any) -> tuple[Any, dict]:
        sent: dict = {}

        # A webhook step's test reads the status only: the call is streamed, its body never read.
        def fake_stream(method, url, **kwargs):
            sent.update(method=method, url=url, body=json.loads(kwargs["content"]), **kwargs)
            answer = httpx.Response(status, content=_never_read(), request=httpx.Request(method, url))
            return contextlib.nullcontext(answer)

        step = {"kind": "webhook", "config": {"delivery": "instant", "fields": {}, **config}, **extra}
        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.stream", side_effect=fake_stream),
        ):
            answer = self.client.post(f"/v1/watches/{self.watch['id']}/actions/test", step, format="json")
        return answer, sent

    def test_a_new_step_sends_what_it_would_with_a_sample_post(self) -> None:
        answer, sent = self._test({"url": OWN_URL, "auth": BEARER, "fields": {"headline": "title"}})
        self.assertEqual((answer.status_code, answer.json()["ok"]), (200, True), answer.content)
        self.assertEqual(
            (sent["url"], sent["headers"]["Authorization"], sent["headers"][TEST_HEADER]),
            (OWN_URL, "Bearer s3cret-tok", "1"),
        )
        body = sent["body"]
        self.assertEqual(body["watch"], {"id": self.watch["id"], "name": "Hiring watch"})
        self.assertEqual(len(body["action_id"]), 26)
        # Its `fields` map applied to the sample: exactly what it names.
        self.assertEqual(body["items"][0]["item"], {"headline": "Show HN: A test from OpenMagpie"})

    def test_it_sends_the_watchs_newest_post_and_a_digests_window(self) -> None:
        feed_id = str(Feed.objects.create(account_id=self.account_id, user_id="u", kind="curated", name="f").id)
        WatchFeed.objects.create(account_id=self.account_id, watch_id=self.watch["id"], feed_id=feed_id)
        now = timezone.now()
        for minutes, title in ((10, "older"), (1, "newest")):
            time.sleep(0.002)  # ids in time order (as ingest makes them), never two in one millisecond
            FeedItem.objects.create(
                account_id=self.account_id,
                feed_id=feed_id,
                source_kind="hn_feed",
                external_id=title,
                source_label="Show HN",
                occurred_at=now - timedelta(minutes=minutes),
                data={"title": title, "url": f"https://example.com/{title}"},
            )
        config = {
            "url": OWN_URL,
            "fields": {"headline": "title"},
            "delivery": "digest",
            "digest_interval_seconds": 3600,
        }
        answer, sent = self._test(config)
        self.assertEqual(answer.status_code, 200, answer.content)
        item = sent["body"]["items"][0]
        # The newest post, under a key of its own: a receiver that drops
        # repeats still takes the post's real delivery later.
        self.assertEqual(item["item"], {"headline": "newest"})
        self.assertTrue(item["key"].startswith("hn_feed:test-"))
        _, again = self._test(config)
        self.assertNotEqual(again["body"]["items"][0]["key"], item["key"])
        self.assertEqual(sent["body"]["delivery"], "digest")
        self.assertIsNotNone(sent["body"]["window"])

    def test_a_saved_step_keeps_its_masked_token_and_a_new_one_cant(self) -> None:
        step = {"kind": "webhook", "config": {"url": OWN_URL, "auth": BEARER, "delivery": "instant", "fields": {}}}
        added = self.client.post(f"/v1/watches/{self.watch['id']}/actions", step, format="json").json()["action"]
        masked = {"url": OWN_URL, "auth": {"kind": "bearer", "token": "***"}}
        answer, sent = self._test(masked, id=added["id"])
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(
            (sent["headers"]["Authorization"], sent["body"]["action_id"]), ("Bearer s3cret-tok", added["id"])
        )
        refused, sent = self._test(masked)
        self.assertEqual((refused.status_code, sent), (400, {}))
        other, _ = self._test(masked, id=str(ulid.ulid()))
        self.assertEqual(other.status_code, 400)

    def test_a_step_pointing_at_a_saved_webhook_sends_there(self) -> None:
        saved = self.client.post(
            "/v1/webhooks", {"name": "Hiring alerts", "url": SAVED_URL, "auth": BEARER}, format="json"
        )
        answer, sent = self._test({"webhook_id": saved.json()["id"]})
        self.assertEqual(answer.json()["ok"], True)
        self.assertEqual((sent["url"], sent["headers"]["Authorization"]), (SAVED_URL, "Bearer s3cret-tok"))
        gone, sent = self._test({"webhook_id": str(ulid.ulid())})
        self.assertEqual((gone.json()["ok"], sent), (False, {}))
        self.assertIn("gone", gone.json()["error"])

    def test_a_refusal_says_it_in_the_steps_words(self) -> None:
        # Where to fix it: the step's own URL, or the saved webhook in Settings.
        own, _ = self._test({"url": OWN_URL}, status=401)
        self.assertEqual(
            (own.json()["ok"], own.json()["http_status"], own.json()["error"]),
            (False, 401, run_messages.WEBHOOK_REJECTED),
        )
        saved = self.client.post("/v1/webhooks", {"name": "Hiring alerts", "url": SAVED_URL}, format="json").json()
        refused, _ = self._test({"webhook_id": saved["id"]}, status=403)
        self.assertEqual(refused.json()["error"], run_messages.WEBHOOK_SAVED_REJECTED)

    def test_only_a_delivery_step_sends_a_test(self) -> None:
        # Refused as the saved step's test is: one answer to which kinds send a test.
        for kind in ("log", "no_such_kind"):
            with self.subTest(kind=kind):
                answer = self.client.post(
                    f"/v1/watches/{self.watch['id']}/actions/test", {"kind": kind, "config": {}}, format="json"
                )
                self.assertEqual((answer.status_code, answer.json()["error"]), (400, "step_not_testable"))

    def test_an_id_must_be_one_of_this_watchs_webhook_steps(self) -> None:
        log = {"kind": "log", "config": {"delivery": "instant"}}
        log_id = self.client.post(f"/v1/watches/{self.watch['id']}/actions", log, format="json").json()["action"]["id"]
        for bad in ("a\x00b", str(ulid.ulid()), log_id):
            with self.subTest(id=bad):
                refused, sent = self._test({"url": OWN_URL}, id=bad)
                self.assertEqual((refused.status_code, list(refused.json()), sent), (400, ["id"], {}))
        not_text, sent = self._test({"url": OWN_URL}, id={"x": 1})
        self.assertEqual((not_text.status_code, list(not_text.json()), sent), (400, ["id"], {}))

    def test_another_watchs_step_cant_lend_its_secret(self) -> None:
        # A webhook step of another of the account's watches: its masked
        # token is never restored into this watch's test.
        step = {"kind": "webhook", "config": {"url": OWN_URL, "auth": BEARER, "delivery": "instant", "fields": {}}}
        made = self.client.post("/v1/watches", {"name": "Other", "feed_ids": [], "actions": [step]}, format="json")
        theirs = made.json()["actions"][0]["id"]
        masked = {"url": OWN_URL, "auth": {"kind": "bearer", "token": "***"}}
        refused, sent = self._test(masked, id=theirs)
        self.assertEqual((refused.status_code, list(refused.json()), sent), (400, ["id"], {}))


class TestableKindsTests(SimpleTestCase):
    def test_the_built_in_kinds_that_send_a_test_are_the_ones_the_web_offers_it_on(self) -> None:
        # The web's `sendsTest` (STEP_EDITORS, pinned in its index.test.ts) is on these.
        testable = {kind.value for kind in WatchActionKind if delivery_action_for(kind.value) is not None}
        sends = {WatchActionKind.WEBHOOK.value, WatchActionKind.BOWER.value, WatchActionKind.SLACK.value}
        self.assertEqual(testable, sends)
