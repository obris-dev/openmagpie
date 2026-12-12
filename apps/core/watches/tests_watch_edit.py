"""Editing a watch from the app: a chain holds at most PATH_MAX_ACTIONS steps
(create, a whole-chain save, a single add), and PATCH changes the name and the
feed set without touching the chain."""

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch import PATH_MAX_ACTIONS
from watches.models import Watch, WatchFeed

LOG = {"kind": "log", "config": {"prefix": "[e]"}}
FILTER = {"kind": "semantic_filter", "config": {"instructions": "coach hires"}}


class WatchEditTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="watchedit@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None  # signup always binds a primary account
        self.account_id = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _feed(self, name: str = "f") -> Feed:
        return Feed.objects.create(account_id=self.account_id, user_id=str(self.user.id), kind="x", name=name)

    def _create(self, actions: list[dict], feed_ids: list[str] | None = None):
        body = {"name": "w", "feed_ids": feed_ids or [], "actions": actions}
        return self.client.post("/v1/watches", body, format="json")

    def _chain(self, watch_id: str) -> list[tuple[str, str, dict]]:
        body = self.client.get(f"/v1/watches/{watch_id}").json()
        return [(step["id"], step["kind"], step["config"]) for step in body["actions"]]

    # ── the step cap ───────────────────────────────────────────────────

    def test_a_chain_holds_at_most_the_cap(self) -> None:
        full = self._create([LOG] * PATH_MAX_ACTIONS)
        self.assertEqual(full.status_code, 201, full.content)
        over = self._create([LOG] * (PATH_MAX_ACTIONS + 1))
        self.assertEqual(over.status_code, 400, over.content)
        self.assertIn("actions", over.json())
        self.assertEqual(Watch.objects.count(), 1)  # refused before anything is written
        watch_id = full.json()["id"]
        put = self.client.put(
            f"/v1/watches/{watch_id}", {"name": "renamed", "actions": [LOG] * (PATH_MAX_ACTIONS + 1)}, format="json"
        )
        self.assertEqual(put.status_code, 400, put.content)
        self.assertIn("actions", put.json())
        # Refused before the name and feeds are saved (they commit ahead of the chain).
        self.assertEqual(Watch.objects.get(id=watch_id).name, "w")

    def test_adding_a_step_to_a_full_chain_is_refused(self) -> None:
        watch_id = self._create([LOG] * (PATH_MAX_ACTIONS - 1)).json()["id"]
        last = self.client.post(f"/v1/watches/{watch_id}/actions", FILTER, format="json")
        self.assertEqual(last.status_code, 201, last.content)
        refused = self.client.post(f"/v1/watches/{watch_id}/actions", FILTER, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json(), {"detail": f"a watch has at most {PATH_MAX_ACTIONS} steps"})
        self.assertEqual(len(self._chain(watch_id)), PATH_MAX_ACTIONS)

    def test_a_step_is_added_where_asked(self) -> None:
        watch_id = self._create([LOG, LOG]).json()["id"]
        first, second = (step for step, _, _ in self._chain(watch_id))
        added = self.client.post(f"/v1/watches/{watch_id}/actions", {**FILTER, "rank": 1}, format="json")
        self.assertEqual(added.status_code, 201, added.content)
        self.assertEqual([step for step, _, _ in self._chain(watch_id)], [first, added.json()["action"]["id"], second])

    # ── PATCH: name and feeds ──────────────────────────────────────────

    def test_patch_renames_and_leaves_the_chain(self) -> None:
        watch_id = self._create([FILTER, LOG]).json()["id"]
        chain = self._chain(watch_id)
        resp = self.client.patch(f"/v1/watches/{watch_id}", {"name": "  Hiring signals  "}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["name"], "Hiring signals")
        self.assertTrue(resp.json()["is_active"])
        self.assertEqual(self._chain(watch_id), chain)

    def test_patch_replaces_the_feed_set(self) -> None:
        kept, dropped, added = self._feed("kept"), self._feed("dropped"), self._feed("added")
        watch_id = self._create([LOG], feed_ids=[str(kept.id), str(dropped.id)]).json()["id"]
        WatchFeed.objects.filter(watch_id=watch_id, feed_id=kept.id).update(last_item_id="01KEPT")
        FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=str(added.id),
            source_kind="x",
            external_id="e1",
            source_label="x",
            occurred_at=timezone.now(),
            data={"title": "t"},
        )
        newest = str(FeedItem.objects.get(feed_id=added.id).id)
        chain = self._chain(watch_id)
        resp = self.client.patch(f"/v1/watches/{watch_id}", {"feed_ids": [str(kept.id), str(added.id)]}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        cursors = dict(WatchFeed.objects.filter(watch_id=watch_id).values_list("feed_id", "last_item_id"))
        # The kept feed keeps its place, the added one starts from now, the dropped one is gone.
        self.assertEqual(cursors, {str(kept.id): "01KEPT", str(added.id): newest})
        self.assertEqual(self._chain(watch_id), chain)

    def test_patch_on_off_alone_works_as_before(self) -> None:
        # The CLI's pause / resume body.
        watch_id = self._create([LOG]).json()["id"]
        paused = self.client.patch(f"/v1/watches/{watch_id}", {"is_active": False}, format="json")
        self.assertEqual(paused.status_code, 200, paused.content)
        self.assertFalse(Watch.objects.get(id=watch_id).is_active)
        renamed = self.client.patch(f"/v1/watches/{watch_id}", {"name": "still paused"}, format="json")
        self.assertFalse(renamed.json()["is_active"])

    def test_patch_refusals(self) -> None:
        watch_id = self._create([LOG]).json()["id"]
        other = Feed.objects.create(account_id="01OTHERACCOUNT0000000000AB", user_id="u", kind="x", name="o")
        for body, key in (
            ({}, "non_field_errors"),
            ({"name": "   "}, "name"),
            ({"feed_ids": [str(other.id)]}, "feed_ids"),
        ):
            with self.subTest(body=body):
                resp = self.client.patch(f"/v1/watches/{watch_id}", body, format="json")
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertIn(key, resp.json())
