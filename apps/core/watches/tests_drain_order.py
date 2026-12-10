"""The order the drain claims in: watch by watch, the watch with the oldest
due work first, oldest first within a watch, a share of each watch's runs per
round (so one watch's backlog can't fill a pass), a failure waiting out its
backoff (so a pass tries it once),
and a pass that ends instead of spinning when there's nothing it can claim."""

import importlib
import re
from datetime import timedelta
from unittest import mock

from django.apps import apps as django_apps
from django.conf import settings
from django.core.management import call_command
from django.db.models import Q
from django.test import TestCase, override_settings
from django.utils import timezone

from openmagpie_schema.watch_enums import WatchActionRunState
from watches import run_messages
from watches.actions.log import LogAction
from watches.actions.protocol import ActionResult
from watches.models import Watch, WatchAction, WatchActionDigestWindow, WatchActionRun
from watches.operations.drain import WatchDrainOperation
from watches.services import WatchActionRunService
from watches.services.runs import _drain
from watches.services.runs._common import _CLAIMABLE
from watches.tests_paused_watch import _WatchRunHarness


class DrainOrderTests(_WatchRunHarness, TestCase):
    def _watch(self) -> tuple[Watch, WatchAction]:
        watch, (step,) = self._chain(1)
        return watch, step

    def _run(self, watch: Watch, step: WatchAction, minutes_ago: int, state: str = "pending") -> str:
        return str(self._queued(watch, step, state=state, minutes_ago=minutes_ago).id)

    def _claim_order(self, at=None) -> list[str]:
        return [str(r.id) for r in WatchActionRunService.Global.claim_due(now=at or self.now)]

    def test_oldest_work_first_and_a_share_per_watch_per_round(self) -> None:
        quiet, quiet_step = self._watch()  # created first, so id order alone would put it first
        busy, busy_step = self._watch()
        b1, b2, b3 = (self._run(busy, busy_step, m) for m in (30, 20, 10))  # oldest work
        q1 = self._run(quiet, quiet_step, 15)
        with mock.patch.object(_drain, "_PER_WATCH", 2):
            order = self._claim_order()
        # Round 1: the busy watch (oldest work) gives its share, oldest first,
        # then the quiet one; round 2: the rest of the busy watch.
        self.assertEqual(order, [b1, b2, q1, b3])

    def test_a_paused_watch_with_older_work_never_takes_a_rounds_place(self) -> None:
        # Only active watches are asked for work: a paused one with the oldest
        # queue can't fill a round (here a round of one watch) and end the
        # pass before the active watch behind it is reached.
        paused, paused_step = self._watch()
        active, active_step = self._watch()
        self._run(paused, paused_step, 60)
        mine = self._run(active, active_step, 5)
        self.wsvc.set_active(paused, is_active=False)
        with mock.patch.object(_drain, "_WATCH_BATCH", 1):
            self.assertEqual(self._claim_order(), [mine])

    def test_a_digest_steps_runs_are_left_to_the_flush_and_the_pass_ends(self) -> None:
        watch, step = self._watch()
        self._run(watch, step, 5)
        WatchActionDigestWindow.objects.create(account_id=self.account_id, action_id=str(step.id))
        # Its only queued runs are the window's: no work for the drain, and the
        # pass ends rather than picking the watch again and again.
        self.assertEqual(self._claim_order(), [])

    @override_settings(WATCH_RUN_RETRY_BACKOFF_SECONDS=60)
    def test_a_transient_failure_waits_out_its_backoff(self) -> None:
        watch, step = self._watch()
        run_id = self._run(watch, step, 5)
        (claimed,) = WatchActionRunService.Global.claim_due(now=self.now)
        transient = ActionResult(state=WatchActionRunState.FAILED, error="down")
        with mock.patch.object(LogAction, "run", return_value=transient):
            WatchDrainOperation(claimed, now=self.now).run()
        retry = WatchActionRun.objects.get(id=run_id)
        assert retry.scheduled_at is not None
        self.assertEqual(retry.state, "failed")
        self.assertGreaterEqual(retry.scheduled_at, self.now + timedelta(seconds=60))
        # Not again in this pass, nor before its time: then, it's due.
        self.assertEqual(self._claim_order(), [])
        self.assertEqual(self._claim_order(retry.scheduled_at - timedelta(seconds=1)), [])
        self.assertEqual(self._claim_order(retry.scheduled_at), [run_id])

    @override_settings(WATCH_RUN_RETRY_BACKOFF_SECONDS=60)
    def test_the_backoff_counts_from_the_failure_not_the_pass_start(self) -> None:
        # A long pass: it started 30 minutes ago and this run fails now. Its
        # retry is a minute from now, not a minute after the pass began
        # (already past, so the next pass would hit the destination at once).
        watch, step = self._watch()
        run_id = self._run(watch, step, 40)
        pass_start = timezone.now() - timedelta(minutes=30)
        (claimed,) = WatchActionRunService.Global.claim_due(now=pass_start)
        transient = ActionResult(state=WatchActionRunState.FAILED, error="down")
        before = timezone.now()
        with mock.patch.object(LogAction, "run", return_value=transient):
            WatchDrainOperation(claimed, now=pass_start).run()
        scheduled = WatchActionRun.objects.get(id=run_id).scheduled_at
        assert scheduled is not None
        self.assertGreaterEqual(scheduled, before + timedelta(seconds=60))

    @override_settings(WATCH_RUN_RETRY_BACKOFF_SECONDS=60)
    def test_a_pass_tries_a_failing_run_once(self) -> None:
        # The whole pass, as the drain command runs it: a run that fails is
        # pushed past the pass's time, so the pass doesn't try it again.
        watch, step = self._watch()
        self._run(watch, step, 5)
        transient = ActionResult(state=WatchActionRunState.FAILED, error="down")
        with mock.patch.object(LogAction, "run", return_value=transient) as attempt:
            for run in WatchActionRunService.Global.claim_due(now=self.now):
                WatchDrainOperation(run, now=self.now).run()
        self.assertEqual(attempt.call_count, 1)

    @override_settings(WATCH_RUN_RETRY_BACKOFF_SECONDS=60)
    def test_a_stalled_run_is_retried_after_its_backoff(self) -> None:
        watch, step = self._watch()
        run_id = self._run(watch, step, 5, state="running")
        stale = self.now - timedelta(seconds=settings.WATCH_RUN_STALE_SECONDS + 1)
        WatchActionRun.objects.filter(id=run_id).update(attempts=2, started_at=stale)
        WatchActionRunService.Global.reap_stale(now=self.now)
        reset = WatchActionRun.objects.get(id=run_id)
        retry = self.now + timedelta(seconds=120)  # 2 attempts used
        self.assertEqual((reset.state, reset.scheduled_at), ("failed", retry))
        self.assertEqual(self._claim_order(retry - timedelta(seconds=1)), [])
        self.assertEqual(self._claim_order(retry), [run_id])

    def test_a_run_claimed_late_in_a_long_pass_isnt_stale_on_arrival(self) -> None:
        # A pass that started longer ago than the stale limit claims a run now:
        # another pass's reaper must not take it as stalled and run it again.
        watch, step = self._watch()
        run_id = self._run(watch, step, 60)
        pass_start = timezone.now() - timedelta(seconds=settings.WATCH_RUN_STALE_SECONDS + 60)
        (claimed,) = WatchActionRunService.Global.claim_due(now=pass_start)
        self.assertEqual(str(claimed.id), run_id)
        WatchActionRunService.Global.reap_stale(now=timezone.now())
        self.assertEqual(WatchActionRun.objects.get(id=run_id).state, "running")
        # Finished at the real time too, so it never reads as done before it started.
        WatchDrainOperation(claimed, now=pass_start).run()
        done = WatchActionRun.objects.get(id=run_id)
        assert done.completed_at is not None and done.started_at is not None
        self.assertGreaterEqual(done.completed_at, done.started_at)

    def test_a_run_deleted_after_its_claim_is_skipped_not_raised(self) -> None:
        # Its watch deleted between the claim and the read: the pass goes on
        # to the next run instead of ending for every watch.
        watch, step = self._watch()
        gone, kept = self._run(watch, step, 5), self._run(watch, step, 4)
        real_filter = WatchActionRun.objects.filter

        def deleted_first(*args, **kwargs):
            if kwargs == {"id": gone}:
                real_filter(id=gone).delete()
            return real_filter(*args, **kwargs)

        with mock.patch.object(WatchActionRun.objects, "filter", side_effect=deleted_first):
            self.assertEqual(self._claim_order(), [kept])

    def test_a_pass_ends_when_every_claim_is_lost(self) -> None:
        # As when another drain took the runs first: the round claims nothing,
        # so the pass ends instead of asking for the same watch forever.
        watch, step = self._watch()
        self._run(watch, step, 5)
        with mock.patch.object(_drain, "_watch_on", return_value=Q(pk__in=[])):
            self.assertEqual(self._claim_order(), [])

    def test_count_due_matches_what_a_pass_claims(self) -> None:
        on, on_step = self._watch()
        off, off_step = self._watch()
        self._run(on, on_step, 5)
        self._run(on, on_step, 4)
        self._run(off, off_step, 5)
        self.wsvc.set_active(off, is_active=False)
        self.assertEqual(WatchActionRunService.Global.count_due(now=self.now), 2)
        self.assertEqual(len(self._claim_order()), 2)

    def test_the_drain_index_covers_exactly_what_the_drain_can_claim(self) -> None:
        # The planner only uses a partial index whose condition the query
        # implies: if the drain's claimable states and the index's drift
        # apart, the drain silently falls back to a scan. Held together here.
        index = next(i for i in WatchActionRun._meta.indexes if i.name == "watchrun_watch_due_idx")
        assert index.condition is not None
        condition = dict(index.condition.children)
        self.assertEqual(set(condition["state__in"]), set(_CLAIMABLE))
        self.assertIs(condition["completed_at__isnull"], True)
        # ...and the drain's filter carries the same two conditions.
        where = str(_drain._due(self.now).query)
        self.assertIn('"completed_at" IS NULL', where)
        self.assertIn('"state" IN (', where)

    def test_the_progress_total_keeps_up_with_what_a_pass_queues(self) -> None:
        # A two-step chain: each post's first run queues its second, which the
        # same pass runs, so the total counted at the start is outrun; each
        # checkpoint recounts, so handled never passes the total it shows.
        for verbose in (False, True):  # the minute checkpoints, and a line per run
            with self.subTest(verbose=verbose):
                watch, (first, _) = self._chain(2)
                for minutes in (5, 4, 3):
                    self._run(watch, first, minutes)
                with (
                    mock.patch("watches.management.commands.process_due_runs._CHECKPOINT_SECONDS", 0),
                    self.assertLogs("watches", "INFO") as logs,
                ):
                    # Serial: threads can't see the test's rows.
                    call_command("process_due_runs", concurrency=1, verbose=verbose)
                shown = [tuple(map(int, m)) for line in logs.output for m in re.findall(r"\[(\d+)/(\d+),", line)]
                self.assertTrue(shown)
                self.assertTrue(all(handled <= total for handled, total in shown), shown)
                self.assertEqual(shown[-1], (6, 6))  # 3 posts x 2 steps

    def test_a_run_another_pass_tried_meanwhile_is_not_taken_again(self) -> None:
        # Read, then claimed later: in between another pass ran it and it
        # failed again (same state, one more attempt, a later retry time).
        # The claim is keyed on what it read, so it's lost, not retried early.
        watch, step = self._watch()
        first = self._run(watch, step, 5)
        second = self._run(watch, step, 4, state="failed")  # due for its retry
        WatchActionRun.objects.filter(id=second).update(attempts=1)
        claims = WatchActionRunService.Global.claim_due(now=self.now)
        self.assertEqual(str(next(claims).id), first)  # the share (both runs) is read
        WatchActionRun.objects.filter(id=second).update(attempts=2, scheduled_at=self.now + timedelta(seconds=60))
        self.assertEqual([str(r.id) for r in claims], [])
        self.assertEqual(WatchActionRun.objects.get(id=second).state, "failed")

    def test_old_retry_messages_are_rewritten_to_the_cause(self) -> None:
        # Migration 0016: a retry still coming keeps only its cause; a finished
        # run keeps what it recorded.
        cleanup = importlib.import_module("watches.migrations.0016_cause_only_retry_messages")
        watch, step = self._watch()
        old = "A temporary problem occurred while running this action; it will be retried."
        retrying = self._run(watch, step, 5, state="failed")
        finished = self._run(watch, step, 4, state="failed")
        WatchActionRun.objects.filter(id=retrying).update(error=old)
        WatchActionRun.objects.filter(id=finished).update(error=old, completed_at=self.now)
        cleanup._cause_only(django_apps, None)
        self.assertEqual(WatchActionRun.objects.get(id=retrying).error, run_messages.TRANSIENT)
        self.assertEqual(WatchActionRun.objects.get(id=finished).error, old)
