"""A webhook step that sends to a saved webhook (`webhook_id`): its config
takes exactly one target, a save records which webhook it uses and refuses
one that isn't the account's, and a send reads the saved webhook's target
through the one resolver (`watches.actions.webhook.webhook_target`)."""

import json
from typing import Any, cast
from unittest import mock

import httpx
import ulid
from cryptography.fernet import Fernet
from django.test import SimpleTestCase, TestCase
from pydantic import ValidationError
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.watch_actions import ActionResource, WebhookConfig
from openmagpie_schema.watch_enums import ActionResourceKind, DeliveryCadence, WatchActionRunState
from vault.box import SecretBox
from vault.testing import reseal_as_is
from watches import run_messages
from watches.actions.protocol import ActionContext, ActionItem
from watches.actions.webhook import WebhookAction
from watches.models import Watch, WatchAction
from watches.services import WatchActionService
from webhooks.models import Webhook
from webhooks.services import WebhookService
from webhooks.testing import store_target, stored_target, stored_webhook

SAVED_URL = "https://hooks.example.com/in/T0K3N"
OWN_URL = "https://own.example.com/hook"
BEARER = {"kind": "bearer", "token": "s3cret-tok"}


class PointerConfigTests(SimpleTestCase):
    def _config(self, **fields: Any) -> WebhookConfig:
        return WebhookConfig.model_validate({"delivery": "instant", **fields})

    def test_exactly_one_place_to_send(self) -> None:
        pointer = self._config(webhook_id="01MA0N93RJQ75YWR940K79F7QG")
        self.assertIsNone(pointer.own_target())
        self.assertEqual(pointer.summary().detail, "a saved webhook (instant)")
        own = self._config(url=OWN_URL)
        target = own.own_target()
        assert target is not None
        self.assertEqual(target.url, OWN_URL)
        refused = (
            ({}, "set `url`, or `webhook_id`"),
            ({"url": OWN_URL, "webhook_id": "w"}, "not both"),
            ({"webhook_id": "w", "auth": BEARER}, "takes its `auth` from it: remove `auth`"),
            ({"webhook_id": "w", "headers": {"X-Team": "h"}}, "takes its `headers` from it"),
            ({"webhook_id": "w", "method": "PUT"}, "takes its `method` from it"),
            ({"webhook_id": ""}, "isn't a saved webhook's id"),
            ({"webhook_id": "x" * 27}, "isn't a saved webhook's id"),
        )
        for fields, message in refused:
            with self.subTest(fields=fields), self.assertRaises(ValidationError) as caught:
                self._config(**fields)
            # Under `webhook_id`, so a form puts it on its Send to.
            [error] = caught.exception.errors()
            self.assertEqual((error["loc"], message in error["msg"]), (("webhook_id",), True))

    def test_a_pointer_has_no_secret_to_mask_or_keep(self) -> None:
        pointer = self._config(webhook_id="01MA0N93RJQ75YWR940K79F7QG")
        self.assertEqual(pointer.redacted_dump()["webhook_id"], "01MA0N93RJQ75YWR940K79F7QG")
        self.assertFalse(pointer.has_masked_secret())
        # Switched from its own URL to a saved webhook: nothing carried over.
        own = self._config(url=OWN_URL, auth=BEARER)
        self.assertIsNone(pointer.merge_preserving(own).auth)
        # Switched back with the old secret left masked: nothing to keep it from.
        masked = self._config(url=OWN_URL, auth={"kind": "bearer", "token": "***"})
        with self.assertRaises(ValueError):
            masked.merge_preserving(pointer)

    def test_a_real_url_ending_in_the_mask_is_kept_on_an_edit(self) -> None:
        # Saved as typed, then read back masked: an edit of anything else keeps it.
        saved = self._config(url="https://h.example.com/hook/***")
        sent_back = self._config(url=saved.redacted_dump()["url"], delivery="digest", digest_interval_seconds=3600)
        self.assertEqual(sent_back.merge_preserving(saved).url, "https://h.example.com/hook/***")

    def test_it_names_its_resource_and_an_unknown_kind_raises(self) -> None:
        pointer = self._config(webhook_id="01MA0N93RJQ75YWR940K79F7QG")
        self.assertEqual(pointer.resource(), ("webhook", "01MA0N93RJQ75YWR940K79F7QG"))
        self.assertIsNone(self._config(url=OWN_URL).resource())
        # A kind of resource the save path has no check for fails loudly.
        other = ActionResource(cast(ActionResourceKind, "connection"), "x")  # a kind this version doesn't have
        actions = WatchActionService(account_id="acct")
        with mock.patch.object(WebhookConfig, "resource", return_value=other):
            for check in (
                lambda: actions.resource_of(pointer),
                lambda: actions.missing_resources([other]),
                lambda: actions.lock_resources([other]),
            ):
                with self.assertRaises(ValueError):
                    check()


class PointerSaveTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="pointer@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        saved = self.client.post(
            "/v1/webhooks", {"name": "Hiring alerts", "url": SAVED_URL, "auth": BEARER}, format="json"
        )
        self.assertEqual(saved.status_code, 201, saved.content)
        self.webhook_id = saved.json()["id"]
        self.pointer = ActionResource(ActionResourceKind.WEBHOOK, self.webhook_id)

    def _watch(self, config: dict[str, Any]):
        step = {"kind": "webhook", "config": {"delivery": "instant", "fields": {}, **config}}
        return self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": [step]}, format="json")

    def test_a_save_records_the_webhook_it_sends_to(self) -> None:
        created = self._watch({"webhook_id": self.webhook_id})
        self.assertEqual(created.status_code, 201, created.content)
        step_id = created.json()["actions"][0]["id"]
        self.assertEqual(WatchAction.objects.get(id=step_id).resource, self.pointer)
        # A read names it: the config holds only its id.
        self.assertEqual(created.json()["actions"][0]["resource_name"], "Hiring alerts")
        self.assertEqual(self.client.get(f"/v1/actions/{step_id}").json()["resource_name"], "Hiring alerts")
        # Edited to its own URL: no longer recorded as using it.
        edit = {"kind": "webhook", "config": {"url": OWN_URL, "webhook_id": None, "delivery": "instant", "fields": {}}}
        edited = self.client.put(f"/v1/actions/{step_id}", edit, format="json")
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertIsNone(WatchAction.objects.get(id=step_id).resource)
        self.assertIsNone(edited.json()["action"]["resource_name"])

    def test_every_write_keeps_the_column_and_the_config_in_step(self) -> None:
        pointer = {"kind": "webhook", "config": {"webhook_id": self.webhook_id, "delivery": "instant", "fields": {}}}
        own = {"kind": "webhook", "config": {"url": OWN_URL, "webhook_id": None, "delivery": "instant", "fields": {}}}
        watch = self.client.post(
            "/v1/watches", {"name": "w", "feed_ids": [], "actions": [pointer]}, format="json"
        ).json()
        first = watch["actions"][0]["id"]
        self.client.post(f"/v1/watches/{watch['id']}/actions", own, format="json")  # add
        self.client.put(f"/v1/actions/{first}", own, format="json")  # one step's edit
        whole = {"name": "w", "feed_ids": [], "actions": [{**pointer, "id": first}, pointer]}
        self.client.put(f"/v1/watches/{watch['id']}", whole, format="json")  # the whole chain
        rows = WatchAction.objects.filter(account_id=Webhook.objects.get(id=self.webhook_id).account_id)
        self.assertEqual([row.resource_id or None for row in rows], [row.config.get("webhook_id") for row in rows])
        self.assertEqual(sum(row.resource == self.pointer for row in rows), 2)

    def test_a_whole_watch_save_checks_its_saved_webhooks_once(self) -> None:
        steps = [
            {"kind": "webhook", "config": {"webhook_id": self.webhook_id, "delivery": "instant", "fields": {}}}
        ] * 3
        with (
            mock.patch.object(
                WebhookService, "existing_ids", autospec=True, side_effect=WebhookService.existing_ids
            ) as read,
            mock.patch.object(
                WebhookService, "lock_existing", autospec=True, side_effect=WebhookService.lock_existing
            ) as lock,
        ):
            created = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": steps}, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual((read.call_count, lock.call_count), (1, 1))

    def test_a_webhook_gone_after_the_check_is_refused_under_its_step(self) -> None:
        # Deleted between the save's check and its write: the write's lock
        # refuses it, under the step that points at it.
        watch = self._watch({"url": OWN_URL}).json()
        Webhook.objects.filter(id=self.webhook_id).delete()
        log = {"kind": "log", "config": {"delivery": "instant"}}
        pointer = {"kind": "webhook", "config": {"webhook_id": self.webhook_id, "delivery": "instant", "fields": {}}}
        body = {"name": "w", "feed_ids": [], "actions": [log, pointer]}
        with mock.patch.object(WatchActionService, "missing_resources", return_value=set()):
            refused = self.client.put(f"/v1/watches/{watch['id']}", body, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        message = f"there's no saved webhook {self.webhook_id}: pick one from Settings | Webhooks"
        self.assertEqual(refused.json(), {"actions": {"1": {"config": {"webhook_id": [message]}}}})

    def test_a_whole_watch_preview_names_it(self) -> None:
        step = {"kind": "webhook", "config": {"webhook_id": self.webhook_id, "delivery": "instant", "fields": {}}}
        body = {"name": "w", "feed_ids": [], "actions": [step]}
        preview = self.client.post("/v1/watches?dry_run=true", body, format="json").json()["actions"][0]
        self.assertEqual(
            (preview["resource_name"], preview["config"]["webhook_id"]), ("Hiring alerts", self.webhook_id)
        )

    def test_a_webhook_that_isnt_the_accounts_is_refused_before_anything_is_written(self) -> None:
        other = stored_webhook(account_id=str(ulid.ulid()), name="Theirs", target={"url": SAVED_URL})
        watch = self._watch({"url": OWN_URL}).json()
        watches_before = Watch.objects.count()
        for webhook_id in (str(other.id), str(ulid.ulid())):
            pointer = {"kind": "webhook", "config": {"webhook_id": webhook_id, "delivery": "instant", "fields": {}}}
            whole = {"name": "renamed", "feed_ids": [], "actions": [pointer]}
            with self.subTest(webhook_id=webhook_id):
                # A create, its dry run and a whole-watch edit refuse it under the
                # step's field, before the watch (or its new name) is written.
                for path, call in (
                    ("/v1/watches", self.client.post),
                    ("/v1/watches?dry_run=true", self.client.post),
                    (f"/v1/watches/{watch['id']}", self.client.put),
                ):
                    refused = call(path, whole, format="json")
                    self.assertEqual(refused.status_code, 400, refused.content)
                    message = refused.json()["actions"]["0"]["config"]["webhook_id"][0]
                    self.assertIn("no saved webhook", message)
                # A single step's add and edit say it the same way, dry runs too.
                step_id = watch["actions"][0]["id"]
                for refused in (
                    self.client.post(f"/v1/watches/{watch['id']}/actions", pointer, format="json"),
                    self.client.post(f"/v1/watches/{watch['id']}/actions?dry_run=true", pointer, format="json"),
                    self.client.put(f"/v1/actions/{step_id}", pointer, format="json"),
                    self.client.put(f"/v1/actions/{step_id}?dry_run=true", pointer, format="json"),
                ):
                    self.assertEqual(refused.status_code, 400, refused.content)
                    self.assertIn("no saved webhook", refused.json()["config"]["webhook_id"][0])
        self.assertEqual(Watch.objects.count(), watches_before)
        self.assertEqual(Watch.objects.get(id=watch["id"]).name, "w")
        self.assertFalse(WatchAction.objects.filter(resource_id=str(other.id)).exists())

    def test_a_masked_secret_on_a_new_step_is_refused_before_the_watch_is_written(self) -> None:
        watches_before = Watch.objects.count()
        refused = self._watch({"url": OWN_URL, "auth": {"kind": "bearer", "token": "***"}})
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("masked secret", refused.json()["actions"]["0"]["config"][0])
        self.assertEqual(Watch.objects.count(), watches_before)

    def test_switching_to_its_own_url_needs_the_url_typed_not_masked(self) -> None:
        step_id = self._watch({"webhook_id": self.webhook_id}).json()["actions"][0]["id"]
        # The saved webhook's URL as it reads back: nothing of the step's to restore.
        masked = {"url": "https://hooks.example.com/***", "webhook_id": None, "delivery": "instant", "fields": {}}
        refused = self.client.put(f"/v1/actions/{step_id}", {"kind": "webhook", "config": masked}, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json()["config"], {"url": ["the URL can't be ***: enter it"]})
        self.assertEqual(WatchAction.objects.get(id=step_id).resource, self.pointer)

    def test_an_older_client_that_drops_webhook_id_is_refused(self) -> None:
        created = self._watch({"webhook_id": self.webhook_id})
        step_id = created.json()["actions"][0]["id"]
        # A client that doesn't know `webhook_id` sends a URL and leaves it out.
        edit = {"kind": "webhook", "config": {"url": OWN_URL, "delivery": "instant", "fields": {}}}
        refused = self.client.put(f"/v1/actions/{step_id}", edit, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json()["error"], "client_outdated")


class PointerSendTests(TestCase):
    def setUp(self) -> None:
        self.account_id = str(ulid.ulid())
        self.webhook = stored_webhook(
            account_id=self.account_id,
            name="Hiring alerts",
            target={"url": SAVED_URL, "method": "PUT", "headers": {"X-Team": "hiring"}, "auth": BEARER},
        )

    def _run(self, webhook_id: str) -> tuple[Any, dict]:
        action = WatchAction(
            id=ulid.ulid(),
            account_id=self.account_id,
            kind="webhook",
            config={"webhook_id": webhook_id, "delivery": "instant"},
        )
        item = ActionItem(data={"source": "x", "external_id": "1"}, key="x:1", source_label="x", source_kind="x")
        context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
        sent: dict = {}

        def fake_request(method, url, **kwargs):
            sent.update(method=method, url=url, body=json.loads(kwargs["content"]), **kwargs)
            return httpx.Response(200, request=httpx.Request(method, url))

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.request", side_effect=fake_request),
        ):
            result = WebhookAction().run(action, items=[item], context=context)
        return result, sent

    def test_sends_to_the_saved_webhooks_target(self) -> None:
        result, sent = self._run(str(self.webhook.id))
        self.assertEqual(result.state, WatchActionRunState.SUCCEEDED)
        self.assertEqual((sent["method"], sent["url"]), ("PUT", SAVED_URL))
        self.assertEqual(sent["headers"]["Authorization"], "Bearer s3cret-tok")
        self.assertEqual(sent["headers"]["X-Team"], "hiring")

    def test_a_refusal_is_fixed_in_settings_for_a_saved_webhook(self) -> None:
        for status, said in ((404, run_messages.WEBHOOK_SAVED_REJECTED), (302, run_messages.WEBHOOK_SAVED_REDIRECT)):
            answer = httpx.Response(status, request=httpx.Request("PUT", SAVED_URL))
            with (
                self.subTest(status=status),
                mock.patch("watches.actions._http_delivery.httpx.request", return_value=answer),
                mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            ):
                action = WatchAction(
                    id=ulid.ulid(),
                    account_id=self.account_id,
                    kind="webhook",
                    config={"webhook_id": str(self.webhook.id), "delivery": "instant"},
                )
                item = ActionItem(
                    data={"source": "x", "external_id": "1"}, key="x:1", source_label="x", source_kind="x"
                )
                context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
                self.assertEqual(WebhookAction().run(action, items=[item], context=context).error, said)

    def test_a_gone_or_unreadable_webhook_errors_the_run_without_a_call(self) -> None:
        result, sent = self._run(str(ulid.ulid()))
        self.assertEqual(
            (result.state, result.error, sent), (WatchActionRunState.ERRORED, run_messages.WEBHOOK_SAVED_GONE, {})
        )
        store_target(self.webhook, {**stored_target(self.webhook), "headers": {"X-Team": "café"}})
        result, sent = self._run(str(self.webhook.id))
        self.assertEqual(
            (result.state, result.error, sent), (WatchActionRunState.ERRORED, run_messages.WEBHOOK_SAVED_INVALID, {})
        )
        # Sealed under a key this server no longer has.
        reseal_as_is(
            self.webhook.secret_id, SecretBox(Fernet.generate_key().decode()).seal(json.dumps({"url": SAVED_URL}))
        )
        result, sent = self._run(str(self.webhook.id))
        self.assertEqual(
            (result.state, result.error, sent),
            (WatchActionRunState.ERRORED, run_messages.WEBHOOK_SAVED_UNREADABLE, {}),
        )

    def test_another_accounts_webhook_is_never_sent_to(self) -> None:
        theirs = stored_webhook(account_id=str(ulid.ulid()), name="Theirs", target={"url": SAVED_URL})
        result, sent = self._run(str(theirs.id))
        self.assertEqual((result.error, sent), (run_messages.WEBHOOK_SAVED_GONE, {}))


class WatchCreateIsAtomicTests(TestCase):
    def test_a_chain_refused_at_its_write_leaves_no_watch(self) -> None:
        # An `id` on a new watch's step is only knowable as wrong at the chain
        # write, after the watch row: the two share one transaction.
        user = SignupOperation(email="atomic@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=user)
        step = {
            "id": str(ulid.ulid()),
            "kind": "webhook",
            "config": {"url": OWN_URL, "delivery": "instant", "fields": {}},
        }
        before = Watch.objects.count()
        refused = client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": [step]}, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(Watch.objects.count(), before)
