"""Cross-tenant Feed operations.

Do NOT import directly; use `FeedService.Global.<op>(...)`. For
scheduler / debug only.
"""

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import DatabaseError
from django.db.models import Q
from django.utils import timezone

from common.locks import poll_lock
from feeds.models import Feed, FeedCleanup

from ._items import FeedItemService

logger = logging.getLogger("feeds")


@dataclass(frozen=True)
class FeedCleanupResult:
    """What one `clean_deleted_feeds` pass did."""

    items_deleted: int
    feeds_finished: int
    feeds_waiting: int


class FeedGlobal:
    """Static methods only. Span all accounts."""

    @staticmethod
    def get(id: str) -> Feed:
        """Look up a Feed regardless of account. Raises DoesNotExist if missing.
        System-level only (scheduler, management commands)."""
        return Feed.objects.get(id=id)

    @staticmethod
    def iter_due_for_poll(*, now: datetime, chunk_size: int = 100) -> Iterator[Feed]:
        """Active Feeds whose next_poll_at has elapsed (or is unset).
        Spans all accounts, scheduler entry point."""
        return (
            Feed.objects.filter(is_active=True)
            .filter(Q(next_poll_at__isnull=True) | Q(next_poll_at__lte=now))
            .iterator(chunk_size=chunk_size)
        )

    @staticmethod
    def count() -> int:
        """Total feeds across all accounts (telemetry gauge)."""
        return Feed.objects.count()

    @staticmethod
    def clean_deleted_feeds(*, batch: int | None = None, budget_seconds: float | None = None) -> FeedCleanupResult:
        """Delete deleted feeds' items (queued as `FeedCleanup`), one batch
        per feed per round, round-robin, so a huge feed doesn't hold up small
        ones queued behind it. Each batch is one statement, its own
        transaction (`FeedItemService.Global.delete_batch`): no long lock, and
        a pass stopped part way loses nothing. A feed whose batch fails is
        logged and left for the next pass, so it can't block the queue. Stops
        starting batches after `budget_seconds`
        (`FEED_CLEANUP_PASS_BUDGET_SECONDS`, under the job's cadence).

        A feed's queue row goes only once no poll can still write to it: a
        poll already running when the feed was deleted holds its sources and
        keeps recording items until its pass ends. So the row is kept until it
        is older than a poll lease (`POLL_LOCK_TIMEOUT_SECONDS`, covering a
        poller that lost its lease mid-pass) and, with the feed's poll lock
        held, there are still no items. Items a late poll writes before then
        are deleted on a later pass."""
        batch = batch or settings.FEED_CLEANUP_BATCH_ITEMS
        budget = settings.FEED_CLEANUP_PASS_BUDGET_SECONDS if budget_seconds is None else budget_seconds
        started = time.monotonic()
        settled_before = timezone.now() - timedelta(seconds=settings.POLL_LOCK_TIMEOUT_SECONDS)
        deleted = finished = 0
        pending = list(FeedCleanup.objects.order_by("id"))
        while pending:
            emptied: list[FeedCleanup] = []
            failed: list[FeedCleanup] = []
            for cleanup in pending:
                if time.monotonic() - started > budget:
                    return FeedCleanupResult(deleted, finished, FeedCleanup.objects.count())
                try:
                    n = FeedItemService.Global.delete_batch(
                        account_id=cleanup.account_id, feed_id=cleanup.feed_id, limit=batch
                    )
                except DatabaseError:
                    logger.exception("clean_deleted_feeds: feed %s failed; next pass retries", cleanup.feed_id)
                    failed.append(cleanup)
                    continue
                deleted += n
                if n == 0:
                    emptied.append(cleanup)
            # Next round: the feeds that still had items (an empty or failed one
            # is done for this pass).
            pending = [one for one in pending if one not in emptied and one not in failed]
            for cleanup in emptied:
                if cleanup.created_at > settled_before:
                    continue
                with poll_lock(cleanup.feed_id) as lease:
                    if not lease or FeedItemService.Global.any_for(
                        account_id=cleanup.account_id, feed_id=cleanup.feed_id
                    ):
                        continue  # a poll is mid-pass, or wrote since: a later pass
                    cleanup.delete()
                    finished += 1
        return FeedCleanupResult(deleted, finished, FeedCleanup.objects.count())
