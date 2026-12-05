from django.db import models
from django.db.models import F
from django.db.models.functions import Coalesce
from django.utils.translation import gettext_lazy as _

from common.models import BaseModel


class FeedItem(BaseModel):
    """One item a Feed pulled from a Source ; the persisted, browsable log.

    Holds ALL polled items (not hit-only): this is the "sort by new and
    go" surface and the input Watches judge. `data` is the connector
    SourcePayload's dump. Retention-windowed (pruned in the poll cycle).

    The ULID pk orders by ingestion. The pipeline's hot queries (judgment
    scan, retention prune) share the shape `account_id= + feed_id= +
    id-range`, so a `(account_id, feed_id, id)` index covers them; prune uses
    `min_ulid_at(cutoff)` instead of a `created_at` filter. The item LIST
    people read is ordered by publish time instead (ingest time when there
    is none), on its own `feeditem_acct_feed_sortat_idx`.

    `account_id` is denormalized from Feed so every read query filters at
    the DB on the account explicitly ; no trusting "feed_id implies
    account_id." Set at record_items time from `feed.account_id`.
    """

    # Denormalized from Feed.account_id; set at record_items time so every
    # read query explicitly scopes by account at the DB layer.
    account_id = models.CharField(_("account id"), max_length=26)
    feed_id = models.CharField(_("feed id"), max_length=26)
    # Connector kind that produced this item (e.g. "reddit_subreddit").
    source_kind = models.CharField(_("source kind"), max_length=64)
    # The item's identity within the source (e.g. Reddit post id).
    external_id = models.CharField(_("external id"), max_length=255)
    # Display label of the producing source (e.g. "r/foo"), set at record
    # time from the SourceSpec's display(). Cheap per-row attribution for
    # the feed-view UI; no role in filtering (watches see every source
    # in their Feed).
    source_label = models.CharField(_("source label"), max_length=255, default="")
    # Operator-supplied tags carried over from the producing Source's
    # `meta` field at record time. Not indexed; UI filtering reads it
    # on-demand.
    source_meta = models.JSONField(_("source meta"), default=dict, blank=True)
    # Source timestamp (when the item was created at the source), for
    # display. NOT the ordering key (that's the ULID pk). Unindexed.
    occurred_at = models.DateTimeField(_("occurred at"), null=True, blank=True)
    data = models.JSONField(_("data"), default=dict, help_text=_("Connector SourcePayload dump"))

    class Meta:
        verbose_name = _("feed item")
        verbose_name_plural = _("feed items")
        constraints = [
            models.UniqueConstraint(
                fields=["feed_id", "source_kind", "external_id"],
                name="uniq_feeditem_per_feed_source_external",
            ),
        ]
        indexes = [
            models.Index(fields=["account_id", "feed_id", "id"], name="feeditem_acct_feed_id_idx"),
            # The item list's order: newest published first (ingest time when
            # there's no publish time), ties by id. Must match ITEM_SORT_AT in
            # feeds/services/feeds/_items.py exactly, or the planner can't use it.
            models.Index(
                F("account_id"),
                F("feed_id"),
                Coalesce("occurred_at", "created_at").desc(),
                F("id").desc(),
                name="feeditem_acct_feed_sortat_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.source_kind}:{self.external_id} ({self.feed_id})"
