"""Move a feed's sources to a chosen time, optionally resuming it in the same step.

A plain seek on a paused feed is refused (`FeedPausedError`): a later resume
moves every source to now (`FeedService._save_active`) and would undo it. With
`resume`, the feed is resumed and its sources moved in one transaction, so a
refused `to` leaves the feed paused and its sources where they were. On a feed
that's already running, `resume` is a plain seek.
"""

from __future__ import annotations

from collections.abc import Iterable

from django.db import transaction

from feeds.models import Feed
from feeds.services import FeedService
from openmagpie_schema.feed import SourceSeekResult


class FeedSeekOperation:
    def __init__(self, feed_svc: FeedService, feed: Feed, /) -> None:
        self.feed_svc = feed_svc
        self.feed = feed

    def run(
        self, *, to: str, dry_run: bool = False, ids: Iterable[str] | None = None, resume: bool = False
    ) -> SourceSeekResult:
        """Seek the feed's sources (or `ids`) to `to`, resuming a paused feed
        first when `resume` (never with `dry_run`). Raises what the seek raises
        (`SourceWatermarkError`, `PolicyError`, `FeedPausedError`), with nothing
        written and the feed object left as it was."""
        if resume and dry_run:
            raise ValueError("a resume can't be previewed")
        seek = self.feed_svc.source_svc.seek
        if not resume or self.feed.is_active:
            return seek(self.feed, to=to, dry_run=dry_run, ids=ids)
        try:
            with transaction.atomic():
                self.feed_svc.set_active(self.feed, is_active=True)
                return seek(self.feed, to=to, ids=ids)
        except Exception:
            self.feed.is_active = False
            raise
