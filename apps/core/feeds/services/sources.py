"""SourceService: account-scoped CRUD on Source rows for a Feed.

Mirrors `FeedService`. Operates only on curated feeds (the only feed
kind today); the kind check is at the boundary so a future kind can
opt out cleanly.

The mutation surface:

  set_sources(feed, items, dry_run)  replace-mode reconcile; additive +
      drops missing + preserves watermarks on persisted. Takes the
      source-set lock, then a transaction, around `apply_set`
      (`SourceSetMixin`, _sources_set.py). Feed create goes through it;
      the feed PUT with `?replace_sources=true` takes the lock itself and
      calls `apply_set` in the transaction that saves its settings.
  remove_by_id(source_id) /          by row id (404 on miss) / some of a
  remove_many(feed, ids)               feed's (`SourceBatchMixin`)
  check(rows)                        per-row verdicts before a save
  seek(feed, to, dry_run, ids) /     resync (either direction) a feed's
  seek_by_id(source_id, to, dry_run)   set, or some of it / one row ;
                                     on `SourceSeekMixin` (_sources_seek.py)

There is no add-one-source verb: a save sends the whole set
(`set_sources`), which already covers what an add would do.

Uniqueness is enforced by `(account_id, feed_id, spec_hash)` where
`spec_hash` is `sha256(canonical_spec(spec))`. Operators never see
the hash ; it's pure dedup plumbing.
"""

import builtins
import logging
from collections.abc import Iterable, Iterator
from datetime import datetime

from django.db import transaction
from django.db.models import Count, Min, Q, QuerySet

from feeds.configs import CuratedFeedConfig
from feeds.models import Feed, Source
from feeds.policy import PolicyError, validate_source_specs
from openmagpie_schema.feed import SourceInput, SourceSetResult

# Re-exported: views and operations import the 409 refusal and the lock from here.
from ._source_rows import ConcurrentSetSourcesError as ConcurrentSetSourcesError
from ._source_rows import source_set_locked
from ._sources_batch import SourceBatchMixin
from ._sources_page import SourcePageMixin
from ._sources_seek import FeedPausedError as FeedPausedError
from ._sources_seek import SourceSeekMixin
from ._sources_set import SourceSetMixin

logger = logging.getLogger("feeds")


class SourceGlobal:
    """Static methods only. Span all accounts. Scheduler / telemetry only."""

    @staticmethod
    def count_by_kind() -> dict[str, int]:
        """{source kind: count} across all accounts (telemetry gauge)."""
        rows = Source.objects.values("kind").annotate(n=Count("id"))
        return {row["kind"]: row["n"] for row in rows}


class SourceService(SourceBatchMixin, SourcePageMixin, SourceSeekMixin, SourceSetMixin):
    """Account-scoped service for Source CRUD bound to a Feed. Batch check and
    remove live on `SourceBatchMixin` (`_sources_batch.py`), paging on
    `SourcePageMixin`, the watermark seek (`seek` / `seek_by_id`) on
    `SourceSeekMixin` (`_sources_seek.py`), the replace under `set_sources`
    (`apply_set`) on `SourceSetMixin` (`_sources_set.py`)."""

    Global = SourceGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("SourceService requires account_id")
        self.account_id = account_id

    def _assert_scope(self, account_id: str, what: str) -> None:
        if account_id != self.account_id:
            raise ValueError(f"{what} account_id mismatch: {account_id!r} not in scope {self.account_id!r}")

    def _assert_curated(self, feed: Feed) -> None:
        self._assert_scope(str(feed.account_id), "feed")
        if feed.kind != CuratedFeedConfig.FEED_KIND:
            raise PolicyError(
                f"sources are only supported on {CuratedFeedConfig.FEED_KIND} feeds (got kind={feed.kind!r})"
            )

    def _scoped(self, feed: Feed) -> QuerySet[Source]:
        return Source.objects.filter(account_id=self.account_id, feed_id=str(feed.id))

    def list(self, feed: Feed) -> list[Source]:
        self._assert_scope(str(feed.account_id), "feed")
        return list(self._scoped(feed).order_by("id"))

    def count(self, feed: Feed) -> int:
        self._assert_scope(str(feed.account_id), "feed")
        return self._scoped(feed).count()

    def counts(self, feed_ids: Iterable[str]) -> builtins.dict[str, int]:
        """How many sources each of these feeds has, as {feed id: count}, in
        one grouped query (feeds with none are absent; read them as 0). The
        feed list's batch twin of `count`: two queries a page, however many
        feeds it holds. Takes ids, not feeds: the query is scoped to this
        account, so another account's id simply counts nothing; proving the
        account owns a feed is the feed read's job, done before this."""
        rows = (
            Source.objects.filter(account_id=self.account_id, feed_id__in=builtins.list(feed_ids))
            .values("feed_id")
            .annotate(n=Count("id"))
            .values_list("feed_id", "n")
        )
        return builtins.dict(rows)

    def kinds(self, feed_ids: Iterable[str]) -> builtins.list[str]:
        """The source kinds of these feeds, each once, in feed order and then
        the order each first appeared in its feed: one grouped query, a row
        per feed and kind, never the sources themselves. Takes ids, as
        `counts` does: account-scoped, so another account's id has none."""
        order = {feed_id: index for index, feed_id in enumerate(feed_ids)}
        rows = (
            Source.objects.filter(account_id=self.account_id, feed_id__in=builtins.list(order))
            .values("feed_id", "kind")
            .annotate(first=Min("id"))
            .values_list("feed_id", "kind", "first")
        )
        kinds: builtins.list[str] = []
        for _feed_id, kind, _first in sorted(rows, key=lambda row: (order[str(row[0])], row[2])):
            if kind not in kinds:
                kinds.append(kind)
        return kinds

    def iter_for_poll(self, feed: Feed, *, exclude_kinds: tuple[str, ...] = ()) -> Iterator[Source]:
        """Stream this feed's sources in RANDOM order for one poll cycle,
        optionally excluding kinds the caller polls separately (e.g.
        reddit_subreddit, streamed via `iter_by_kind` for combined fetching).

        Random (`ORDER BY RANDOM()`), not for aesthetics: it
        decorrelates which sources fail from their POSITION in the
        cycle. Many sources sit behind shared infra (one CMS / CDN)
        that rate-limits our egress IP under a burst ; with a FIXED
        order the same unlucky sources past that threshold fail every
        poll and never record. Reshuffling per cycle moves the danger
        zone each time, so over a few polls every source gets a clean
        run. `.iterator()` streams instead of materializing the full
        row set (a feed can carry 1000+ sources)."""
        self._assert_scope(str(feed.account_id), "feed")
        qs = self._scoped(feed)
        if exclude_kinds:
            qs = qs.exclude(kind__in=exclude_kinds)
        return qs.order_by("?").iterator()

    def iter_by_kind(self, feed: Feed, kind: str) -> Iterator[Source]:
        """Stream this feed's sources of one kind in RANDOM order, for batched
        connectors (e.g. reddit) that pack sources into combined requests. Like
        `iter_for_poll` it `.iterator()`-streams (a feed can carry 1000+ sources
        of one kind), so the caller fills budget-bounded chunks on the fly rather
        than materializing the whole set. The `(account_id, feed_id)` index
        prefix narrows to the feed ; the `kind` filter runs on that per-feed set
        (no dedicated kind index needed)."""
        self._assert_scope(str(feed.account_id), "feed")
        return self._scoped(feed).filter(kind=kind).order_by("?").iterator()

    def advance_watermark(self, source: Source, value: datetime) -> int:
        """Compare-and-set: move `last_event_at` forward to `value` ONLY if the
        row still holds the watermark this poll was cut from
        (`source.last_event_at`, read at cycle start).

        The poller reads a row, fetches since its mark, then advances. An
        operator `seek` (either direction, see `_sources_seek.py`) can land in
        between; a plain "current < value" guard would let the stale advance
        jump the row forward again and silently undo a rewind. Keying the
        UPDATE on the read value makes the stale write match no row: the seek
        survives, the items this cycle already recorded stay (dedup on
        external id), and the next cycle re-polls from the seeked mark. The
        `< value` term keeps the advance monotonic as a belt (callers only
        advance past their mark, so it is normally implied).

        A NULL watermark (the feeds.policy invariant says a row can't be NULL,
        but if one ever is) BOOTSTRAPS to `value`, its first-seen newest, so it
        self-heals instead of re-fetching every cycle. Scoped by
        `(account_id, id)` so a stale Source pointer can't update across
        tenants. Returns the row count affected: 0 = lost the race (the row
        changed under this poll), the row is gone, or it is already past
        `value`. Pure column UPDATE, no JSONB rewrite."""
        read_at = source.last_event_at
        guard = Q(last_event_at__isnull=True) if read_at is None else Q(last_event_at=read_at, last_event_at__lt=value)
        return Source.objects.filter(account_id=self.account_id, id=source.id).filter(guard).update(last_event_at=value)

    def delete_for_feed(self, feed: Feed) -> int:
        """Drop every Source row attached to a feed; used by
        FeedService.delete to cascade. Idempotent."""
        self._assert_scope(str(feed.account_id), "feed")
        deleted, _ = self._scoped(feed).delete()
        return deleted

    def get_by_id(self, source_id: str, /) -> Source:
        """One source by its OWN id (account-scoped, no feed needed). Raises
        `Source.DoesNotExist` on miss / another account's. Backs the by-own-id
        detail route `/v1/feed-sources/<id>` ; the feed it belongs to is read off
        the returned row, not supplied by the caller."""
        return Source.objects.get(id=source_id, account_id=self.account_id)

    def remove_by_id(self, source_id: str, /) -> int:
        """Delete one source by its OWN id (account-scoped). Resolves the source
        + verifies its owning feed is curated (`_resolve_owned_source`), then
        deletes. Raises
        `Source.DoesNotExist` if absent / another account's (HTTP -> 404),
        `ConcurrentSetSourcesError` while another change holds the feed (409) and
        `PolicyError` if the feed isn't curated (HTTP -> 400), the same guard the
        feed-scoped set path runs, checked here rather than assumed. Returns the
        delete count (1 ; 0 only if a concurrent delete won the race). Backs
        `DELETE /v1/feed-sources/<id>`."""
        source, feed = self._resolve_owned_source(source_id)
        # Under the feed's set lock, like every other change to its source set.
        with source_set_locked(str(feed.id)):
            deleted, _ = source.delete()
        return deleted

    def set_sources(
        self,
        feed: Feed,
        items: builtins.list[SourceInput],
        *,
        dry_run: bool = False,
    ) -> SourceSetResult:
        """Replace the feed's sources with `items`. Additive + drops
        missing + preserves watermarks on rows that persist. Takes the
        feed's source-set lock and its own transaction around `apply_set`.

        Dedup by spec_hash on the input list so a script that emitted
        the same spec twice doesn't trip the unique constraint. First
        occurrence wins for meta/field_map values; subsequent
        duplicates are logged at WARNING so the operator can spot a
        scrape script that's silently dropping data."""
        self._assert_curated(feed)

        # Dry-run path is read-only and unauthoritative ; intentionally
        # skips the lock and reports a snapshot diff. A real run must
        # take the snapshot UNDER the lock (otherwise two concurrent
        # operators each compute their diff against the pre-A state,
        # and B's apply hits IntegrityError on rows A inserted, or
        # silently deletes rows A added).
        if dry_run:
            new_by_hash = self._by_hash(feed, items)
            new_hashes = set(new_by_hash)
            stored, repeats = self.stored_by_hash(feed)
            existing_hashes = set(stored)
            validate_source_specs([new_by_hash[h].spec for h in new_hashes - existing_hashes])
            return SourceSetResult(
                added=len(new_hashes - existing_hashes),
                removed=len(existing_hashes - new_hashes) + len(repeats),
                persisted=len(new_hashes & existing_hashes),
                source_count=len(new_hashes),
            )

        # Serialize concurrent set_sources on the same feed and take
        # the snapshot inside the lock so the diff is authoritative.
        # Loser of the race gets a retry-friendly 409. Lock first, then
        # the transaction: the lock must outlive the commit.
        with source_set_locked(str(feed.id)):
            with transaction.atomic():
                return self.apply_set(feed, items)
