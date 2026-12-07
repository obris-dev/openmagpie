"""Cross-tenant FeedItem operations.

Do NOT import directly; use `FeedItemService.Global.<op>(...)`. For
scheduler / debug only.
"""

from feeds.models import FeedItem


class FeedItemGlobal:
    """Static methods only. Span all accounts."""

    @staticmethod
    def delete_batch(*, account_id: str, feed_id: str, limit: int) -> int:
        """Delete up to `limit` of a feed's items, oldest first, in one
        statement (its own transaction under autocommit); how many went. The
        `clean_deleted_feeds` job's unit of work, so a large log is removed a
        batch at a time. `limit` is an id list, so keep it within
        `common.db.ID_IN_CHUNK`."""
        items = FeedItem.objects.filter(account_id=account_id, feed_id=feed_id)
        ids = list(items.order_by("id").values_list("id", flat=True)[:limit])
        if not ids:
            return 0
        return FeedItem.objects.filter(id__in=ids).delete()[0]

    @staticmethod
    def any_for(*, account_id: str, feed_id: str) -> bool:
        """Whether the feed has any items left."""
        return FeedItem.objects.filter(account_id=account_id, feed_id=feed_id).exists()
