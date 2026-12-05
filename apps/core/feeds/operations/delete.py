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
    watch subscribes, else delete the feed with its sources and items."""

    def __init__(self, feed: Feed) -> None:
        self.feed = feed

    @cached_property
    def feed_svc(self) -> FeedService:
        return FeedService(account_id=str(self.feed.account_id))

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=str(self.feed.account_id))

    def run(self) -> None:
        with transaction.atomic():
            watches = self.watch_svc.subscribers(str(self.feed.id))
            if watches:
                raise FeedInUseError(watches)
            self.feed_svc.delete(self.feed)
