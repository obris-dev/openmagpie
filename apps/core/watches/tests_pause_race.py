"""A pause racing a completion that queues the watch's next step, on two real
connections: whichever commits first, the new run ends up held. The queueing
side locks the watch row (`WatchService.queue_state`), which a pause's UPDATE
of that row waits on, and the other way round."""

import threading
import time
from collections.abc import Callable
from datetime import timedelta

import ulid
from django.conf import settings
from django.db import connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from openmagpie_schema.watch import build_watch_action_input
from watches.models import WatchAction, WatchActionRun
from watches.services import WatchActionRunService, WatchService

# How long the second side gets to reach the lock before the first commits.
_WAIT = 0.3


def _in_thread(work: Callable[[], object]) -> threading.Thread:
    def run() -> None:
        try:
            work()
        finally:
            connection.close()  # each thread has its own connection

    thread = threading.Thread(target=run)
    thread.start()
    return thread


class PauseRaceTests(TransactionTestCase):
    def setUp(self) -> None:
        self.account_id = ulid.ulid()
        self.watch = WatchService(account_id=self.account_id).create(
            user_id=ulid.ulid(),
            name="w",
            feed_ids=[],
            actions=[build_watch_action_input(kind="log", config={"prefix": "[p]"})],
        )
        self.step = WatchAction.objects.get(path_id=self.watch.initial_path_id)

    def _queue_next(self) -> None:
        """What a completion does for the next step (it asks the watch what the
        run starts as, under the watch row's lock)."""
        WatchActionRunService(account_id=self.account_id).enqueue_advance_batch(
            action_id=str(self.step.id),
            kind="log",
            scheduled_at=self.watch.created_at,
            rows=[(str(self.watch.id), ulid.ulid(), ulid.ulid())],
        )

    def _pause(self) -> None:
        WatchService(account_id=self.account_id).set_active(self.watch, is_active=False)

    def _queued(self) -> str:
        return str(WatchActionRun.objects.get(action_id=str(self.step.id)).state)

    def test_a_run_queued_just_before_a_pause_is_held_by_it(self) -> None:
        holding, commit = threading.Event(), threading.Event()

        def completion() -> None:
            with transaction.atomic():
                self._queue_next()
                holding.set()
                commit.wait(5)

        first = _in_thread(completion)
        holding.wait(5)
        second = _in_thread(self._pause)  # waits on the watch row
        time.sleep(_WAIT)
        commit.set()
        first.join(5)
        second.join(5)
        self.assertEqual(self._queued(), "paused")

    def test_a_run_queued_just_after_a_pause_starts_held(self) -> None:
        holding, commit = threading.Event(), threading.Event()

        def pause() -> None:
            with transaction.atomic():
                self._pause()
                holding.set()
                commit.wait(5)

        def completion() -> None:
            with transaction.atomic():
                self._queue_next()  # waits on the watch row

        first = _in_thread(pause)
        holding.wait(5)
        second = _in_thread(completion)
        time.sleep(_WAIT)
        commit.set()
        first.join(5)
        second.join(5)
        self.assertEqual(self._queued(), "paused")

    def test_a_run_reaped_while_its_watch_resumes_isnt_left_held(self) -> None:
        # A stalled run of a paused watch, reaped while a resume commits: the
        # resume's release doesn't see it (it's still running), so the reaper
        # must see the resume, or the run stays held on an active watch.
        service = WatchService(account_id=self.account_id)
        service.set_active(self.watch, is_active=False)
        now = timezone.now()
        stalled = WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=str(self.watch.id),
            action_id=str(self.step.id),
            kind="log",
            feed_item_id=ulid.ulid(),
            state="running",
            attempts=1,
            scheduled_at=now,
            started_at=now - timedelta(seconds=settings.WATCH_RUN_STALE_SECONDS + 1),
        )
        holding, commit = threading.Event(), threading.Event()

        def resume() -> None:
            with transaction.atomic():
                WatchService(account_id=self.account_id).set_active(self.watch, is_active=True)
                holding.set()
                commit.wait(5)

        first = _in_thread(resume)
        holding.wait(5)
        second = _in_thread(lambda: WatchActionRunService.Global.reap_stale(now=now))  # waits on the watch row
        time.sleep(_WAIT)
        commit.set()
        first.join(5)
        second.join(5)
        stalled.refresh_from_db()
        self.assertEqual(stalled.state, "failed")  # back to the retry pool, not held
        self.assertIsNone(stalled.completed_at)

    def test_queuing_outside_a_transaction_is_refused(self) -> None:
        # The watch row's lock lasts until commit, so it only means something
        # inside a transaction; outside one the queuing is refused, not unlocked.
        with self.assertRaises(RuntimeError):
            self._queue_next()
        self.assertFalse(WatchActionRun.objects.filter(action_id=str(self.step.id)).exists())
