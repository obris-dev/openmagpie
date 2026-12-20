"""`/v1/webhooks`: an account's saved webhooks, their secrets masked on every
read and kept when sent back masked, a refusal under its field, and a test
send through the step's sender."""

import contextlib
import json
from typing import Any
from unittest import mock

import httpx
from django.forms.models import model_to_dict
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from vault.models import Secret
from watches.operations.send_test import TEST_HEADER, TEST_THROTTLE_SCOPE, TEST_TIMEOUT_SECONDS, UNREACHABLE
from watches.operations.webhook_test import TEST_WATCH_NAME, sample_payload
from webhooks.models import Webhook
from webhooks.testing import store_target, stored_target

URL = "https://hooks.example.com/in/T0K3N"
# The test send is throttled; the test DB has no cache table (as waitlist's tests).
_LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "webhooks"}}
BEARER = {"kind": "bearer", "token": "s3cret-tok"}


def _body(**fields: Any) -> dict[str, Any]:
    return {"name": "Hiring alerts", "url": URL, "auth": BEARER, "headers": {"X-Team": "hiring"}, **fields}


class WebhookApiTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="webhooks@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def _create(self, **fields: Any) -> dict[str, Any]:
        resp = self.client.post("/v1/webhooks", _body(**fields), format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def test_every_read_masks_the_secrets(self) -> None:
        created = self._create()
        for shown in (created, self.client.get(f"/v1/webhooks/{created['id']}").json()):
            self.assertEqual(shown["url"], "https://hooks.example.com/***")
            self.assertEqual(shown["headers"], {"X-Team": "***"})
            self.assertEqual(shown["auth"], {"kind": "bearer", "token": "***"})
        listed = self.client.get("/v1/webhooks").json()
        self.assertEqual([row["name"] for row in listed["items"]], ["Hiring alerts"])
        self.assertNotIn("s3cret", json.dumps(listed))
        # Stored as typed in the vault, and nothing of it in the clear on the row.
        row = Webhook.objects.get(id=created["id"])
        self.assertEqual(stored_target(row)["auth"], BEARER)
        self.assertNotIn("s3cret", json.dumps(model_to_dict(row)))
        secret = Secret.objects.get(id=row.secret_id)
        self.assertEqual((secret.owner_kind, secret.owner_id), ("webhook", row.id))
        self.assertNotIn("s3cret", secret.sealed)

    def test_an_edit_keeps_what_it_sends_back_masked(self) -> None:
        created = self._create()
        edited = {**created, "name": "Hiring", "method": "PUT"}
        resp = self.client.put(f"/v1/webhooks/{created['id']}", edited, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        row = Webhook.objects.get(id=created["id"])
        self.assertEqual((row.name, stored_target(row)["url"], stored_target(row)["method"]), ("Hiring", URL, "PUT"))
        self.assertEqual((stored_target(row)["auth"], stored_target(row)["headers"]), (BEARER, {"X-Team": "hiring"}))

    def test_an_edit_keeps_what_it_leaves_out_and_clears_what_it_sends_empty(self) -> None:
        created = self._create(method="PUT")
        # A file with only a name and a URL: method, headers and auth stay.
        partial = self.client.put(
            f"/v1/webhooks/{created['id']}", {"name": "Hiring", "url": created["url"]}, format="json"
        )
        self.assertEqual(partial.status_code, 200, partial.content)
        row = Webhook.objects.get(id=created["id"])
        self.assertEqual(
            (row.name, stored_target(row)["method"], stored_target(row)["headers"], stored_target(row)["auth"]),
            ("Hiring", "PUT", {"X-Team": "hiring"}, BEARER),
        )
        # Sent, `null` and `{}` clear them.
        cleared = self.client.put(
            f"/v1/webhooks/{created['id']}", {**created, "auth": None, "headers": {}}, format="json"
        )
        self.assertEqual(cleared.status_code, 200, cleared.content)
        row.refresh_from_db()
        self.assertEqual((stored_target(row)["auth"], stored_target(row)["headers"]), (None, {}))

    def test_a_masked_url_for_another_host_is_refused_not_saved(self) -> None:
        created = self._create()
        moved = {"name": "Hiring alerts", "url": "https://other.example.com/***"}
        resp = self.client.put(f"/v1/webhooks/{created['id']}", moved, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"url": ["the URL can't be ***: enter it"]})
        self.assertEqual(stored_target(Webhook.objects.get(id=created["id"]))["url"], URL)

    def test_a_dry_run_saves_nothing(self) -> None:
        resp = self.client.post("/v1/webhooks?dry_run=true", _body(), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(resp.json()["dry_run"])
        self.assertIsNone(resp.json()["id"])
        self.assertFalse(Webhook.objects.exists())
        self.assertFalse(Secret.objects.exists())

    def test_a_refusal_names_its_field(self) -> None:
        self._create()
        taken = self.client.post("/v1/webhooks", _body(), format="json")
        self.assertEqual(taken.json(), {"name": ["another webhook is named Hiring alerts"]})
        masked = self.client.post(
            "/v1/webhooks", _body(name="New", auth={"kind": "bearer", "token": "***"}), format="json"
        )
        self.assertEqual(masked.json(), {"auth.bearer.token": ["the token can't be ***"]})
        bad = self.client.post(
            "/v1/webhooks", _body(name="New", auth={"kind": "basic", "username": "a:b", "password": "p"}), format="json"
        )
        self.assertEqual(bad.json(), {"auth.basic.username": ["the username can't have a colon"]})
        self.assertEqual(
            self.client.post("/v1/webhooks", _body(name=" "), format="json").json(), {"name": ["the name is empty"]}
        )
        control = self.client.post("/v1/webhooks", _body(name="New", url="https://h.example.com/\x01"), format="json")
        self.assertEqual(control.status_code, 400, control.content)
        self.assertIn("control character", control.json()["url"][0])

    @override_settings(WEBHOOK_BLOCK_PRIVATE_IPS=True)
    def test_a_blocked_url_is_refused_under_url(self) -> None:
        resp = self.client.post("/v1/webhooks", _body(url="http://127.0.0.1/in"), format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(list(resp.json()), ["url"])

    def test_another_accounts_webhook_is_not_found(self) -> None:
        created = self._create()
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        self.assertEqual(client.get(f"/v1/webhooks/{created['id']}").status_code, 404)
        self.assertEqual(client.delete(f"/v1/webhooks/{created['id']}").status_code, 404)
        self.assertEqual(client.get("/v1/webhooks").json()["items"], [])

    def test_a_row_todays_checks_refuse_still_reads_and_its_edit_says_why(self) -> None:
        created = self._create()
        # Saved before a check got stricter: a header value it now refuses.
        store_target(
            Webhook.objects.get(id=created["id"]),
            {"url": URL, "method": "POST", "headers": {"X-Team": "caf\u00e9"}, "auth": BEARER},
        )
        listed = self.client.get("/v1/webhooks")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["items"][0]["auth"], {"kind": "bearer", "token": "***"})
        # An edit that keeps it is refused under it, not a 500.
        kept = self.client.put(
            f"/v1/webhooks/{created['id']}", {"name": "Hiring", "url": created["url"]}, format="json"
        )
        self.assertEqual((kept.status_code, list(kept.json())), (400, ["headers.X-Team"]))
        fixed = {"name": "Hiring", "url": created["url"], "headers": {"X-Team": "cafe"}}
        self.assertEqual(self.client.put(f"/v1/webhooks/{created['id']}", fixed, format="json").status_code, 200)

    def test_a_nul_or_a_malformed_id_never_reaches_the_database(self) -> None:
        self.assertEqual(
            self.client.post("/v1/webhooks", _body(name="a\x00b"), format="json").json(),
            {"name": ["Null characters are not allowed."]},
        )
        self.assertEqual(self.client.get("/v1/webhooks/not-an-id%00").status_code, 404)
        self.assertEqual(self.client.get("/v1/webhooks?after=x%00").status_code, 400)

    def test_delete(self) -> None:
        created = self._create()
        with self.captureOnCommitCallbacks(execute=True) as after_commit:
            self.assertEqual(self.client.delete(f"/v1/webhooks/{created['id']}").status_code, 204)
        self.assertFalse(Webhook.objects.exists())
        # Its secret goes once the delete commits, not before.
        self.assertEqual(len(after_commit), 1)
        # FAILS if its secret outlives it.
        self.assertFalse(Secret.objects.exists())

    def test_the_list_pages(self) -> None:
        for name in ("A", "B", "C"):
            self._create(name=name)
        first = self.client.get("/v1/webhooks?limit=2").json()
        self.assertEqual([row["name"] for row in first["items"]], ["C", "B"])
        rest = self.client.get(f"/v1/webhooks?limit=2&after={first['next_cursor']}").json()
        self.assertEqual(([row["name"] for row in rest["items"]], rest["next_cursor"]), (["A"], None))


@override_settings(CACHES=_LOCMEM)
class WebhookTestSendTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="webhooktest@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def _send(self, body: dict[str, Any], respond: httpx.Response | Exception) -> tuple[dict[str, Any], dict]:
        sent: dict = {}

        def fake_stream(method, url, **kwargs):
            sent.update(method=method, url=url, **kwargs)
            if isinstance(respond, Exception):
                raise respond
            return contextlib.nullcontext(respond)

        # Status only (a stream, closed unread) and a short wait.
        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.stream", side_effect=fake_stream),
        ):
            resp = self.client.post("/v1/webhooks/test", body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json(), sent

    def test_says_what_came_back(self) -> None:
        request = httpx.Request("POST", URL)
        ok, sent = self._send(_body(), httpx.Response(200, request=request))
        self.assertEqual((ok["ok"], ok["http_status"], ok["error"]), (True, 200, None))
        self.assertEqual(sent["headers"]["Authorization"], "Bearer s3cret-tok")
        # Marked as a test, beside the webhook's own headers.
        self.assertEqual((sent["headers"][TEST_HEADER], sent["headers"]["X-Team"]), ("1", "hiring"))
        # Shaped as a real delivery: ids, a real source kind, the whole item.
        body = json.loads(sent["content"])
        self.assertEqual(body["watch"]["name"], TEST_WATCH_NAME)
        self.assertEqual((len(body["watch"]["id"]), len(body["action_id"])), (26, 26))
        item = body["items"][0]
        self.assertEqual(item["source"]["kind"], "hn_feed")
        self.assertEqual(item["key"], f"hn_feed:{item['item']['external_id']}")
        self.assertLessEqual({"title", "url", "author", "points", "occurred_at"}, set(item["item"]))
        refused, _ = self._send(_body(), httpx.Response(401, request=request))
        self.assertEqual((refused["ok"], refused["http_status"], refused["error"]), (False, 401, None))
        down, _ = self._send(_body(), httpx.ConnectError("no route"))
        self.assertEqual((down["ok"], down["http_status"], down["error"]), (False, None, UNREACHABLE))
        self.assertEqual(sent["timeout"], TEST_TIMEOUT_SECONDS)

    def test_it_is_throttled_per_user(self) -> None:
        with mock.patch(
            "rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES", {TEST_THROTTLE_SCOPE: "1/minute"}
        ):
            first = self.client.post("/v1/webhooks/test", _body(url="ftp://x"), format="json")
            second = self.client.post("/v1/webhooks/test", _body(url="ftp://x"), format="json")
        self.assertEqual((first.status_code, second.status_code), (400, 429))

    def test_each_sample_is_new(self) -> None:
        # A receiver that drops a repeated key still takes the next test.
        self.assertNotEqual(sample_payload().items[0].key, sample_payload().items[0].key)

    def test_a_saved_webhooks_masked_secret_is_used(self) -> None:
        created = self.client.post("/v1/webhooks", _body(), format="json").json()
        body = {**created, "webhook_id": created["id"]}
        result, sent = self._send(body, httpx.Response(200, request=httpx.Request("POST", URL)))
        self.assertTrue(result["ok"])
        self.assertEqual((sent["url"], sent["headers"]["Authorization"]), (URL, "Bearer s3cret-tok"))

    def test_a_masked_secret_with_nothing_saved_is_refused(self) -> None:
        resp = self.client.post("/v1/webhooks/test", _body(auth={"kind": "bearer", "token": "***"}), format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json(), {"auth.bearer.token": ["the token can't be ***"]})
