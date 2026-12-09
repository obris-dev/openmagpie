"""Migration 0015: a watch paused before the paused state existed has its
queued runs held, as a pause now would; an active watch's are left alone."""

import importlib

import ulid
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase
from django.utils import timezone

from watches.models import Watch, WatchActionRun

_MIGRATION = importlib.import_module("watches.migrations.0015_hold_paused_watches_queues")


def _apps_before_0015():
    """The models as 0015 sees them, not today's."""
    return MigrationExecutor(connection).loader.project_state(_MIGRATION.Migration.dependencies).apps


class HoldPausedQueuesTests(TestCase):
    def setUp(self) -> None:
        self.account_id = ulid.ulid()

    def _watch(self, *, is_active: bool) -> Watch:
        return Watch.objects.create(account_id=self.account_id, user_id=ulid.ulid(), name="w", is_active=is_active)

    def _run(self, watch: Watch, state: str, **fields: object) -> WatchActionRun:
        return WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=str(watch.id),
            action_id=ulid.ulid(),
            kind="log",
            feed_item_id=ulid.ulid(),
            state=state,
            scheduled_at=timezone.now(),
            **fields,
        )

    def test_holds_a_paused_watchs_queue_and_nothing_else(self) -> None:
        paused, active = self._watch(is_active=False), self._watch(is_active=True)
        queued = self._run(paused, "pending")
        retrying = self._run(paused, "failed", attempts=1)
        gave_up = self._run(paused, "failed", attempts=3, completed_at=timezone.now())
        running = self._run(paused, "running")
        theirs = self._run(active, "pending")

        _MIGRATION.hold_paused_watches_queues(_apps_before_0015(), None)
        for run in (queued, retrying, gave_up, running, theirs):
            run.refresh_from_db()
        self.assertEqual(
            [r.state for r in (queued, retrying, gave_up, running, theirs)],
            ["paused", "paused", "failed", "running", "pending"],
        )
