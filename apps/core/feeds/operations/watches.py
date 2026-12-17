"""The watches that read a feed: how many, the newest few, and a page of
them. The one door from the feeds side to watches (the feed page, the feed
list and the delete guard all go through it). Lives here, not on
FeedService, so the feeds service stays free of watches (which depends on
feeds, not the other way round).
"""

from __future__ import annotations

from functools import cached_property

from feeds.models import Feed
from openmagpie_schema.watch import WatchListResponse
from watches.models import Watch
from watches.serializers.watch import watch_list_page
from watches.services import WatchService


class FeedWatches:
    """`FeedWatches(feed).count()` / `.newest(limit)` / `.page(after=...,
    limit=...)`, and `FeedWatches.counts(account_id, feed_ids)` for a page of
    feeds."""

    def __init__(self, feed: Feed) -> None:
        self.feed = feed

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=str(self.feed.account_id))

    def count(self) -> int:
        return self.watch_svc.subscriber_count(str(self.feed.id))

    def newest(self, limit: int) -> list[Watch]:
        """The newest `limit` watches that read the feed: one query."""
        return self.watch_svc.subscribers(str(self.feed.id), limit=limit)

    def page(self, *, after: str | None, limit: int) -> WatchListResponse:
        """Newest first, keyset by watch id, the watch list's page shape."""
        return watch_list_page(
            self.watch_svc.subscribers(str(self.feed.id), after=after, limit=limit + 1),
            limit=limit,
            feed_ids_by_watch=self.watch_svc.feed_ids_by_watch,
        )

    @classmethod
    def counts(cls, account_id: str, feed_ids: list[str]) -> dict[str, int]:
        """How many watches read each of these feeds, as {feed id: count}, in
        one grouped query (a feed no watch reads is absent; read it as 0). The
        feed list's batch twin of `count`."""
        return WatchService(account_id=account_id).subscriber_counts(feed_ids)
