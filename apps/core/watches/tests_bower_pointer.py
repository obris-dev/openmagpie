"""An OpenBower step that sends to a saved signal (`signal_id`): its config
takes exactly one target, a save records which signal it uses and refuses one
that isn't the account's, a read names it, and a send reads the signal's
webhook URL from the vault through the one resolver
(`SignalPush.url`, the integration's)."""

from typing import Any, ClassVar
from unittest import mock

import httpx
import ulid
from cryptography.fernet import Fernet
from django.test import SimpleTestCase, TestCase
from pydantic import ValidationError
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import OpenBowerSignal
from integrations.openbower.services.signals import OpenBowerSignalService, signal_secret
from integrations.testing import stored_signal
from openmagpie_schema.watch_actions import ActionResource, BowerConfig
from openmagpie_schema.watch_enums import ActionResourceKind, DeliveryCadence, WatchActionRunState
from vault.box import SecretBox
from vault.testing import reseal_as_is
from watches import run_messages
from watches.actions.bower import BowerAction
from watches.actions.protocol import ActionContext, ActionItem
from watches.models import Watch, WatchAction
from watches.registry import check_config_class
from watches.services import WatchActionService
from watches.services.watches._resource_kinds import _KIND_SPECS
from webhooks.testing import stored_webhook

SAVED_URL = "https://bower.example.com/v1/signals/01SIG/ingest/T0K3N"
OWN_URL = "https://own.example.com/v1/signals/01OWN/ingest/tok"
COLUMNS = {"c_title": "title"}
SIGNAL_ID = "01MA0N93RJQ75YWR940K79F7QG"


class SignalPointerConfigTests(SimpleTestCase):
    def _config(self, **fields: Any) -> BowerConfig:
        return BowerConfig.model_validate({"delivery": "instant", "columns": COLUMNS, **fields})

    def test_exactly_one_place_to_send(self) -> None:
        pointer = self._config(signal_id=SIGNAL_ID)
        self.assertEqual(pointer.resource(), ("openbower_signal", SIGNAL_ID))
        self.assertEqual(pointer.summary().detail, "a saved OpenBower signal (instant)")
        self.assertIsNone(self._config(url=OWN_URL).resource())
        refused = (
            ({}, "set `url`, or `signal_id` to send to a saved signal"),
            ({"url": OWN_URL, "signal_id": SIGNAL_ID}, "not both"),
            ({"signal_id": ""}, "isn't a saved signal's id"),
            ({"signal_id": "x" * 27}, "isn't a saved signal's id"),
        )
        for fields, message in refused:
            with self.subTest(fields=fields), self.assertRaises(ValidationError) as caught:
                self._config(**fields)
            # Under `signal_id`, so a form puts it on its Send to.
            [error] = caught.exception.errors()
            self.assertEqual((error["loc"], message in error["msg"]), (("signal_id",), True))

    def test_a_pointer_has_no_url_to_mask_or_keep(self) -> None:
        pointer = self._config(signal_id=SIGNAL_ID)
        self.assertIsNone(pointer.redacted_dump()["url"])
        self.assertFalse(pointer.has_masked_secret())
        # Switched from its own URL to a saved signal: nothing carried over.
        self.assertIsNone(pointer.merge_preserving(self._config(url=OWN_URL)).url)
        # Switched back with the URL left masked: nothing to restore it from.
        masked = self._config(url=self._config(url=OWN_URL).redacted_dump()["url"])
        with self.assertRaises(ValueError):
            masked.merge_preserving(pointer)


class KindSpecTests(SimpleTestCase):
    def test_every_resource_kind_has_a_spec(self) -> None:
        # A kind added to the enum without one would pass a step's save and
        # fail only when its resource is gone.
        self.assertEqual(set(_KIND_SPECS), set(ActionResourceKind))

    def test_a_kinds_target_fields_are_checked_as_it_registers(self) -> None:
        # The CLI clears one side by these names: a wrong one would clear nothing.
        class Misnamed(BowerConfig):
            RESOURCE_FIELD: ClassVar[str] = "signal"

        class OneSided(BowerConfig):
            OWN_TARGET_FIELDS: ClassVar[tuple[str, ...]] = ()

        for config_class in (Misnamed, OneSided):
            with self.subTest(config_class=config_class.__name__), self.assertRaises(ValueError):
                check_config_class(config_class)


class SignalPointerSaveTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="signal-pointer@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=str(user.id)))
        self.signal = stored_signal(account_id=self.account_id, name="Hiring leads", url=SAVED_URL)
        self.pointer = ActionResource(ActionResourceKind.OPENBOWER_SIGNAL, str(self.signal.id))

    def _step(self, **config: Any) -> dict[str, Any]:
        return {"kind": "bower", "config": {"delivery": "instant", "columns": COLUMNS, **config}}

    def _watch(self, **config: Any):
        body = {"name": "w", "feed_ids": [], "actions": [self._step(**config)]}
        return self.client.post("/v1/watches", body, format="json")

    def test_a_save_records_the_signal_it_sends_to_and_a_read_names_it(self) -> None:
        created = self._watch(signal_id=str(self.signal.id))
        self.assertEqual(created.status_code, 201, created.content)
        step = created.json()["actions"][0]
        self.assertEqual(WatchAction.objects.get(id=step["id"]).resource, self.pointer)
        self.assertEqual(step["resource_name"], "Hiring leads")
        self.assertEqual(self.client.get(f"/v1/actions/{step['id']}").json()["resource_name"], "Hiring leads")
        # Edited to its own URL: no longer recorded as using it.
        edited = self.client.put(f"/v1/actions/{step['id']}", self._step(url=OWN_URL, signal_id=None), format="json")
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertIsNone(WatchAction.objects.get(id=step["id"]).resource)
        self.assertIsNone(edited.json()["action"]["resource_name"])

    def test_a_whole_watch_save_checks_and_locks_its_signals_once(self) -> None:
        steps = [self._step(signal_id=str(self.signal.id))] * 3
        svc = OpenBowerSignalService
        with (
            mock.patch.object(svc, "existing_ids", autospec=True, side_effect=svc.existing_ids) as read,
            mock.patch.object(svc, "lock_existing", autospec=True, side_effect=svc.lock_existing) as lock,
        ):
            created = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": steps}, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual((read.call_count, lock.call_count), (1, 1))

    def test_a_signal_that_isnt_the_accounts_is_refused_under_its_step(self) -> None:
        theirs = stored_signal(account_id=str(ulid.ulid()), name="Theirs", url=SAVED_URL)
        watch = self._watch(url=OWN_URL).json()
        before = Watch.objects.count()
        for signal_id in (str(theirs.id), str(ulid.ulid())):
            message = f"there's no saved OpenBower signal {signal_id}: pick one from Settings | OpenBower"
            body = {"name": "w", "feed_ids": [], "actions": [self._step(signal_id=signal_id)]}
            with self.subTest(signal_id=signal_id):
                for path, call in (
                    ("/v1/watches", self.client.post),
                    ("/v1/watches?dry_run=true", self.client.post),
                    (f"/v1/watches/{watch['id']}", self.client.put),
                ):
                    refused = call(path, body, format="json")
                    self.assertEqual(refused.status_code, 400, refused.content)
                    self.assertEqual(refused.json()["actions"]["0"]["config"]["signal_id"], [message])
                step_id = watch["actions"][0]["id"]
                for refused in (
                    self.client.post(
                        f"/v1/watches/{watch['id']}/actions", self._step(signal_id=signal_id), format="json"
                    ),
                    self.client.put(f"/v1/actions/{step_id}", self._step(signal_id=signal_id, url=None), format="json"),
                ):
                    self.assertEqual(refused.status_code, 400, refused.content)
                    self.assertEqual(refused.json()["config"]["signal_id"], [message])
        self.assertEqual(Watch.objects.count(), before)
        self.assertFalse(WatchAction.objects.filter(resource_id=str(theirs.id)).exists())

    def test_a_webhooks_id_given_as_a_signal_id_refuses_only_that_step(self) -> None:
        # Ids are unique within a kind only: the webhook step pointing at the
        # same id is fine, at the check and at the write's lock.
        webhook = stored_webhook(account_id=self.account_id, name="Hiring alerts", target={"url": OWN_URL})
        webhook_step = {
            "kind": "webhook",
            "config": {"webhook_id": str(webhook.id), "delivery": "instant", "fields": {}},
        }
        body = {"name": "w", "feed_ids": [], "actions": [webhook_step, self._step(signal_id=str(webhook.id))]}
        message = f"there's no saved OpenBower signal {webhook.id}: pick one from Settings | OpenBower"
        refused = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json(), {"actions": {"1": {"config": {"signal_id": [message]}}}})
        with mock.patch.object(WatchActionService, "missing_resources", return_value=set()):
            refused = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json(), {"actions": {"1": {"config": {"signal_id": [message]}}}})

    def test_a_signal_gone_after_the_check_is_refused_under_its_step(self) -> None:
        # Deleted between the save's check and its write: the write's lock
        # refuses it, under the step that points at it.
        watch = self._watch(url=OWN_URL).json()
        OpenBowerSignal.objects.filter(id=self.signal.id).delete()
        log = {"kind": "log", "config": {"delivery": "instant"}}
        body = {"name": "w", "feed_ids": [], "actions": [log, self._step(signal_id=str(self.signal.id))]}
        with mock.patch.object(WatchActionService, "missing_resources", return_value=set()):
            refused = self.client.put(f"/v1/watches/{watch['id']}", body, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        message = f"there's no saved OpenBower signal {self.signal.id}: pick one from Settings | OpenBower"
        self.assertEqual(refused.json(), {"actions": {"1": {"config": {"signal_id": [message]}}}})

    def test_switching_to_its_own_url_needs_the_url_typed_not_masked(self) -> None:
        step_id = self._watch(signal_id=str(self.signal.id)).json()["actions"][0]["id"]
        masked = self._step(url="https://own.example.com/***", signal_id=None)
        refused = self.client.put(f"/v1/actions/{step_id}", masked, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json()["config"], {"url": ["the URL can't be ***: enter it"]})
        self.assertEqual(WatchAction.objects.get(id=step_id).resource, self.pointer)

    def test_an_older_client_that_drops_signal_id_is_refused(self) -> None:
        step_id = self._watch(signal_id=str(self.signal.id)).json()["actions"][0]["id"]
        # A client that doesn't know `signal_id` sends a URL and leaves it out.
        refused = self.client.put(f"/v1/actions/{step_id}", self._step(url=OWN_URL), format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json()["error"], "client_outdated")


class SignalPointerSendTests(TestCase):
    def setUp(self) -> None:
        self.account_id = str(ulid.ulid())
        self.signal = stored_signal(account_id=self.account_id, name="Hiring leads", url=SAVED_URL)

    def _run(self, config: dict[str, Any]) -> tuple[Any, dict]:
        action = WatchAction(
            id=ulid.ulid(),
            account_id=self.account_id,
            kind="bower",
            config={"delivery": "instant", "columns": COLUMNS, **config},
        )
        item = ActionItem(
            data={"external_id": "1", "title": "t"},
            key="x:1",
            source_label="x",
            source_kind="x",
            inputs={"c_title": "t"},
        )
        context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
        sent: dict = {}

        def fake_request(method, url, **kwargs):
            sent.update(method=method, url=url)
            return httpx.Response(202, json={"accepted": 1}, request=httpx.Request(method, url))

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.request", side_effect=fake_request),
        ):
            result = BowerAction().run(action, items=[item], context=context)
        return result, sent

    def test_sends_to_the_saved_signals_url(self) -> None:
        result, sent = self._run({"signal_id": str(self.signal.id)})
        self.assertEqual((result.state, sent["url"]), (WatchActionRunState.SUCCEEDED, SAVED_URL))
        # Its own URL still sends as it did.
        result, sent = self._run({"url": OWN_URL})
        self.assertEqual((result.state, sent["url"]), (WatchActionRunState.SUCCEEDED, OWN_URL))

    def test_a_gone_or_unreadable_signal_errors_the_run_without_a_call(self) -> None:
        theirs = stored_signal(account_id=str(ulid.ulid()), name="Theirs", url=SAVED_URL)
        for signal_id in (str(ulid.ulid()), str(theirs.id)):
            result, sent = self._run({"signal_id": signal_id})
            self.assertEqual(
                (result.state, result.error, sent), (WatchActionRunState.ERRORED, run_messages.BOWER_SAVED_GONE, {})
            )
        # Sealed under a key this server no longer has.
        reseal_as_is(
            self.signal.secret_id,
            SecretBox(Fernet.generate_key().decode()).seal(signal_secret(SAVED_URL)),
        )
        result, sent = self._run({"signal_id": str(self.signal.id)})
        self.assertEqual(
            (result.state, result.error, sent), (WatchActionRunState.ERRORED, run_messages.BOWER_SAVED_UNREADABLE, {})
        )

    def test_a_refused_url_is_fixed_where_it_lives(self) -> None:
        # The step's own URL in the step; a saved signal's in Settings.
        for status, own, saved in (
            (404, run_messages.BOWER_URL_GONE, run_messages.BOWER_SAVED_URL_GONE),
            (302, run_messages.BOWER_REDIRECT, run_messages.BOWER_SAVED_REDIRECT),
        ):

            def answer(method, url, status=status, **kwargs):
                return httpx.Response(status, json={"error": "x"}, request=httpx.Request(method, url))

            for config, said in (({"signal_id": str(self.signal.id)}, saved), ({"url": OWN_URL}, own)):
                with (
                    self.subTest(status=status, config=config),
                    mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
                    mock.patch("watches.actions._http_delivery.httpx.request", side_effect=answer),
                ):
                    self.assertEqual(self._run_only(config).error, said)

    def test_a_saved_url_that_no_longer_passes_the_checks_is_not_sent(self) -> None:
        reseal_as_is(self.signal.secret_id, SecretBox.from_settings().seal(signal_secret("ftp://x/y")))
        result, sent = self._run({"signal_id": str(self.signal.id)})
        self.assertEqual(
            (result.state, result.error, sent), (WatchActionRunState.ERRORED, run_messages.BOWER_SAVED_INVALID, {})
        )

    def _run_only(self, config: dict[str, Any]) -> Any:
        action = WatchAction(
            id=ulid.ulid(),
            account_id=self.account_id,
            kind="bower",
            config={"delivery": "instant", "columns": COLUMNS, **config},
        )
        item = ActionItem(data={"external_id": "1"}, key="x:1", source_label="x", source_kind="x")
        context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
        return BowerAction().run(action, items=[item], context=context)
