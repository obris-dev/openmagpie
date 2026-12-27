"""A change to a feed (`PATCH /v1/feeds/<id>`): pause or resume it, and with
a resume, `resync_from`: also move every source to that time.

Turning a feed on moves its sources to now (`FeedService._save_active`), so
what was published while it was paused is skipped. With `resync_from`, the
same resume then moves every source to that time, in one transaction: a
refused time leaves the feed paused and its sources where they were. On a
feed that's already running it just resyncs: a resync has no one-time side
effect to guard, so it isn't refused."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from django.db import transaction

from feeds.models import Feed
from feeds.services import FeedService
from openmagpie_schema.feed_change import FeedChangeInput


@dataclass(frozen=True)
class FeedChangeResult:
    feed: Feed
    # The time every source moved to; None without `resync_from`.
    resynced_to: datetime | None


class FeedChangeOperation:
    """Apply one PATCH body to a feed."""

    def __init__(self, feed: Feed, change: FeedChangeInput, /) -> None:
        self.feed = feed
        self.change = change

    @cached_property
    def feed_svc(self) -> FeedService:
        return FeedService(account_id=str(self.feed.account_id))

    def run(self) -> FeedChangeResult:
        """Apply the change; return the feed as it now is and the time its
        sources were moved to. Raises what the resync raises
        (`SourceWatermarkError` keyed at `resync_from`, `PolicyError` for a
        kind with no sources), with nothing written."""
        if self.change.resync_from is None:
            self.feed_svc.set_active(self.feed, is_active=self.change.is_active)
            return FeedChangeResult(self.feed, resynced_to=None)
        with transaction.atomic():
            # `set_active` turns the row on whatever this request read of it,
            # moving the sources to now when it flips a feed the request read
            # as paused; either way the resync then moves them to the chosen
            # time.
            self.feed_svc.set_active(self.feed, is_active=True)
            result = self.feed_svc.source_svc.seek(self.feed, to=self.change.resync_from)
        return FeedChangeResult(self.feed, resynced_to=result.to)
