"""`WatchFeedsMixin`: the feeds a watch reads, for its detail view, mixed
into `WatchService` (which provides `feed_svc`, its account-scoped
`FeedService`).

Two queries whatever the number of feeds: the feeds by id, then their
source counts grouped. Bounded by `WATCH_MAX_FEEDS`, the cap on a watch's
subscriptions.
"""

import builtins
from collections.abc import Iterable

from feeds.models import Feed
from feeds.services import FeedService


class WatchFeedsMixin:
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
