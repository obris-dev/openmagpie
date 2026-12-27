"""A change to a watch (`WatchChangeOperation`, through the PATCH): a start
on its own turns on and queues nothing; with `occurred_since` its first step is
also queued over its feeds' items from that long ago up to the start, as one
backfill job, by the request that turned it on; a refused start changes
nothing."""

from datetime import timedelta

import ulid
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch import WatchChangeInput
from watches.models import Watch, WatchAction, WatchActionBackfill, WatchActionRun
from watches.operations.backfill import WatchBackfillOperation
from watches.operations.change import WatchAlreadyRunningError, WatchChangeOperation
from watches.services import WatchService

LOG = [{"kind": "log", "config": {"prefix": "[A]"}}]


class ChangeTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="recent@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert account_id is not None
        self.account_id = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def _watch(self, actions=LOG, feed_ids=()) -> str:
        body = {"name": "w", "feed_ids": list(feed_ids), "actions": actions, "is_active": False}
        created = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        return created.json()["id"]

    def _start(self, watch_id: str, **body):
        return self.client.patch(f"/v1/watches/{watch_id}", {"is_active": True, **body}, format="json")

    def _jobs(self, watch_id: str):
        return WatchActionBackfill.objects.filter(account_id=self.account_id, watch_id=watch_id)

    def test_a_start_with_earlier_posts_turns_on_and_queues_the_first_step(self) -> None:
        watch_id = self._watch(LOG * 2)
        before = timezone.now()
        response = self._start(watch_id, occurred_since="2h")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["is_active"])
        job = self._jobs(watch_id).get()
        first = WatchAction.objects.filter(path_id=Watch.objects.get(id=watch_id).initial_path_id).order_by("rank")[0]
        self.assertEqual(job.target_action_id, str(first.id))
        self.assertTrue(job.source_is_head)
        self.assertFalse(job.replace)
        assert job.occurred_since is not None
        self.assertAlmostEqual(job.occurred_since, before - timedelta(hours=2), delta=timedelta(seconds=5))
        # Up to the start: the cursors take it from there.
        assert job.occurred_until is not None
        self.assertEqual(job.occurred_until - job.occurred_since, timedelta(hours=2))
        self.assertEqual(response.json()["backfill_id"], str(job.id))

    def test_a_plain_start_queues_nothing(self) -> None:
        watch_id = self._watch()
        response = self._start(watch_id)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["backfill_id"])
        self.assertFalse(self._jobs(watch_id).exists())

    def test_a_dry_run_is_refused_not_applied(self) -> None:
        watch_id = self._watch()
        for url, body in (
            (f"/v1/watches/{watch_id}?dry_run=true", {"is_active": True, "occurred_since": "2h"}),
            (f"/v1/watches/{watch_id}", {"is_active": True, "dry_run": True}),
        ):
            with self.subTest(url=url, body=body):
                response = self.client.patch(url, body, format="json")
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(
                    response.json(), {"detail": "This change can't be previewed. Send it without dry_run."}
                )
        self.assertFalse(Watch.objects.get(id=watch_id).is_active)
        self.assertFalse(self._jobs(watch_id).exists())

    def test_a_body_dry_run_that_is_not_true_is_no_dry_run(self) -> None:
        # A body's dry_run is a JSON bool: false, or a string, asks for none.
        watch_id = self._watch()
        for dry_run in (False, "true"):
            with self.subTest(dry_run=dry_run):
                self.client.patch(f"/v1/watches/{watch_id}", {"is_active": False}, format="json")
                response = self._start(watch_id, dry_run=dry_run)
                self.assertEqual(response.status_code, 200, response.content)
                self.assertTrue(Watch.objects.get(id=watch_id).is_active)

    def test_more_than_a_day_back_is_refused_and_the_watch_stays_paused(self) -> None:
        watch_id = self._watch()
        response = self._start(watch_id, occurred_since="25h")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["occurred_since"], ["Choose up to 24 hours."])
        self.assertFalse(Watch.objects.get(id=watch_id).is_active)
        self.assertFalse(self._jobs(watch_id).exists())
        self.assertEqual(self._start(watch_id, occurred_since="1440m").status_code, 200)

    def test_a_day_is_a_duration_too(self) -> None:
        watch_id = self._watch()
        self.assertEqual(self._start(watch_id, occurred_since="1d").status_code, 200)

    def test_a_value_that_is_not_a_duration_up_to_a_day_is_refused_under_its_field(self) -> None:
        watch_id = self._watch()
        for bad in ("2w", "0h", "30s", "h", "-1h", "99999999999h"):
            with self.subTest(bad=bad):
                response = self._start(watch_id, occurred_since=bad)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("occurred_since", response.json())
        self.assertFalse(self._jobs(watch_id).exists())

    def test_a_watch_with_no_steps_is_refused(self) -> None:
        watch_id = self._watch([])
        response = self._start(watch_id, occurred_since="1h")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "Add a step first."})
        self.assertFalse(Watch.objects.get(id=watch_id).is_active)

    def test_a_running_watch_is_a_conflict(self) -> None:
        watch_id = self._watch()
        self._start(watch_id)
        response = self._start(watch_id, occurred_since="1h", name="renamed")
        self.assertEqual(response.status_code, 409)
        self.assertIn("already running", response.json()["detail"])
        self.assertFalse(self._jobs(watch_id).exists())
        self.assertEqual(Watch.objects.get(id=watch_id).name, "w")

    def test_a_start_another_start_beat_queues_nothing(self) -> None:
        # Read paused, then turned on by another request before this one writes.
        watch_id = self._watch()
        stale = WatchService(account_id=self.account_id).get(watch_id)
        self.assertEqual(self._start(watch_id).status_code, 200)
        change = WatchChangeInput(is_active=True, occurred_since="1h", name="renamed")
        with self.assertRaises(WatchAlreadyRunningError):
            WatchChangeOperation(stale, change).run()
        self.assertFalse(self._jobs(watch_id).exists())
        self.assertEqual(Watch.objects.get(id=watch_id).name, "w")

    def test_a_watch_paused_after_the_request_read_it_is_started(self) -> None:
        # Read running, then paused by another request before this one writes.
        watch_id = self._watch()
        self.assertEqual(self._start(watch_id).status_code, 200)
        stale = WatchService(account_id=self.account_id).get(watch_id)
        self.assertEqual(
            self.client.patch(f"/v1/watches/{watch_id}", {"is_active": False}, format="json").status_code, 200
        )
        result = WatchChangeOperation(stale, WatchChangeInput(is_active=True, occurred_since="1h")).run()
        self.assertIsNotNone(result.backfill)
        self.assertTrue(Watch.objects.get(id=watch_id).is_active)
        self.assertEqual(self._jobs(watch_id).count(), 1)

    def test_occurred_since_only_goes_with_a_start(self) -> None:
        watch_id = self._watch()
        for body in ({"occurred_since": "1h"}, {"is_active": False, "occurred_since": "1h"}):
            with self.subTest(body=body):
                response = self.client.patch(f"/v1/watches/{watch_id}", body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"occurred_since": ["Send it with is_active: true."]})
        self.assertFalse(WatchService(account_id=self.account_id).get(watch_id).is_active)

    def test_a_start_runs_the_unjudged_items_in_its_window_only(self) -> None:
        feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="F")
        watch_id = self._watch(feed_ids=[str(feed.id)])
        first_id = self.client.get(f"/v1/watches/{watch_id}").json()["actions"][0]["id"]
        now = timezone.now()
        judged, unseen, too_old = (
            FeedItem.objects.create(
                account_id=self.account_id,
                feed_id=feed.id,
                source_kind="rss",
                external_id=ulid.ulid(),
                source_label="X",
                data={"title": "t", "kind": "rss"},
                occurred_at=now - ago,
            )
            for ago in (timedelta(minutes=30), timedelta(minutes=30), timedelta(hours=3))
        )
        WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=watch_id,
            action_id=first_id,
            kind="log",
            feed_item_id=str(judged.id),
            state="succeeded",
            scheduled_at=now,
            completed_at=now,
        )
        # The count the CLI shows before a start (the additive dry run over the
        # same window) leaves out what the first step already ran on and what's
        # older than the window, as the job does.
        preview = self.client.post(
            f"/v1/actions/{first_id}/backfill?dry_run=true",
            {"replace": False, "occurred_since": "1h"},
            format="json",
        )
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.json()["would_enqueue"], 1)
        self.assertEqual(self._start(watch_id, occurred_since="1h").status_code, 200)
        counts = WatchBackfillOperation(self._jobs(watch_id).get()).run()
        assert counts is not None
        self.assertEqual(counts.enqueued, 1)
        runs = WatchActionRun.objects.filter(account_id=self.account_id, action_id=first_id)
        self.assertEqual(runs.filter(feed_item_id=str(judged.id)).count(), 1)
        self.assertEqual(runs.filter(feed_item_id=str(unseen.id)).count(), 1)
        # Published before the hour the start asked for: left out.
        self.assertEqual(runs.filter(feed_item_id=str(too_old.id)).count(), 0)
