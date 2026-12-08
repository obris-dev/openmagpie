"""`WatchFeedsMixin`: the subscriptions between watches and feeds, read
from either side, mixed into `WatchService` (which provides `account_id` and
`feed_svc`, its account-scoped `FeedService`).

A watch's feeds: two queries whatever the number of feeds (the feeds by id,
then their source counts grouped), bounded by `WATCH_MAX_FEEDS`. A feed's
watches: unbounded (nothing caps watches per feed), so they are counted or
read a page at a time, both on the `(account_id, feed_id)` index.
"""

import builtins
from collections.abc import Iterable

from django.db.models import Count

from feeds.models import Feed
from feeds.services import FeedService
from watches.models import Watch, WatchFeed


class WatchFeedsMixin:
    account_id: str
    feed_svc: FeedService

    def feeds_with_source_counts(self, feed_ids: Iterable[str], /) -> builtins.list[tuple[Feed, int]]:
        """Each subscribed feed with how many sources it has, in `feed_ids`
        order. A subscription whose feed is gone is left out, as the trigger
        pass skips it (feed delete refuses a feed in use, so this is only a
        row left from before that guard)."""
        ids = builtins.list(feed_ids)
        feeds = self.feed_svc.get_many(ids)
        counts = self.feed_svc.source_svc.counts(ids)
        return [(feeds[feed_id], counts.get(feed_id, 0)) for feed_id in ids if feed_id in feeds]

    def subscriber_count(self, feed_id: str, /) -> int:
        """How many of this account's watches read `feed_id`: one COUNT."""
        return WatchFeed.objects.filter(account_id=self.account_id, feed_id=feed_id).count()

    def subscriber_counts(self, feed_ids: Iterable[str], /) -> builtins.dict[str, int]:
        """How many of this account's watches read each feed, as {feed id:
        count}, one grouped query; a feed none reads is absent."""
        rows = (
            WatchFeed.objects.filter(account_id=self.account_id, feed_id__in=builtins.list(feed_ids))
            .values("feed_id")
            .annotate(n=Count("id"))
            .values_list("feed_id", "n")
        )
        return builtins.dict(rows)

    def subscribers(self, feed_id: str, /, *, after: str | None = None, limit: int) -> builtins.list[Watch]:
        """This account's watches that read `feed_id`, newest first, a page at a
        time (`after` a watch id): the feed's subscriptions as a subquery of
        watch ids, so one query whatever the page size."""
        watch_ids = WatchFeed.objects.filter(account_id=self.account_id, feed_id=feed_id).values("watch_id")
        qs = Watch.objects.filter(account_id=self.account_id, id__in=watch_ids)
        if after:
            qs = qs.filter(id__lt=after)
        return builtins.list(qs.order_by("-id")[:limit])
