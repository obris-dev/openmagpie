"""A saved webhook's delete and a step pointed at it at the same moment, in
two real transactions: one of them is refused, never both through (a step
left sending to a webhook that's gone)."""

import threading
import time
from typing import Any
from unittest import mock

import ulid
from django.db import connection
from django.test import TransactionTestCase

from openmagpie_schema.watch import build_watch_action_input
from watches.models import WatchAction
from watches.operations.webhook_steps import WebhookDeleteOperation, WebhookInUseError
from watches.policy import PolicyError
from watches.services import WatchActionService, WatchService
from webhooks.models import Webhook
from webhooks.testing import stored_webhook

URL = "https://hooks.example.com/in"


class DeleteRaceTests(TransactionTestCase):
    def setUp(self) -> None:
        self.account_id = str(ulid.ulid())
        self.webhook = stored_webhook(account_id=self.account_id, name="Hiring alerts", target={"url": URL})
        own = build_watch_action_input(kind="webhook", config={"url": URL, "delivery": "instant", "fields": {}})
        watch = WatchService(account_id=self.account_id).create(
            user_id="u", name="w", feed_ids=[], actions=[own], is_active=False
        )
        self.step = WatchAction.objects.get(path_id=watch.initial_path_id)
        self.results: dict[str, Any] = {}

    def _point(self) -> None:
        spec = build_watch_action_input(
            kind="webhook", config={"webhook_id": str(self.webhook.id), "delivery": "instant", "fields": {}}
        )
        try:
            WatchService(account_id=self.account_id).action_svc.set_config(
                WatchAction.objects.get(id=self.step.id), spec=spec
            )
            self.results["save"] = "saved"
        except PolicyError:
            self.results["save"] = "refused"
        finally:
            connection.close()

    def _delete(self) -> None:
        try:
            WebhookDeleteOperation(Webhook.objects.get(id=self.webhook.id)).run()
            self.results["delete"] = "deleted"
        except WebhookInUseError:
            self.results["delete"] = "in use"
        finally:
            connection.close()

    def test_a_delete_between_a_saves_check_and_its_write_refuses_the_save(self) -> None:
        checked, go_on = threading.Event(), threading.Event()
        real = WatchActionService.resource_of

        def check_then_wait(*args: Any) -> Any:
            found = real(*args)
            checked.set()
            go_on.wait(5)
            return found

        with mock.patch.object(WatchActionService, "resource_of", autospec=True, side_effect=check_then_wait):
            save = threading.Thread(target=self._point)
            save.start()
            self.assertTrue(checked.wait(5))
            self._delete()  # the whole delete, while the save waits to write
            go_on.set()
            save.join(10)
        self.assertEqual(self.results, {"delete": "deleted", "save": "refused"})
        self.assertIsNone(WatchAction.objects.get(id=self.step.id).saved_webhook_id)

    def test_a_delete_waits_for_a_save_holding_the_lock_then_sees_the_step(self) -> None:
        locked, go_on = threading.Event(), threading.Event()
        real = WatchActionService.lock_resources

        def lock_then_wait(*args: Any) -> None:
            real(*args)
            locked.set()
            go_on.wait(5)

        with mock.patch.object(WatchActionService, "lock_resources", autospec=True, side_effect=lock_then_wait):
            save = threading.Thread(target=self._point)
            save.start()
            self.assertTrue(locked.wait(5))
            delete = threading.Thread(target=self._delete)
            delete.start()
            time.sleep(0.5)
            self.assertTrue(delete.is_alive(), "the delete should wait on the save's lock")
            go_on.set()
            save.join(10)
            delete.join(10)
        self.assertEqual(self.results, {"save": "saved", "delete": "in use"})
        self.assertTrue(Webhook.objects.filter(id=self.webhook.id).exists())
