"""A paused watch holds its queue: pausing moves its queued runs to `paused`,
which neither the drain nor the digest flush picks up, and resuming moves them
back. A run already running finishes; anything queued for the watch while it's
paused (the next step, a backfill, a reaped run) starts held."""

import functools
from datetime import timedelta

import ulid
from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from feeds.models import FeedItem
from openmagpie_schema.watch import build_watch_action_input
from openmagpie_schema.watch_enums import WatchActionRunState
from watches import run_messages
from watches.models import Watch, WatchAction, WatchActionDigestWindow, WatchActionRun
from watches.operations.drain import WatchDrainOperation
from watches.services import WatchActionRunService, WatchService
from watches.tests_digest import _DigestHarness

_LOG = build_watch_action_input(kind="log", config={"prefix": "[p]"})


class _PauseHarness:
    def setUp(self) -> None:
        self.account_id = ulid.ulid()
        self.wsvc = WatchService(account_id=self.account_id)
        self.run_svc = WatchActionRunService(account_id=self.account_id)
        self.now = timezone.now()

    def _watch(self, steps: int = 2) -> tuple[Watch, list[WatchAction]]:
        watch = self.wsvc.create(user_id=ulid.ulid(), name="w", feed_ids=[], actions=[_LOG] * steps)
        return watch, list(WatchAction.objects.filter(path_id=watch.initial_path_id).order_by("rank"))

    def _run(self, watch: Watch, action: WatchAction, state: str, **fields: object) -> WatchActionRun:
        item = FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=ulid.ulid(),
            source_kind="x",
            external_id=ulid.ulid(),
            source_label="x",
            occurred_at=self.now,
            data={"title": "t"},
        )
        return WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=str(watch.id),
            action_id=str(action.id),
            kind=str(action.kind),
            feed_item_id=str(item.id),
            state=state,
            scheduled_at=self.now,
            **fields,
        )

    def _state(self, run: WatchActionRun) -> str:
        run.refresh_from_db()
        return str(run.state)

    def _drain(self) -> None:
        for run in WatchActionRunService.Global.claim_due(now=self.now):
            WatchDrainOperation(run, now=self.now).run()


class PauseQueueTests(_PauseHarness, TestCase):
    def test_pause_holds_the_queue_and_resume_releases_it_as_it_was(self) -> None:
        watch, (step, _) = self._watch()
        max_attempts = settings.WATCH_RUN_MAX_ATTEMPTS
        queued = self._run(watch, step, "pending")
        retrying = self._run(watch, step, "failed", attempts=1, error="Engine timed out")
        running = self._run(watch, step, "running", attempts=1)
        done = self._run(watch, step, "succeeded", completed_at=self.now)
        gave_up = self._run(watch, step, "failed", attempts=max_attempts, completed_at=self.now)

        self.wsvc.set_active(watch, is_active=False)
        self.assertEqual(
            [self._state(r) for r in (queued, retrying, running, done, gave_up)],
            ["paused", "paused", "running", "succeeded", "failed"],
        )

        self.wsvc.set_active(watch, is_active=True)
        self.assertEqual([self._state(r) for r in (queued, retrying)], ["pending", "pending"])
        # Attempts, error and when it's due are kept: the cap and the order hold.
        self.assertEqual((retrying.attempts, retrying.error, retrying.scheduled_at), (1, "Engine timed out", self.now))

    def test_a_paused_watch_drains_nothing_and_holds_no_one_else_up(self) -> None:
        paused, (p_step, _) = self._watch()
        other, (o_step, _) = self._watch()
        held = self._run(paused, p_step, "pending")
        free = self._run(other, o_step, "pending")
        self.wsvc.set_active(paused, is_active=False)

        self._drain()
        self.assertEqual((self._state(held), self._state(free)), ("paused", "succeeded"))

    def test_a_run_running_at_pause_finishes_and_queues_its_next_step_held(self) -> None:
        watch, (first, second) = self._watch()
        run = self._run(watch, first, "pending")
        (claimed,) = WatchActionRunService.Global.claim_due(now=self.now)  # running now
        self.wsvc.set_active(watch, is_active=False)

        WatchDrainOperation(claimed, now=self.now).run()
        self.assertEqual(self._state(run), "succeeded")
        nxt = WatchActionRun.objects.get(action_id=str(second.id), feed_item_id=run.feed_item_id)
        self.assertEqual(nxt.state, "paused")

    def test_runs_queued_for_a_paused_watch_start_held(self) -> None:
        # The trigger and a backfill queue through enqueue_many with the
        # watch's queue_state.
        watch, (step, _) = self._watch()
        item = self._run(watch, step, "succeeded", completed_at=self.now)  # just for an item id
        self.wsvc.set_active(watch, is_active=False)
        self.run_svc.enqueue_many(
            watch_id=str(watch.id),
            action_id=str(step.id),
            kind=str(step.kind),
            feed_item_ids=[ulid.ulid(), str(item.feed_item_id)],
            scheduled_at=self.now,
            queue_state=functools.partial(self.wsvc.queue_state, str(watch.id)),
        )
        new = WatchActionRun.objects.filter(action_id=str(step.id)).exclude(id=item.id)
        self.assertEqual([r.state for r in new], ["paused"])
        self.assertEqual(self.wsvc.queue_state(str(watch.id)), WatchActionRunState.PAUSED)

    def test_a_stalled_run_of_a_paused_watch_is_held_not_retried(self) -> None:
        watch, (step, _) = self._watch()
        stale_at = self.now - timedelta(seconds=settings.WATCH_RUN_STALE_SECONDS + 1)
        stalled = self._run(watch, step, "running", attempts=1, started_at=stale_at)
        self.wsvc.set_active(watch, is_active=False)

        WatchActionRunService.Global.reap_stale(now=self.now)
        self.assertEqual(self._state(stalled), "paused")
        self.assertEqual((stalled.attempts, stalled.error), (1, run_messages.TIMED_OUT_HELD))

    def test_an_edit_that_turns_the_watch_off_and_on_holds_and_releases(self) -> None:
        watch, (step,) = self._watch(steps=1)
        queued = self._run(watch, step, "pending")
        keep = [build_watch_action_input(kind="log", config={"prefix": "[p]"}, id=str(step.id))]
        self.wsvc.update(watch, name="w", is_active=False, feed_ids=[], actions=keep)
        self.assertEqual(self._state(queued), "paused")
        self.wsvc.update(watch, name="w", is_active=True, feed_ids=[], actions=keep)
        self.assertEqual(self._state(queued), "pending")

    def test_the_step_summary_counts_held_runs(self) -> None:
        watch, (step, _) = self._watch()
        self._run(watch, step, "pending")
        self.wsvc.set_active(watch, is_active=False)
        summary = self.run_svc.summary_for_action(str(step.id), since=self.now - timedelta(days=7))
        self.assertEqual((summary.pending, summary.paused), (0, 1))


class PausedDigestTests(_DigestHarness, TestCase):
    def test_a_paused_digest_keeps_its_window_and_goes_out_as_one_after_resume(self) -> None:
        now = timezone.now()
        watch, digest, window = self._digest_window_with_items(3, now=now)
        self.wsvc.set_active(watch, is_active=False)
        after_close = window.close_at + timedelta(seconds=1)

        self._flush_due(after_close)  # nothing to send while paused
        self.assertEqual(self._count(str(digest.id), "paused"), 3)
        window.refresh_from_db()
        self.assertIsNotNone(window.close_at)  # still open: its batch is waiting

        self.wsvc.set_active(watch, is_active=True)
        self._drain(after_close)  # the drain leaves a digest's runs alone
        self.assertEqual(self._count(str(digest.id), "pending"), 3)
        self._flush_due(after_close)
        self.assertEqual(self._count(str(digest.id), "succeeded"), 3)
        self.assertEqual(WatchActionDigestWindow.objects.get(id=window.id).close_at, None)
