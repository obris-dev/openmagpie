"""A send whose saved webhook or signal changes between reading its row and
opening its vault secret: a delete reads as gone, and a new URL (a new
secret, the old one discarded) is read from the row again and sent to,
never said as "this server's encryption key changed"."""

import json
from typing import Any
from unittest import mock

import httpx
import ulid
from django.test import TestCase

from integrations.models import OpenBowerSignal
from integrations.openbower.services.signals import SECRET_OWNER_KIND as SIGNAL_OWNER_KIND
from integrations.openbower.services.signals import OpenBowerSignalService, signal_secret
from integrations.testing import stored_signal
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionRunState
from vault.box import SecretsUnreadable
from vault.services import SecretService
from watches import run_messages
from watches.actions.bower import BowerAction
from watches.actions.protocol import ActionContext, ActionItem
from watches.actions.webhook import WebhookAction
from watches.models import WatchAction
from webhooks.models import Webhook
from webhooks.services import SECRET_OWNER_KIND as WEBHOOK_OWNER_KIND
from webhooks.services import WebhookService
from webhooks.testing import stored_webhook

OLD_URL = "https://bower.example.com/v1/signals/01SIG/ingest/OLD"
NEW_URL = "https://bower.example.com/v1/signals/01SIG/ingest/NEW"


class _SendCase(TestCase):
    account_id = str(ulid.ulid())

    def _send(self, action: Any, kind: str, config: dict[str, Any]) -> tuple[Any, dict]:
        step = WatchAction(id=ulid.ulid(), account_id=self.account_id, kind=kind, config=config)
        item = ActionItem(
            data={"external_id": "1"}, key="x:1", source_label="x", source_kind="x", inputs={"c_title": "t"}
        )
        context = ActionContext(watch_id="w", watch_name="n", delivery=DeliveryCadence.INSTANT)
        sent: dict = {}

        def fake_request(method, url, **kwargs):
            sent.update(url=url)
            return httpx.Response(202, json={"accepted": 1}, request=httpx.Request(method, url))

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.request", side_effect=fake_request),
        ):
            return action.run(step, items=[item], context=context), sent


class SignalRaceTests(_SendCase):
    def setUp(self) -> None:
        self.signal = stored_signal(account_id=self.account_id, name="Hiring leads", url=OLD_URL)
        self.config = {"signal_id": str(self.signal.id), "columns": {"c_title": "title"}, "delivery": "instant"}
        self.read = OpenBowerSignalService._stored_url

    def test_a_signal_deleted_meanwhile_reads_as_gone(self) -> None:
        def deleted(svc, signal):
            OpenBowerSignal.objects.filter(id=signal.id).delete()
            raise SecretsUnreadable()

        with mock.patch.object(OpenBowerSignalService, "_stored_url", autospec=True, side_effect=deleted):
            result, sent = self._send(BowerAction(), "bower", self.config)
        self.assertEqual((result.error, sent), (run_messages.BOWER_SAVED_GONE, {}))

    def test_a_url_changed_meanwhile_is_read_again_and_sent_to_without_a_warning(self) -> None:
        reads = []

        def swapped(svc, signal):
            reads.append(signal.secret_id)
            if len(reads) > 1:
                return self.read(svc, signal)
            new = SecretService(account_id=self.account_id).create(
                signal_secret(NEW_URL), user_id="u", owner_kind=SIGNAL_OWNER_KIND, owner_id=str(signal.id)
            )
            OpenBowerSignal.objects.filter(id=signal.id).update(secret_id=new)
            raise SecretsUnreadable()  # the old secret, discarded by the edit

        with (
            mock.patch.object(OpenBowerSignalService, "_stored_url", autospec=True, side_effect=swapped),
            self.assertNoLogs("integrations.openbower", level="WARNING"),
        ):
            result, sent = self._send(BowerAction(), "bower", self.config)
        self.assertEqual((result.state, sent["url"]), (WatchActionRunState.SUCCEEDED, NEW_URL))
        self.assertNotEqual(reads[0], reads[1])

    def test_the_key_is_blamed_only_when_the_row_is_unchanged(self) -> None:
        with (
            mock.patch.object(OpenBowerSignalService, "_stored_url", autospec=True, side_effect=SecretsUnreadable()),
            self.assertLogs("integrations.openbower", level="WARNING") as logs,
        ):
            result, sent = self._send(BowerAction(), "bower", self.config)
        self.assertEqual((result.error, sent), (run_messages.BOWER_SAVED_UNREADABLE, {}))
        self.assertEqual(len(logs.records), 1)  # once, after the row was read again


class WebhookRaceTests(_SendCase):
    def setUp(self) -> None:
        self.webhook = stored_webhook(account_id=self.account_id, name="Hiring alerts", target={"url": OLD_URL})
        self.config = {"webhook_id": str(self.webhook.id), "delivery": "instant", "fields": {}}
        self.read = WebhookService.sendable_target

    def test_a_webhook_deleted_meanwhile_reads_as_gone(self) -> None:
        def deleted(svc, webhook):
            Webhook.objects.filter(id=webhook.id).delete()
            raise SecretsUnreadable()

        with mock.patch.object(WebhookService, "sendable_target", autospec=True, side_effect=deleted):
            result, sent = self._send(WebhookAction(), "webhook", self.config)
        self.assertEqual((result.error, sent), (run_messages.WEBHOOK_SAVED_GONE, {}))

    def test_a_target_changed_meanwhile_is_read_again_and_sent_to(self) -> None:
        reads = []

        def swapped(svc, webhook):
            reads.append(webhook.secret_id)
            if len(reads) > 1:
                return self.read(svc, webhook)
            new = SecretService(account_id=self.account_id).create(
                json.dumps({"url": NEW_URL}), user_id="u", owner_kind=WEBHOOK_OWNER_KIND, owner_id=str(webhook.id)
            )
            Webhook.objects.filter(id=webhook.id).update(secret_id=new)
            raise SecretsUnreadable()  # the old secret, discarded by the edit

        with mock.patch.object(WebhookService, "sendable_target", autospec=True, side_effect=swapped):
            result, sent = self._send(WebhookAction(), "webhook", self.config)
        self.assertEqual((result.state, sent["url"]), (WatchActionRunState.SUCCEEDED, NEW_URL))

    def test_the_key_is_blamed_only_when_the_row_is_unchanged(self) -> None:
        with mock.patch.object(WebhookService, "sendable_target", autospec=True, side_effect=SecretsUnreadable()):
            result, sent = self._send(WebhookAction(), "webhook", self.config)
        self.assertEqual((result.error, sent), (run_messages.WEBHOOK_SAVED_UNREADABLE, {}))
