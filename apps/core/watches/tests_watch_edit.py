"""Editing a watch from the app: a chain holds at most PATH_MAX_ACTIONS steps
(create, a whole-chain save, a single add), and PATCH changes the name and the
feed set without touching the chain."""

from unittest import mock

import ulid
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch import PATH_MAX_ACTIONS
from watches.models import Watch, WatchFeed
from watches.services import WatchService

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
        self.assertEqual(over.json()["actions"], [f"a watch has at most {PATH_MAX_ACTIONS} steps"])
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
        self.assertEqual(
            refused.json(), {"error": "chain_full", "detail": f"a watch has at most {PATH_MAX_ACTIONS} steps"}
        )
        self.assertEqual(len(self._chain(watch_id)), PATH_MAX_ACTIONS)

    def test_a_dry_run_add_to_a_full_chain_is_refused_too(self) -> None:
        # The preview says what the real add would: no "ok" then a refusal.
        watch_id = self._create([LOG] * PATH_MAX_ACTIONS).json()["id"]
        preview = self.client.post(f"/v1/watches/{watch_id}/actions?dry_run=true", FILTER, format="json")
        self.assertEqual(preview.status_code, 400, preview.content)
        self.assertEqual(
            preview.json(), {"error": "chain_full", "detail": f"a watch has at most {PATH_MAX_ACTIONS} steps"}
        )

    def test_a_step_is_added_where_asked(self) -> None:
        watch_id = self._create([LOG, LOG]).json()["id"]
        first, second = (step for step, _, _ in self._chain(watch_id))
        added = self.client.post(f"/v1/watches/{watch_id}/actions", {**FILTER, "rank": 1}, format="json")
        self.assertEqual(added.status_code, 201, added.content)
        self.assertEqual([step for step, _, _ in self._chain(watch_id)], [first, added.json()["action"]["id"], second])

    def test_a_step_added_with_a_masked_secret_is_refused(self) -> None:
        # A new step has nothing to restore `***` from: saved as sent, it
        # would be the secret. The chain replace refuses the same.
        watch_id = self._create([LOG]).json()["id"]
        for config in (
            {"url": "https://h.example.com/in", "headers": {"Authorization": "***"}},
            {"url": "https://h.example.com/***"},
        ):
            refused = self.client.post(
                f"/v1/watches/{watch_id}/actions", {"kind": "webhook", "config": config}, format="json"
            )
            self.assertEqual(refused.status_code, 400, refused.content)
            self.assertIn("masked secret", refused.json()["config"][0])
        self.assertEqual(len(self._chain(watch_id)), 1)
        real = {"url": "https://h.example.com/in", "headers": {"Authorization": "Bearer t"}}
        added = self.client.post(f"/v1/watches/{watch_id}/actions", {"kind": "webhook", "config": real}, format="json")
        self.assertEqual(added.status_code, 201, added.content)

    def test_a_url_with_a_space_or_a_backslash_is_refused(self) -> None:
        # Python reads either into the host, so it would save and fail on
        # every send; a browser reads a backslash as a slash.
        watch_id = self._create([LOG]).json()["id"]
        for url in ("https://h.example.com\\in", "https://h.example.com/a b", "https://h.example.com\tin"):
            refused = self.client.post(
                f"/v1/watches/{watch_id}/actions", {"kind": "webhook", "config": {"url": url}}, format="json"
            )
            self.assertEqual(refused.status_code, 400, url)
            self.assertIn("url", refused.json()["config"], url)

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

    def test_a_rename_never_undoes_a_pause_or_resume_that_landed_after_its_read(self) -> None:
        # Two requests: one read the watch, another turned it off or on, then
        # the first renames from its older copy. The rename sends no on/off,
        # so it must leave the newer one standing.
        watch_id = self._create([LOG]).json()["id"]
        svc = WatchService(account_id=self.account_id)
        renaming = Watch.objects.get(id=watch_id)  # read while running
        svc.patch(Watch.objects.get(id=watch_id), is_active=False)
        svc.patch(renaming, name="renamed while paused")
        row = Watch.objects.get(id=watch_id)
        self.assertEqual((row.name, row.is_active), ("renamed while paused", False))

        renaming = Watch.objects.get(id=watch_id)  # read while paused
        svc.patch(Watch.objects.get(id=watch_id), is_active=True)
        svc.patch(renaming, feed_ids=[])
        self.assertTrue(Watch.objects.get(id=watch_id).is_active)

    def _item(self, feed: Feed, external_id: str) -> str:
        item = FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=str(feed.id),
            source_kind="x",
            external_id=external_id,
            source_label="x",
            occurred_at=timezone.now(),
            data={"title": external_id},
        )
        return str(item.id)

    def test_patch_with_an_empty_feed_set_drops_every_feed(self) -> None:
        watch_id = self._create([LOG], feed_ids=[str(self._feed("a").id), str(self._feed("b").id)]).json()["id"]
        resp = self.client.patch(f"/v1/watches/{watch_id}", {"feed_ids": []}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["feed_ids"], [])
        self.assertFalse(WatchFeed.objects.filter(watch_id=watch_id).exists())

    def test_turning_on_with_a_new_feed_set_starts_every_feed_from_now(self) -> None:
        # One PATCH that resumes and changes feeds: the feed set is written
        # first, then the resume moves every cursor to now, a kept feed's too
        # (catching up on what came while paused is a backfill, as for any resume).
        kept, added = self._feed("kept"), self._feed("added")
        watch_id = self._create([LOG], feed_ids=[str(kept.id)]).json()["id"]
        self.client.patch(f"/v1/watches/{watch_id}", {"is_active": False}, format="json")
        WatchFeed.objects.filter(watch_id=watch_id, feed_id=kept.id).update(last_item_id="01OLD")
        kept_head, added_head = self._item(kept, "k1"), self._item(added, "a1")
        resp = self.client.patch(
            f"/v1/watches/{watch_id}", {"is_active": True, "feed_ids": [str(kept.id), str(added.id)]}, format="json"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        cursors = dict(WatchFeed.objects.filter(watch_id=watch_id).values_list("feed_id", "last_item_id"))
        self.assertEqual(cursors, {str(kept.id): kept_head, str(added.id): added_head})
        self.assertTrue(Watch.objects.get(id=watch_id).is_active)

    def test_a_feed_deleted_after_the_check_is_refused_under_feed_ids(self) -> None:
        watch_id = self._create([LOG]).json()["id"]
        gone = str(ulid.ulid())
        # The check passes (the feed "exists"), then the save finds it gone.
        with mock.patch("feeds.services.FeedService.existing_ids", return_value={gone}):
            resp = self.client.patch(f"/v1/watches/{watch_id}", {"feed_ids": [gone], "name": "x"}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("feed_ids", resp.json())
        # Nothing saved: one transaction.
        self.assertEqual(Watch.objects.get(id=watch_id).name, "w")

    def test_patch_refusals(self) -> None:
        watch_id = self._create([LOG]).json()["id"]
        other = Feed.objects.create(account_id="01OTHERACCOUNT0000000000AB", user_id="u", kind="x", name="o")
        for body, key in (
            ({}, "__root__"),
            ({"name": "   "}, "name"),
            ({"feed_ids": [str(other.id)]}, "feed_ids"),
            # Postgres can't store a NUL: a 400 under the field, as create says, not a 500.
            ({"name": "a\x00b"}, "name"),
            ({"feed_ids": ["01\x00"]}, "feed_ids[0]"),
        ):
            with self.subTest(body=body):
                resp = self.client.patch(f"/v1/watches/{watch_id}", body, format="json")
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertIn(key, resp.json())
