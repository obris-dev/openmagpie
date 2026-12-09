"""`WatchCursorsMixin`: turning a watch on and off, and where it starts
reading its feeds, mixed into `WatchService` (which provides `account_id`).

Turning a watch off holds its queue and turning it on releases it
(`WatchActionRunService.hold_queue` / `release_queue`), in the same
transaction; `queue_state` is what a run queued for the watch starts as.

Turning a watch on starts from now: a new subscription (create, or a feed
added in an edit) and a resumed watch both put each cursor at its feed's
newest item, so the trigger pass sees only items collected afterwards.
Older items reach a watch on purpose only. Items the feed already has are
reached by a watch backfill (this watch only). Rewinding the feed's sources
does not reach them: items are deduplicated, so a rewind adds only posts the
feed never collected (e.g. while the feed was paused), and every watch on
the feed sees those. A cursor stays blank for a feed
with no items yet, which reads every item it gets, all of them new.
A watch has at most `WATCH_MAX_FEEDS` subscriptions (`_subscription_ids`),
so each read and update here is one small statement.
"""

import builtins
from collections.abc import Iterable

from django.utils import timezone

from feeds.services import FeedItemService
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.models import Watch, WatchFeed

from ..runs import WatchActionRunService


class WatchCursorsMixin:
    account_id: str

    def _save_active(self, watch: Watch, /, *, is_active: bool, **fields: object) -> None:
        """The one place a watch turns on or off: write `is_active` and `fields`
        to the row (once); turning on moves the cursors to now and releases
        the watch's held runs, turning off holds its queued runs. Run inside
        the caller's transaction.

        Each turn is a guarded UPDATE (`... WHERE is_active = <the other
        way>`), so of two at the same moment only the one that flips the row
        moves the cursors and the queue; the other matches no row and writes
        its fields plainly. `.update()` skips auto_now, hence `updated_at`
        here."""
        values = {**fields, "is_active": is_active, "updated_at": timezone.now()}
        row = Watch.objects.filter(account_id=self.account_id, id=watch.id)
        runs = WatchActionRunService(account_id=self.account_id)
        if is_active and not watch.is_active and row.filter(is_active=False).update(**values):
            self._cursors_to_head(str(watch.id))
            runs.release_queue(str(watch.id))
        elif not is_active and watch.is_active and row.filter(is_active=True).update(**values):
            runs.hold_queue(str(watch.id))
        else:
            row.update(**values)
        for field, value in values.items():
            setattr(watch, field, value)

    def queue_state(self, watch_id: str, /) -> WatchActionRunState:
        """What a run queued for the watch starts as: PENDING while it's on,
        PAUSED (held until it resumes) while it's off. Run inside the
        transaction that queues the runs: it locks the watch row (FOR NO KEY
        UPDATE), which conflicts with a pause or resume's UPDATE of it, so the
        two serialize. A run queued first is then held by the pause that
        follows; one queued after a pause starts PAUSED. Raises
        Watch.DoesNotExist for a watch that's gone."""
        is_active = (
            Watch.objects.select_for_update(no_key=True)
            .filter(account_id=self.account_id, id=watch_id)
            .values_list("is_active", flat=True)
            .get()
        )
        return WatchActionRunState.PENDING if is_active else WatchActionRunState.PAUSED

    def _at_head(self, rows: Iterable[WatchFeed]) -> builtins.list[WatchFeed]:
        """Point each unsaved subscription's cursor at its feed's newest item
        (one query for all of them) and return them, ready to insert."""
        rows = builtins.list(rows)
        newest = FeedItemService(account_id=self.account_id).newest_item_ids(row.feed_id for row in rows)
        for row in rows:
            row.last_item_id = newest.get(row.feed_id, "")
        return rows

    def _cursors_to_head(self, watch_id: str) -> None:
        """Move every subscription of a watch to its feed's newest item: one
        read of the newest ids, one batched update. A resume calls this so the
        items collected while the watch was paused are skipped."""
        rows = builtins.list(WatchFeed.objects.filter(account_id=self.account_id, watch_id=watch_id))
        if not rows:
            return
        now = timezone.now()  # bulk_update skips auto_now
        for row in self._at_head(rows):
            row.updated_at = now
        WatchFeed.objects.bulk_update(rows, ["last_item_id", "updated_at"])
