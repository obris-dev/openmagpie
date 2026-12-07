from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import BaseModel


class FeedCleanup(BaseModel):
    """A deleted feed whose items are still to be removed.

    Deleting a feed removes the feed and its sources at once (a short
    transaction under its locks) and queues one of these; the
    `clean_deleted_feeds` job then deletes the feed's items in batches, each
    its own transaction, over one or more passes, and removes this row once no
    poll can still write to the feed (see `FeedService.Global
    .clean_deleted_feeds`).

    Until the job reaches them, the waiting items are gone from the feed's
    pages (they're read through the feed) but still answer reads by item id:
    an item's own detail, the drain and digest flush loading a run's items, a
    backfill's existing-items check, and the activity export's time window. So
    a run already pending on one (from a watch that dropped the feed before it
    was deleted) can still execute, as if the feed had been deleted a little
    later."""

    account_id = models.CharField(_("account id"), max_length=26)
    feed_id = models.CharField(_("feed id"), max_length=26)

    class Meta:
        verbose_name = _("feed cleanup")
        verbose_name_plural = _("feed cleanups")
        constraints = [
            # One queue row per deleted feed.
            models.UniqueConstraint(fields=["account_id", "feed_id"], name="uniq_feedcleanup_account_feed"),
        ]

    def __str__(self) -> str:
        return f"cleanup of feed {self.feed_id} ({self.id})"
