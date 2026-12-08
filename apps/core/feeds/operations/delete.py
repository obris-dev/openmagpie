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

from .watches import FeedWatches

# How many of a refused delete's watches it names (the newest): enough for a CLI line;
# the web links to the feed's Watches tab for the rest.
NAMED_IN_REFUSAL = 5


class FeedInUseError(Exception):
    """The feed has subscribers; nothing was deleted. Carries how many and
    the newest few (`NAMED_IN_REFUSAL`), never the whole list."""

    def __init__(self, count: int, watches: list[Watch]) -> None:
        names = ", ".join(watch.name for watch in watches)
        if count > len(watches):
            names = f"{names} and {count - len(watches)} more"
        noun, them = ("watch", "it") if count == 1 else ("watches", "them")
        super().__init__(f"Used by {count} {noun} ({names}). Remove the feed from {them} first.")
        self.count = count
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
    def watches(self) -> FeedWatches:
        return FeedWatches(self.feed)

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
                named = self.watches.newest(NAMED_IN_REFUSAL)
                if named:
                    raise FeedInUseError(self._count(named), named)
                self.feed_svc.delete(self.feed)

    def _count(self, named: list[Watch]) -> int:
        """How many watches read the feed. A page short of full is all of
        them, so only a full one needs a COUNT; reading the page first means
        the two can't disagree (a watch dropping the feed doesn't take its
        lock), and the usual refusal is one query."""
        if len(named) < NAMED_IN_REFUSAL:
            return len(named)
        return max(self.watches.count(), len(named))
