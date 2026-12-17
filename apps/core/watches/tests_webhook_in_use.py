"""A saved webhook a step sends to: its delete refused while any live step
does (the steps named, a step whose watch is gone never counting), the same
steps read for its Used by, and a save from a client that couldn't read such
a step refused."""

from typing import Any

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from watches.models import WatchAction
from webhooks.models import Webhook

SAVED_URL = "https://hooks.example.com/in/T0K3N"
OWN_URL = "https://own.example.com/hook"


class WebhookInUseTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="inuse@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        saved = self.client.post("/v1/webhooks", {"name": "Hiring alerts", "url": SAVED_URL}, format="json")
        self.webhook_id = saved.json()["id"]

    def _watch(self, name: str, *configs: dict[str, Any]) -> dict[str, Any]:
        steps = [{"kind": "webhook", "config": {"delivery": "instant", "fields": {}, **c}} for c in configs]
        made = self.client.post("/v1/watches", {"name": name, "feed_ids": [], "actions": steps}, format="json")
        self.assertEqual(made.status_code, 201, made.content)
        return made.json()

    def test_a_delete_is_refused_while_a_step_sends_to_it_and_names_the_steps(self) -> None:
        watch = self._watch("Hiring watch", {"url": OWN_URL}, {"webhook_id": self.webhook_id})
        refused = self.client.delete(f"/v1/webhooks/{self.webhook_id}")
        self.assertEqual(refused.status_code, 409, refused.content)
        body = refused.json()
        self.assertEqual((body["error"], body["step_count"]), ("webhook_in_use", 1))
        self.assertEqual(
            body["steps"],
            [{"id": watch["actions"][1]["id"], "rank": 1, "watch_id": watch["id"], "watch_name": "Hiring watch"}],
        )
        self.assertEqual(body["detail"], "Used by 1 step (Hiring watch, step 2). Point it at another webhook first.")
        self.assertTrue(Webhook.objects.filter(id=self.webhook_id).exists())
        # The same steps, read for the Edit drawer.
        used = self.client.get(f"/v1/webhooks/{self.webhook_id}/steps").json()
        self.assertEqual((used["step_count"], used["steps"]), (1, body["steps"]))

    def test_once_no_step_uses_it_the_delete_goes_through(self) -> None:
        watch = self._watch("Hiring watch", {"webhook_id": self.webhook_id})
        removed = self.client.delete(f"/v1/watches/{watch['id']}")
        self.assertIn(removed.status_code, (200, 204), removed.content)
        self.assertEqual(
            self.client.get(f"/v1/webhooks/{self.webhook_id}/steps").json(), {"step_count": 0, "steps": []}
        )
        self.assertEqual(self.client.delete(f"/v1/webhooks/{self.webhook_id}").status_code, 204)
        self.assertFalse(Webhook.objects.filter(id=self.webhook_id).exists())

    def test_a_step_whose_watch_is_gone_never_blocks_the_delete(self) -> None:
        # Left behind without its watch (char pointers, no cascade): nothing to change.
        account_id = Webhook.objects.get(id=self.webhook_id).account_id
        WatchAction.objects.create(
            account_id=account_id,
            path_id=str(ulid.ulid()),
            kind="webhook",
            config={},
            rank=0,
            resource_kind="webhook",
            resource_id=self.webhook_id,
        )
        self.assertEqual(self.client.get(f"/v1/webhooks/{self.webhook_id}/steps").json()["step_count"], 0)
        self.assertEqual(self.client.delete(f"/v1/webhooks/{self.webhook_id}").status_code, 204)

    def test_a_steps_place_is_its_order_in_the_chain_not_its_stored_rank(self) -> None:
        watch = self._watch("Hiring watch", {"url": OWN_URL}, {"webhook_id": self.webhook_id})
        WatchAction.objects.filter(id=watch["actions"][1]["id"]).update(rank=7)  # a gap
        used = self.client.get(f"/v1/webhooks/{self.webhook_id}/steps").json()
        self.assertEqual([step["rank"] for step in used["steps"]], [1])

    def test_a_watch_read_names_its_saved_webhooks_in_one_query(self) -> None:
        watch = self._watch("Many", *[{"webhook_id": self.webhook_id}] * 5)
        with CaptureQueriesContext(connection) as queries:
            read = self.client.get(f"/v1/watches/{watch['id']}").json()
        self.assertEqual({step["webhook_name"] for step in read["actions"]}, {"Hiring alerts"})
        self.assertEqual(sum('"webhooks_webhook"' in query["sql"] for query in queries.captured_queries), 1)

    def test_the_count_says_the_steps_it_doesnt_name(self) -> None:
        many = [{"webhook_id": self.webhook_id}] * 12
        self._watch("Many", *many)
        body = self.client.delete(f"/v1/webhooks/{self.webhook_id}").json()
        self.assertEqual((body["step_count"], len(body["steps"])), (12, 10))
        self.assertIn("and 2 more", body["detail"])

    def test_its_watches_list_every_one_that_sends_to_it_a_page_at_a_time(self) -> None:
        twice = self._watch("Twice", {"webhook_id": self.webhook_id}, {"webhook_id": self.webhook_id})
        self._watch("Own URL", {"url": OWN_URL})
        once = self._watch("Once", {"url": OWN_URL}, {"webhook_id": self.webhook_id})
        gone = self._watch("Gone", {"webhook_id": self.webhook_id})
        self.client.delete(f"/v1/watches/{gone['id']}")
        route = f"/v1/webhooks/{self.webhook_id}/watches"
        first = self.client.get(route, {"limit": 1}).json()
        self.assertEqual([w["id"] for w in first["items"]], [once["id"]])
        last = self.client.get(route, {"limit": 1, "after": first["next_cursor"]}).json()
        # Each watch once, however many of its steps send to it; never one
        # that doesn't, or one deleted.
        self.assertEqual(([w["id"] for w in last["items"]], last["next_cursor"]), ([twice["id"]], None))
        self.assertEqual(self.client.get(f"/v1/webhooks/{ulid.ulid()}/watches").status_code, 404)

    def test_a_step_pointing_at_a_kind_this_version_doesnt_know_still_reads(self) -> None:
        # Written by a newer version, then rolled back: the watch reads, the
        # step names nothing.
        watch = self._watch("Hiring watch", {"webhook_id": self.webhook_id})
        WatchAction.objects.filter(id=watch["actions"][0]["id"]).update(resource_kind="connection")
        read = self.client.get(f"/v1/watches/{watch['id']}")
        self.assertEqual(read.status_code, 200, read.content)
        self.assertIsNone(read.json()["actions"][0]["webhook_name"])


class OlderClientTests(TestCase):
    """A client from before saved webhooks saves a step that points at one as
    the step it knows (its own URL, no `webhook_id`): refused as outdated, never
    applied, so the step keeps its saved webhook."""

    def setUp(self) -> None:
        user = SignupOperation(email="oldcli@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        webhook_id = self.client.post(
            "/v1/webhooks", {"name": "Hiring alerts", "url": SAVED_URL}, format="json"
        ).json()["id"]
        steps = [
            {"kind": "webhook", "config": {"webhook_id": webhook_id, "delivery": "instant", "fields": {}}},
            {"kind": "webhook", "config": {"url": OWN_URL, "delivery": "instant", "fields": {}}},
        ]
        self.watch = self.client.post(
            "/v1/watches", {"name": "w", "feed_ids": [], "actions": steps}, format="json"
        ).json()

    def test_an_older_clients_save_of_that_step_is_refused_not_applied(self) -> None:
        # A valid step as that client knows one, so only the outdated-client
        # check can refuse it.
        step_id, own_id = (step["id"] for step in self.watch["actions"])
        own = {"url": OWN_URL, "delivery": "instant", "fields": {}}
        body = {
            "name": "w",
            "feed_ids": [],
            "actions": [
                {"id": step_id, "kind": "webhook", "config": own},
                {"id": own_id, "kind": "webhook", "config": own},
            ],
        }
        refused = self.client.put(f"/v1/watches/{self.watch['id']}", body, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json()["error"], "client_outdated")
        self.assertIsNotNone(WatchAction.objects.get(id=step_id).saved_webhook_id)
