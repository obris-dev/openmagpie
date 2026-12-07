"""Delete a feed, but never out from under a watch.

The one place a feed write looks at watches: a watch subscribed to a deleted
feed would keep its dangling id (its trigger logs "missing feed" every pass,
and editing the watch later fails), so a feed is deleted only once no watch
subscribes to it. Lives here, not on FeedService, so the feeds service stays
free of watches (which depends on feeds, not the other way round).
"""

from __future__ import annotations

from functools import cached_property

from django.db import transaction

from feeds.models import Feed
from feeds.services import FeedService
from feeds.services.sources import source_set_locked
from watches.models import Watch
from watches.services import WatchService


class FeedInUseError(Exception):
    """The feed has subscribers; nothing was deleted. Carries the watches."""

    def __init__(self, watches: list[Watch]) -> None:
        names = ", ".join(watch.name for watch in watches)
        noun = "watch" if len(watches) == 1 else "watches"
        super().__init__(f"Used by {len(watches)} {noun} ({names}). Remove the feed from them first.")
        self.watches = watches


class FeedDeleteOperation:
    """`FeedDeleteOperation(feed).run()`: refuse with `FeedInUseError` while any
    watch subscribes, else delete the feed and its sources and queue its items
    for the `clean_deleted_feeds` job (`FeedCleanup`). A feed already deleted
    (a second request racing the first) is a no-op."""

    def __init__(self, feed: Feed) -> None:
        self.feed = feed

    @cached_property
    def feed_svc(self) -> FeedService:
        return FeedService(account_id=str(self.feed.account_id))

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=str(self.feed.account_id))

    def run(self) -> None:
        """Locked against what could slip in between the check and the delete:
        the feed's row (a watch subscribing to it locks it too, see
        `FeedService.lock`) and its source set (a concurrent source change
        would otherwise leave orphan sources). Raises
        `ConcurrentSetSourcesError` (409) while a source change holds it."""
        feed_id = str(self.feed.id)
        with source_set_locked(feed_id):
            with transaction.atomic():
                if feed_id not in self.feed_svc.lock([feed_id]):
                    return  # a delete that got here first already did it
                watches = self.watch_svc.subscribers(feed_id)
                if watches:
                    raise FeedInUseError(watches)
                self.feed_svc.delete(self.feed)
