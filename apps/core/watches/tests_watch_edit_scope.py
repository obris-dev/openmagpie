"""A whole-watch edit (PUT) is one scope: the path's chain lock, then one
transaction for the name, the feeds and the chain. A chain that can't be
written leaves the watch exactly as it was, its name and feeds included."""

from typing import Any
from unittest import mock

from django.db import transaction
from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from common.locks import LockLease, path_chain_lock
from openmagpie_schema.watch import build_watch_action_input
from watches.models import Watch, WatchFeed
from watches.services import WatchActionService
from webhooks.models import Webhook

LOG = {"kind": "log", "config": {"delivery": "instant"}}


class WatchEditScopeTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="scope@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        feed = {"name": "F", "kind": "curated", "poll_interval_seconds": 300, "data": {}, "sources": []}
        self.feed_id = self.client.post("/v1/feeds", feed, format="json").json()["id"]
        made = self.client.post("/v1/watches", {"name": "Before", "feed_ids": [], "actions": [LOG]}, format="json")
        self.watch = made.json()

    def _edit(self, *actions: dict[str, Any]) -> Any:
        body = {"name": "After", "feed_ids": [self.feed_id], "actions": list(actions)}
        return self.client.put(f"/v1/watches/{self.watch['id']}", body, format="json")

    def _unchanged(self) -> None:
        watch = Watch.objects.get(id=self.watch["id"])
        feeds = list(WatchFeed.objects.filter(watch_id=watch.id).values_list("feed_id", flat=True))
        self.assertEqual((watch.name, feeds), ("Before", []))

    def test_a_chain_edit_already_in_progress_leaves_the_watch_as_it_was(self) -> None:
        path_id = Watch.objects.get(id=self.watch["id"]).initial_path_id
        with path_chain_lock(path_id) as held:
            self.assertTrue(held)
            refused = self._edit(LOG)
        self.assertEqual(refused.status_code, 409, refused.content)
        self._unchanged()

    def test_a_chain_lock_lapsed_mid_save_leaves_the_watch_as_it_was(self) -> None:
        # The lease ran out while the edit waited on a row lock: another chain
        # edit may hold it now, so the chain isn't written and nothing is saved.
        with mock.patch.object(LockLease, "renew", return_value=False):
            refused = self._edit(LOG)
        self.assertEqual(refused.status_code, 409, refused.content)
        self._unchanged()

    def test_a_saved_webhook_gone_mid_save_leaves_the_watch_as_it_was(self) -> None:
        saved = self.client.post("/v1/webhooks", {"name": "H", "url": "https://hooks.example.com/in"}, format="json")
        webhook_id = saved.json()["id"]
        Webhook.objects.filter(id=webhook_id).delete()
        pointer = {"kind": "webhook", "config": {"webhook_id": webhook_id, "delivery": "instant", "fields": {}}}
        # Past the request's check (deleted between it and the write): the
        # write's lock refuses it, and the name and feeds go back with it.
        with mock.patch.object(WatchActionService, "missing_resources", return_value=set()):
            refused = self._edit(LOG, pointer)
        self.assertEqual(refused.status_code, 400, refused.content)
        self._unchanged()

    def test_an_edit_that_writes_changes_all_of_it(self) -> None:
        edited = self._edit(LOG, LOG)
        self.assertEqual(edited.status_code, 200, edited.content)
        watch = Watch.objects.get(id=self.watch["id"])
        self.assertEqual((watch.name, len(edited.json()["actions"])), ("After", 2))
        self.assertTrue(WatchFeed.objects.filter(watch_id=watch.id, feed_id=self.feed_id).exists())

    def test_the_chain_body_refuses_to_run_outside_a_transaction(self) -> None:
        watch = Watch.objects.get(id=self.watch["id"])
        action_svc = WatchActionService(account_id=str(watch.account_id))
        before = [str(a.id) for a in action_svc.list_for_path(watch.initial_path_id)]
        log = build_watch_action_input(id="", kind="log", config={"delivery": "instant"})
        with mock.patch.object(transaction.get_connection(), "in_atomic_block", False):
            with self.assertRaises(RuntimeError):
                action_svc.replace_chain_locked(path_id=watch.initial_path_id, actions=[log, log])
        self.assertEqual([str(a.id) for a in action_svc.list_for_path(watch.initial_path_id)], before)
