"""Move a feed's sources to a chosen time, optionally resuming it in the same step.

A plain seek on a paused feed is refused (`FeedPausedError`): a later resume
moves every source to now (`FeedService._save_active`) and would undo it. With
`resume`, the feed is resumed and every source moved in one transaction, so a
refused `to` leaves the feed paused and its sources where they were. A resume
on a feed that's already running only seeks: unlike a watch's start with
earlier posts, a seek has no one-time side effect to guard, so it isn't
refused.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cached_property

from django.db import transaction

from feeds.models import Feed
from feeds.services import FeedService
from openmagpie_schema.feed import SourceSeekResult


class FeedSeekOperation:
    """`FeedSeekOperation(feed).run(to=...)`: seek the feed's sources (or `ids`)
    to `to`; with `resume`, resume the feed first, in the same transaction."""

    def __init__(self, feed: Feed, /) -> None:
        self.feed = feed

    @cached_property
    def feed_svc(self) -> FeedService:
        return FeedService(account_id=str(self.feed.account_id))

    def run(
        self, *, to: str, dry_run: bool = False, ids: Iterable[str] | None = None, resume: bool = False
    ) -> SourceSeekResult:
        """Seek and return the tally. With `resume` (every source, never a
        preview): turn the feed on, which moves its sources to now when this
        call flips it (`_save_active`'s guarded update, so a feed paused since
        the page read it is resumed too), then seek them, so the tally counts
        from that now. Raises what the seek raises (`SourceWatermarkError`,
        `PolicyError`, `FeedPausedError`), with nothing written."""
        if not resume:
            return self.feed_svc.source_svc.seek(self.feed, to=to, dry_run=dry_run, ids=ids)
        if dry_run or ids is not None:
            raise ValueError("a resume seeks every source and can't be previewed")
        with transaction.atomic():
            self.feed_svc.set_active(self.feed, is_active=True)
            return self.feed_svc.source_svc.seek(self.feed, to=to)
