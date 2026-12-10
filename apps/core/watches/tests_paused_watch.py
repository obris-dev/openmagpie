"""A paused watch runs nothing: the drain claims only runs whose watch is on,
and the digest flush only visits windows whose watch is on. Runs keep their
state while paused (pending, a failure waiting to retry) and simply wait;
resuming the watch is all it takes for them to go again. Other watches are
never held up."""

from datetime import timedelta
from io import StringIO
from typing import Any
from unittest import mock

import ulid
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from feeds.models import FeedItem
from openmagpie_schema.watch import build_watch_action_input
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.actions.log import LogAction
from watches.actions.protocol import ActionResult
from watches.models import Watch, WatchAction, WatchActionDigestWindow, WatchActionRun
from watches.operations.drain import WatchDrainOperation
from watches.services import WatchActionRunService, WatchDigestWindowService, WatchService
from watches.tests_digest import _DigestHarness

_LOG = build_watch_action_input(kind="log", config={"prefix": "[p]"})
_CLAIM = WatchActionRunService.Global.claim_due


class _WatchRunHarness:
    """A watch of log steps and its runs, for the drain's tests (this file and
    tests_drain_order reuse it): an account's watch service, a fixed `now`, a
    chain, and a run with its own feed item."""

    def setUp(self) -> None:
        self.account_id = ulid.ulid()
        self.wsvc = WatchService(account_id=self.account_id)
        self.now = timezone.now()

    def _chain(self, steps: int) -> tuple[Watch, list[WatchAction]]:
        watch = self.wsvc.create(user_id=ulid.ulid(), name="w", feed_ids=[], actions=[_LOG] * steps)
        return watch, list(WatchAction.objects.filter(path_id=watch.initial_path_id).order_by("rank"))

    def _queued(
        self, watch: Watch, action: WatchAction, *, state: str = "pending", minutes_ago: int = 0, **fields: object
    ) -> WatchActionRun:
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
            scheduled_at=self.now - timedelta(minutes=minutes_ago),
            **fields,
        )


class PausedWatchTests(_WatchRunHarness, TestCase):
    def _watch(self) -> tuple[Watch, list[WatchAction]]:
        return self._chain(2)

    def _run(self, watch: Watch, action: WatchAction, state: str = "pending", **fields: Any) -> WatchActionRun:
        return self._queued(watch, action, state=state, **fields)

    def _claimed_ids(self, at=None) -> set[str]:
        return {str(run.id) for run in _CLAIM(now=at or self.now)}

    def test_a_paused_watch_drains_nothing_and_holds_no_one_else_up(self) -> None:
        paused, (p_step, _) = self._watch()
        other, (o_step, _) = self._watch()
        held = self._run(paused, p_step)
        free = self._run(other, o_step)
        self.wsvc.set_active(paused, is_active=False)

        self.assertEqual(self._claimed_ids(), {str(free.id)})
        held.refresh_from_db()
        self.assertEqual(held.state, "pending")  # left as it was, just not claimed

        self.wsvc.set_active(paused, is_active=True)
        self.assertEqual(self._claimed_ids(), {str(held.id)})

    def test_a_pause_landing_mid_pass_stops_the_rest_of_the_pass(self) -> None:
        # The claim re-checks the watch, so a pause committed after the drain
        # read its candidates still stops the runs it hasn't claimed yet.
        watch, (step, _) = self._watch()
        first, second = self._run(watch, step), self._run(watch, step)
        claims = _CLAIM(now=self.now)
        took = next(claims)
        self.wsvc.set_active(watch, is_active=False)
        self.assertEqual(list(claims), [])
        left = second if str(took.id) == str(first.id) else first
        left.refresh_from_db()
        self.assertEqual(left.state, "pending")

    def test_a_run_running_at_pause_finishes_and_its_next_step_waits(self) -> None:
        watch, (first, second) = self._watch()
        run = self._run(watch, first)
        (claimed,) = _CLAIM(now=self.now)
        self.wsvc.set_active(watch, is_active=False)

        WatchDrainOperation(claimed, now=self.now).run()
        run.refresh_from_db()
        self.assertEqual(run.state, "succeeded")  # in flight, so it finished
        nxt = WatchActionRun.objects.get(action_id=str(second.id), feed_item_id=run.feed_item_id)
        self.assertEqual(nxt.state, "pending")
        self.assertEqual(self._claimed_ids(), set())  # but it waits for the watch

    @override_settings(WATCH_RUN_RETRY_BACKOFF_SECONDS=60)
    def test_a_run_failing_while_paused_retries_only_after_resume(self) -> None:
        watch, (step, _) = self._watch()
        run = self._run(watch, step)
        (claimed,) = _CLAIM(now=self.now)
        self.wsvc.set_active(watch, is_active=False)

        transient = ActionResult(state=WatchActionRunState.FAILED, error="down")
        with mock.patch.object(LogAction, "run", return_value=transient):
            WatchDrainOperation(claimed, now=self.now).run()
        run.refresh_from_db()
        self.assertEqual((run.state, run.completed_at), ("failed", None))
        retry_time = run.scheduled_at  # its backoff
        self.assertEqual(self._claimed_ids(retry_time), set())  # its retry is due, but the watch is paused

        self.wsvc.set_active(watch, is_active=True)
        self.assertEqual(self._claimed_ids(retry_time), {str(run.id)})

    def test_a_stalled_run_of_a_paused_watch_waits_for_its_retry(self) -> None:
        watch, (step, _) = self._watch()
        stale_at = self.now - timedelta(seconds=settings.WATCH_RUN_STALE_SECONDS + 1)
        stalled = self._run(watch, step, "running", attempts=1, started_at=stale_at)
        self.wsvc.set_active(watch, is_active=False)

        WatchActionRunService.Global.reap_stale(now=self.now)
        stalled.refresh_from_db()
        self.assertEqual((stalled.state, stalled.attempts), ("failed", 1))
        # At its retry time only the pause holds it; resumed, it's claimed.
        self.assertEqual(self._claimed_ids(stalled.scheduled_at), set())
        self.wsvc.set_active(watch, is_active=True)
        self.assertEqual(self._claimed_ids(stalled.scheduled_at), {str(stalled.id)})

    def test_count_due_leaves_out_a_paused_watch(self) -> None:
        watch, (step, _) = self._watch()
        self._run(watch, step)
        self.wsvc.set_active(watch, is_active=False)
        self.assertEqual(WatchActionRunService.Global.count_due(now=self.now), 0)


class PausedDigestTests(_DigestHarness, TestCase):
    def test_a_paused_digest_waits_in_its_window_and_goes_out_as_one_after_resume(self) -> None:
        now = timezone.now()
        watch, digest, window = self._digest_window_with_items(3, now=now)
        self.wsvc.set_active(watch, is_active=False)
        after_close = window.close_at + timedelta(seconds=1)

        self._flush_due(after_close)  # skipped while paused
        self.assertEqual(self._count(str(digest.id), "pending"), 3)
        window.refresh_from_db()
        self.assertIsNotNone(window.close_at)  # still open and due

        self.wsvc.set_active(watch, is_active=True)
        self._drain(after_close)  # the drain still leaves a digest's runs alone
        with mock.patch.object(LogAction, "run", wraps=LogAction().run) as emit:
            self._flush_due(after_close)
        self.assertEqual(emit.call_count, 1)
        self.assertEqual(len(emit.call_args.kwargs["items"]), 3)
        self.assertEqual(self._count(str(digest.id), "succeeded"), 3)

    def test_a_watch_paused_during_a_flush_pass_has_its_window_held(self) -> None:
        # The pass reads its due list once; a pause landing after that (while
        # earlier windows send) still stops this window before it starts.
        now = timezone.now()
        watch, digest, window = self._digest_window_with_items(3, now=now)
        WatchActionDigestWindow.objects.filter(id=window.id).update(close_at=now - timedelta(seconds=1))  # due
        listed = list(WatchDigestWindowService.Global.iter_due())
        self.wsvc.set_active(watch, is_active=False)

        with (
            mock.patch.object(WatchDigestWindowService.Global, "iter_due", return_value=iter(listed)),
            mock.patch.object(LogAction, "run", wraps=LogAction().run) as emit,
        ):
            call_command("process_due_digests", quiet=True, stdout=StringIO())
        self.assertEqual(emit.call_count, 0)
        self.assertEqual(self._count(str(digest.id), "pending"), 3)
        self.assertIsNotNone(WatchActionDigestWindow.objects.get(id=window.id).close_at)  # left open

        self.wsvc.set_active(watch, is_active=True)
        with mock.patch.object(LogAction, "run", wraps=LogAction().run) as emit:
            call_command("process_due_digests", quiet=True, stdout=StringIO())
        self.assertEqual(emit.call_count, 1)  # the held batch, as one
        self.assertEqual(self._count(str(digest.id), "succeeded"), 3)

    def test_a_window_whose_step_is_gone_is_still_settled(self) -> None:
        # The watch check can't find a watch for a removed step; the window
        # stays in the flush's list so its runs are settled, not stranded.
        now = timezone.now()
        _, digest, window = self._digest_window_with_items(2, now=now)
        WatchAction.objects.filter(id=digest.id).delete()
        self._flush_due(window.close_at + timedelta(seconds=1))
        self.assertEqual(self._count(str(digest.id), "errored"), 2)
