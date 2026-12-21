"""Where items enter a watch, through the writers rather than made-up runs: a
run's prior run is blank only when its item has no entry in the watch, so the
trigger's runs enter it, a step's runs never do, and a backfill (of any step,
replace included) enters only items left with no entry (Activity's
"entered")."""

from __future__ import annotations

from datetime import timedelta

import ulid
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from watches.models import WatchAction, WatchActionBackfill, WatchActionRun
from watches.operations.backfill import WatchBackfillOperation
from watches.services.runs import WatchActionRunService

LOG = {"kind": "log", "config": {"prefix": "[A]"}}


class EnteredWritersTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="entered@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        # A first watch to learn the account; the watch under test follows the feed.
        seed = self.client.post("/v1/watches", {"name": "seed", "feed_ids": [], "actions": [LOG]}, format="json")
        self.assertEqual(seed.status_code, 201, seed.content)
        self.account_id = str(WatchAction.objects.get(id=seed.json()["actions"][0]["id"]).account_id)
        self.feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="F")
        resp = self.client.post(
            "/v1/watches", {"name": "w", "feed_ids": [str(self.feed.id)], "actions": [LOG]}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]
        self.head_id = resp.json()["actions"][0]["id"]
        self.svc = WatchActionRunService(account_id=self.account_id)

    def _items(self, n: int) -> list[str]:
        return [
            str(
                FeedItem.objects.create(
                    account_id=self.account_id,
                    feed_id=self.feed.id,
                    source_kind="rss",
                    external_id=ulid.ulid(),
                    source_label="X",
                    data={"title": "t", "kind": "rss"},
                    occurred_at=timezone.now() - timedelta(days=1),
                ).id
            )
            for _ in range(n)
        ]

    def _queue(self, action_id: str, items: list[str], *, prior_action_id: str = "") -> None:
        # As the trigger (no step before) or a later step's backfill would.
        self.svc.enqueue_many(
            watch_id=self.watch_id,
            action_id=action_id,
            kind="log",
            feed_item_ids=items,
            scheduled_at=timezone.now(),
            prior_action_id=prior_action_id,
        )

    def _entries(self) -> dict[str, int]:
        """How many runs with no prior run each item has in the watch."""
        entries: dict[str, int] = {}
        for fid in WatchActionRun.objects.filter(watch_id=self.watch_id, prior_run_id="").values_list(
            "feed_item_id", flat=True
        ):
            entries[str(fid)] = entries.get(str(fid), 0) + 1
        return entries

    def _new_first_step(self) -> str:
        resp = self.client.post(f"/v1/watches/{self.watch_id}/actions", {**LOG, "rank": 0}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()["action"]["id"]

    def _head_backfill(self, action_id: str, *, replace: bool = False) -> None:
        self._backfill(action_id, source="", replace=replace)

    def _backfill(self, action_id: str, *, source: str, replace: bool = False) -> None:
        """A backfill of `action_id` over the watch's items (`source` blank: the
        first step) or over `source`'s passes in the last week."""
        now = timezone.now()
        window = {"completed_since": now - timedelta(days=7)} if source else {"occurred_since": now - timedelta(days=7)}
        job = WatchActionBackfill.objects.create(
            account_id=self.account_id,
            watch_id=self.watch_id,
            target_action_id=action_id,
            source_action_id=source,
            source_is_head=not source,
            kind="log",
            replace=replace,
            state="running",
            scheduled_at=now,
            started_at=now,
            attempts=1,
            **window,
        )
        self.assertIsNotNone(WatchBackfillOperation(job).run())

    def test_the_trigger_enters_items_once_however_often_it_queues_them(self) -> None:
        items = self._items(3)
        self._queue(self.head_id, items)
        self._queue(self.head_id, items)  # a re-scan: idempotent
        self.assertEqual(self._entries(), dict.fromkeys(items, 1))

    def test_a_new_first_step_backfilled_over_items_already_in_the_watch_doesnt_enter_them_again(self) -> None:
        seen, fresh = self._items(2), self._items(1)
        self._queue(self.head_id, seen)
        first_runs = dict(
            WatchActionRun.objects.filter(watch_id=self.watch_id, action_id=self.head_id).values_list(
                "feed_item_id", "id"
            )
        )
        new_head = self._new_first_step()
        WatchActionRun.objects.filter(watch_id=self.watch_id).update(
            created_at=timezone.now() - timedelta(hours=1)  # came in before the backfill
        )
        self._head_backfill(new_head)
        self.assertEqual(self._entries(), dict.fromkeys(seen + fresh, 1))
        backfilled = WatchActionRun.objects.filter(watch_id=self.watch_id, action_id=new_head)
        priors = {str(fid): prior for fid, prior in backfilled.values_list("feed_item_id", "prior_run_id")}
        self.assertEqual({fid: priors[fid] for fid in seen}, {fid: str(first_runs[fid]) for fid in seen})
        self.assertEqual(priors[fresh[0]], "")

    def test_a_later_steps_runs_never_enter(self) -> None:
        items = self._items(2)
        self._queue(self.head_id, items)
        later = self.client.post(f"/v1/watches/{self.watch_id}/actions", LOG, format="json").json()["action"]["id"]
        self._queue(later, items, prior_action_id=self.head_id)
        self.assertEqual(self._entries(), dict.fromkeys(items, 1))

    def test_replacing_the_first_step_enters_its_items_again_when_it_runs(self) -> None:
        # Replace deletes the first step's finished runs and queues them anew:
        # the items have no run left in the watch, so they enter again now.
        items = self._items(1)
        self._queue(self.head_id, items)
        WatchActionRun.objects.filter(watch_id=self.watch_id).update(
            state="succeeded", completed_at=timezone.now(), created_at=timezone.now() - timedelta(days=3)
        )
        self._head_backfill(self.head_id, replace=True)
        entry = WatchActionRun.objects.get(watch_id=self.watch_id, prior_run_id="")
        self.assertGreater(entry.created_at, timezone.now() - timedelta(minutes=1))

    def test_replacing_the_first_step_keeps_one_entry_while_a_later_run_still_waits(self) -> None:
        # Replace deletes only finished runs: the item's entry goes, its later
        # run still waiting (a digest's window, a retry) stays. The requeued
        # first-step run is the item's entry again, not a pointer to that run.
        items = self._items(1)
        self._queue(self.head_id, items)
        later = self.client.post(f"/v1/watches/{self.watch_id}/actions", LOG, format="json").json()["action"]["id"]
        self._queue(later, items, prior_action_id=self.head_id)
        WatchActionRun.objects.filter(watch_id=self.watch_id, action_id=self.head_id).update(
            state="succeeded", completed_at=timezone.now(), created_at=timezone.now() - timedelta(days=3)
        )
        self._head_backfill(self.head_id, replace=True)
        self.assertEqual(self._entries(), {items[0]: 1})
        self.assertTrue(
            WatchActionRun.objects.filter(watch_id=self.watch_id, action_id=later, state="pending").exists()
        )

    def test_replacing_a_later_step_whose_run_was_the_entry_enters_the_item_again(self) -> None:
        # The item entered at the old first step; a new step above it was then
        # backfilled (its run points at that entry). Replacing the old first
        # step, now second, deletes the entry: the requeued run enters the item.
        items = self._items(1)
        self._queue(self.head_id, items)
        new_head = self._new_first_step()
        self._head_backfill(new_head)
        WatchActionRun.objects.filter(watch_id=self.watch_id).update(state="succeeded", completed_at=timezone.now())
        self._backfill(self.head_id, source=new_head, replace=True)
        self.assertEqual(self._entries(), {items[0]: 1})
        requeued = WatchActionRun.objects.get(watch_id=self.watch_id, action_id=self.head_id)
        self.assertEqual(requeued.prior_run_id, "")
