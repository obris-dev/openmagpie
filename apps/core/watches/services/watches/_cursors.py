"""`WatchCursorsMixin`: where a watch starts reading its feeds, mixed into
`WatchService` (which provides `account_id`).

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
from watches.models import Watch, WatchFeed


class WatchCursorsMixin:
    account_id: str

    def _save_active(self, watch: Watch, /, *, is_active: bool | None, **fields: object) -> bool:
        """The one place a watch turns on or off: write `is_active` and `fields`
        to the row (once) and, when turning on, move the cursors to now. Run
        inside the caller's transaction. `is_active=None` writes `fields` alone:
        a change that wasn't asked to turn the watch on or off never writes the
        flag, so it can't undo a pause or resume that landed after its read.

        Turning on is a guarded UPDATE (`... WHERE is_active = false`), so of
        two resumes at the same moment only the one that flips the row moves
        the cursors; the other matches no row and writes its fields plainly,
        leaving the first one's cursors. `.update()` skips auto_now, hence
        `updated_at` here. Returns whether this call turned the watch on."""
        values = {**fields, "updated_at": timezone.now()}
        if is_active is not None:
            values["is_active"] = is_active
        row = Watch.objects.filter(account_id=self.account_id, id=watch.id)
        turned_on = bool(is_active and not watch.is_active and row.filter(is_active=False).update(**values))
        if turned_on:
            self._cursors_to_head(str(watch.id))
        else:
            row.update(**values)
        for field, value in values.items():
            setattr(watch, field, value)
        return turned_on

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
