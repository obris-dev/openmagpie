"""Send a test from an OpenBower step: one row, built from the step's
columns, pushed to its signal, and what OpenBower said of it (the rows it
took, or its refusal in the step's words and its own). And a saved step's
test by its own id (`POST /v1/actions/<id>/test`), as `magpie watch action
test` sends it."""

import json
from typing import Any
from unittest import mock

import httpx
import ulid
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.testing import stored_signal
from watches import run_messages
from watches.operations.webhook_test import TEST_HEADER

SIGNAL_URL = "https://bower.example.com/v1/signals/01SIG/ingest/T0K3N"
OWN_URL = "https://own.example.com/hook"
COLUMNS = {"c_title": "title"}
_LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "step-test-bower"}}


class _WatchWithSignal:
    """A watch with no steps, and a saved signal; sends with OpenBower answering as told."""

    client: APIClient

    def setUp(self) -> None:
        user = SignupOperation(email="bower-test@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=str(user.id)))
        self.signal = stored_signal(account_id=self.account_id, name="Hiring leads", url=SIGNAL_URL)
        made = self.client.post("/v1/watches", {"name": "Hiring watch", "feed_ids": [], "actions": []}, format="json")
        self.watch_id = made.json()["id"]

    def _step(self, **config: Any) -> dict[str, Any]:
        return {"kind": "bower", "config": {"delivery": "instant", "columns": COLUMNS, **config}}

    def _send(self, path: str, body: dict[str, Any] | None, answer: httpx.Response) -> tuple[Any, dict]:
        """POST `body` to `path` with OpenBower answering `answer`; what came
        back, and what was pushed (empty when nothing was)."""
        sent: dict = {}

        def fake_request(method, url, **kwargs):
            sent.update(method=method, url=url, body=json.loads(kwargs["content"]), headers=kwargs["headers"])
            answer.request = httpx.Request(method, url)
            return answer

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.request", side_effect=fake_request),
        ):
            result = self.client.post(path, body, format="json")
        return result, sent


@override_settings(CACHES=_LOCMEM)
class BowerStepTestTests(_WatchWithSignal, TestCase):
    def _test(self, answer: httpx.Response, **config: Any) -> tuple[Any, dict]:
        return self._send(f"/v1/watches/{self.watch_id}/actions/test", self._step(**config), answer)

    def test_it_pushes_one_row_from_the_columns_and_says_what_openbower_took(self) -> None:
        result, sent = self._test(httpx.Response(200, json={"accepted": 1}), signal_id=str(self.signal.id))
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(
            {k: result.json()[k] for k in ("ok", "http_status", "accepted", "error", "detail")},
            {"ok": True, "http_status": 200, "accepted": 1, "error": None, "detail": None},
        )
        self.assertEqual((sent["url"], sent["headers"][TEST_HEADER]), (SIGNAL_URL, "1"))
        (row,) = sent["body"]["rows"]
        # The sample item through the step's columns, under a key new on each send.
        self.assertEqual(row["cells"], {"c_title": "Show HN: A test from OpenMagpie"})
        self.assertTrue(row["external_id"].startswith("hn_feed:"))

    def test_a_refusal_says_it_in_the_steps_words_and_openbowers(self) -> None:
        refused = httpx.Response(400, json={"error": "invalid_cell", "detail": "Row 1: c_title is too long"})
        result, _ = self._test(refused, signal_id=str(self.signal.id))
        self.assertEqual(
            {k: result.json()[k] for k in ("ok", "http_status", "error", "detail")},
            {
                "ok": False,
                "http_status": 400,
                "error": run_messages.BOWER_REJECTED,
                "detail": "Row 1: c_title is too long",
            },
        )

    def test_a_url_openbower_no_longer_takes_says_where_to_fix_it(self) -> None:
        saved, _ = self._test(httpx.Response(404), signal_id=str(self.signal.id))
        self.assertEqual(saved.json()["error"], run_messages.BOWER_SAVED_URL_GONE)
        own, _ = self._test(httpx.Response(404), url=OWN_URL)
        self.assertEqual(own.json()["error"], run_messages.BOWER_URL_GONE)

    def test_a_failure_a_run_would_retry_says_its_status_not_will_retry(self) -> None:
        result, _ = self._test(httpx.Response(503), signal_id=str(self.signal.id))
        self.assertEqual(
            {k: result.json()[k] for k in ("ok", "http_status", "error")},
            {"ok": False, "http_status": 503, "error": None},
        )

    def test_a_saved_signal_thats_gone_sends_nothing(self) -> None:
        result, sent = self._test(httpx.Response(200), signal_id=str(ulid.ulid()))
        self.assertEqual(
            (result.json()["ok"], result.json()["error"], sent), (False, run_messages.BOWER_SAVED_GONE, {})
        )


@override_settings(CACHES=_LOCMEM)
class SavedStepTestTests(_WatchWithSignal, TestCase):
    """`POST /v1/actions/<id>/test`: the saved step as saved."""

    def _saved(self, step: dict[str, Any]) -> str:
        added = self.client.post(f"/v1/watches/{self.watch_id}/actions", step, format="json")
        self.assertEqual(added.status_code, 201, added.content)
        return added.json()["action"]["id"]

    def test_a_saved_step_sends_as_saved(self) -> None:
        step_id = self._saved(self._step(signal_id=str(self.signal.id)))
        result, sent = self._send(f"/v1/actions/{step_id}/test", None, httpx.Response(200, json={"accepted": 1}))
        self.assertEqual((result.status_code, result.json()["ok"], result.json()["accepted"]), (200, True, 1))
        self.assertEqual(sent["url"], SIGNAL_URL)

    def test_a_step_that_sends_nowhere_is_refused(self) -> None:
        step_id = self._saved({"kind": "log", "config": {"delivery": "instant"}})
        result, sent = self._send(f"/v1/actions/{step_id}/test", None, httpx.Response(200))
        self.assertEqual((result.status_code, result.json()["error"], sent), (400, "step_not_testable", {}))

    def test_another_accounts_step_is_not_found(self) -> None:
        step_id = self._saved(self._step(signal_id=str(self.signal.id)))
        other = SignupOperation(email="someone-else@example.com", password="Str0ng-Passw0rd!").run()
        self.client.force_authenticate(user=other)
        result, sent = self._send(f"/v1/actions/{step_id}/test", None, httpx.Response(200))
        self.assertEqual((result.status_code, sent), (404, {}))

    def test_it_is_throttled_with_the_other_tests(self) -> None:
        step_id = self._saved({"kind": "log", "config": {"delivery": "instant"}})
        with mock.patch("rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES", {"webhook_test": "1/minute"}):
            first = self.client.post(f"/v1/actions/{step_id}/test")
            second = self.client.post(f"/v1/actions/{step_id}/test")
        self.assertEqual((first.status_code, second.status_code), (400, 429))
