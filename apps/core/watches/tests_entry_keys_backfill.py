"""Migration 0014's backfill: a delivery runs point at gets each linked run's
post key (`entry_keys`), from the posts still stored; one no run points at, or
a post already pruned, gets nothing."""

import importlib
from unittest import mock

import ulid
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase
from django.utils import timezone

from feeds.models import FeedItem
from watches.models import WatchActionDelivery, WatchActionRun

_MIGRATION = importlib.import_module("watches.migrations.0014_backfill_entry_keys")


def _apps_before_0014():
    """The models as 0014 sees them (its dependencies applied), not today's,
    so a later model change can't make this pass while the migration breaks."""
    loader = MigrationExecutor(connection).loader
    return loader.project_state(_MIGRATION.Migration.dependencies).apps


class EntryKeysBackfillTests(TestCase):
    def setUp(self) -> None:
        self.account_id = ulid.ulid()
        self.feed_id = ulid.ulid()

    def _item(self, external_id: str) -> FeedItem:
        return FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=self.feed_id,
            source_kind="rss",
            external_id=external_id,
            occurred_at=timezone.now(),
            data={},
        )

    def _delivery(self) -> WatchActionDelivery:
        return WatchActionDelivery.objects.create(
            account_id=self.account_id, watch_id=ulid.ulid(), action_id=ulid.ulid(), delivery="digest", method="POST"
        )

    def _run(self, item_id: str, delivery: WatchActionDelivery) -> None:
        WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=ulid.ulid(),
            action_id=ulid.ulid(),
            kind="webhook",
            feed_item_id=item_id,
            state="succeeded",
            scheduled_at=timezone.now(),
            delivery_id=str(delivery.id),
        )

    def test_fills_what_runs_point_at_from_the_posts_still_stored(self) -> None:
        kept, pruned, other = self._item("a"), self._item("b"), self._item("c")
        batch, unlinked = self._delivery(), self._delivery()
        self._run(str(kept.id), batch)
        self._run(str(pruned.id), batch)
        self._run(str(other.id), batch)
        pruned_id = str(pruned.id)
        pruned.delete()
        with mock.patch.object(_MIGRATION, "_BATCH", 2):  # the batch's runs span two pages: merged, not replaced
            _MIGRATION.backfill_entry_keys(_apps_before_0014(), None)
        batch.refresh_from_db()
        unlinked.refresh_from_db()
        self.assertEqual(batch.entry_keys, {str(kept.id): "rss:a", str(other.id): "rss:c"})
        self.assertNotIn(pruned_id, batch.entry_keys)  # its key can't be recovered
        self.assertEqual(unlinked.entry_keys, {})  # no run reads it
