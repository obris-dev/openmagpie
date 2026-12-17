"""A saved webhook a step sends to: its delete refused while any live step
does (its watches named, a step whose watch is gone never counting), the
same watches read for its Used by, and a save from a client that couldn't
read such a step refused."""

from typing import Any
from unittest import mock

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

    def _used_by(self, **params: Any) -> dict[str, Any]:
        return self.client.get(f"/v1/webhooks/{self.webhook_id}/used-by", params).json()

    def test_a_delete_is_refused_while_a_step_sends_to_it_and_names_its_watch(self) -> None:
        watch = self._watch("Hiring watch", {"url": OWN_URL}, {"webhook_id": self.webhook_id})
        refused = self.client.delete(f"/v1/webhooks/{self.webhook_id}")
        self.assertEqual(refused.status_code, 409, refused.content)
        body = refused.json()
        self.assertEqual((body["error"], body["watch_count"]), ("webhook_in_use", 1))
        self.assertEqual(body["watches"], [{"watch_id": watch["id"], "watch_name": "Hiring watch", "step_count": 1}])
        self.assertEqual(
            body["detail"],
            "Used in 1 watch (Hiring watch). Point the steps that send to it at another webhook or a URL of their own first.",
        )
        self.assertTrue(Webhook.objects.filter(id=self.webhook_id).exists())
        # The same watches, read for the Edit drawer's Used by.
        used = self._used_by()
        self.assertEqual((used["watch_count"], used["watches"]), (1, body["watches"]))

    def test_once_no_step_uses_it_the_delete_goes_through(self) -> None:
        watch = self._watch("Hiring watch", {"webhook_id": self.webhook_id})
        removed = self.client.delete(f"/v1/watches/{watch['id']}")
        self.assertIn(removed.status_code, (200, 204), removed.content)
        self.assertEqual(self._used_by(), {"watch_count": 0, "watches": [], "next_cursor": None})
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
        self.assertEqual(self._used_by()["watch_count"], 0)
        self.assertEqual(self.client.delete(f"/v1/webhooks/{self.webhook_id}").status_code, 204)

    def test_a_watch_read_names_its_saved_webhooks_in_one_query(self) -> None:
        watch = self._watch("Many", *[{"webhook_id": self.webhook_id}] * 5)
        with CaptureQueriesContext(connection) as queries:
            read = self.client.get(f"/v1/watches/{watch['id']}").json()
        self.assertEqual({step["webhook_name"] for step in read["actions"]}, {"Hiring alerts"})
        self.assertEqual(sum('"webhooks_webhook"' in query["sql"] for query in queries.captured_queries), 1)

    def test_a_refusal_names_five_watches_and_its_cursor_reads_the_rest(self) -> None:
        pointing = {"webhook_id": self.webhook_id}
        made = [self._watch(f"W{i}", pointing, {"url": OWN_URL}, pointing) for i in range(7)]
        body = self.client.delete(f"/v1/webhooks/{self.webhook_id}").json()
        # A refusal names five watches, a CLI line's worth, each with its step count.
        self.assertEqual(
            (body["watch_count"], [w["watch_name"] for w in body["watches"]]), (7, [f"W{i}" for i in (6, 5, 4, 3, 2)])
        )
        self.assertEqual({w["step_count"] for w in body["watches"]}, {2})
        self.assertTrue(body["detail"].startswith("Used in 7 watches (W6 (2 steps); W5 (2 steps);"))
        self.assertIn("and 2 more)", body["detail"])
        # Its cursor reads the rest through Used by (the delete dialog's Show all).
        rest = self._used_by(after=body["next_cursor"], limit=100)
        self.assertEqual(
            ([w["watch_id"] for w in rest["watches"]], rest["next_cursor"]), ([made[1]["id"], made[0]["id"]], None)
        )
        # Used by's first page names ten watches: all seven here.
        used = self._used_by()
        self.assertEqual((used["watch_count"], len(used["watches"]), used["next_cursor"]), (7, 7, None))

    def test_used_by_pages_watches_newest_first_each_once_with_its_step_count(self) -> None:
        pointing = {"webhook_id": self.webhook_id}
        made = [self._watch(f"W{i}", pointing, {"url": OWN_URL}, pointing) for i in range(4)]
        made.append(self._watch("W4", pointing))
        seen, after = [], None
        for _ in range(4):  # three pages of two; a fourth would be a cursor that never ends
            page = self._used_by(limit=2, **({"after": after} if after else {}))
            self.assertEqual(page["watch_count"], 5)
            seen += [(w["watch_id"], w["step_count"]) for w in page["watches"]]
            after = page["next_cursor"]
            if after is None:
                break
        self.assertEqual(seen, [(made[4]["id"], 1)] + [(w["id"], 2) for w in reversed(made[:4])])

    def test_a_page_holds_at_most_the_largest_page_in_a_fixed_number_of_queries(self) -> None:
        for i in range(5):
            self._watch(f"W{i}", {"webhook_id": self.webhook_id}, {"webhook_id": self.webhook_id})
        with mock.patch("webhooks.views.MAX_WATCHES_PAGE", 2):
            capped = self._used_by(limit=1000)
        self.assertEqual((len(capped["watches"]), capped["next_cursor"] is not None), (2, True))
        # A later page (both its count and its steps read), however many watches it holds.
        with CaptureQueriesContext(connection) as queries:
            later = self._used_by(after=capped["next_cursor"], limit=3)
        self.assertEqual(len(later["watches"]), 3)
        steps_reads = [q for q in queries.captured_queries if '"watches_watchaction"' in q["sql"]]
        self.assertLessEqual(len(steps_reads), 3)  # the page's subquery, the count's, the step counts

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
