"""FeedService: account-scoped CRUD on the Feed row + poll-state writes.

Item-log reads / writes (record_items, prune_items, the window queries)
live on `FeedItemService` in a sibling module; the Feed-row concern is
small enough to read top-to-bottom on its own.
"""

import builtins
import itertools
import logging
from collections.abc import Iterable
from contextlib import nullcontext
from datetime import datetime, timedelta
from functools import cached_property
from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.utils import timezone

from common.db import ID_IN_CHUNK
from feeds.models import Feed, FeedCleanup
from feeds.policy import PolicyError, SourcesRefused, enforce_policy
from feeds.registry import load_config, parse_config, validate_config
from feeds.services._source_rows import source_set_locked
from openmagpie_schema.feed import SourceInput

from ._global import FeedGlobal

if TYPE_CHECKING:
    from feeds.services.sources import SourceService

logger = logging.getLogger("feeds")


class FeedService:
    """Account-scoped service for Feed reads, writes, and poll-state updates."""

    Global = FeedGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("FeedService requires account_id")
        self.account_id = account_id

    def _assert_scope(self, account_id: str, what: str) -> None:
        if account_id != self.account_id:
            raise ValueError(f"{what} account_id mismatch: {account_id!r} not in scope {self.account_id!r}")

    @cached_property
    def source_svc(self) -> "SourceService":
        # Local import to avoid the feeds -> sources -> feeds.models
        # import cycle at module load.
        from feeds.services.sources import SourceService

        return SourceService(account_id=self.account_id)

    def get(self, id: str) -> Feed:
        """Raises Feed.DoesNotExist if missing (or owned by another account)."""
        return Feed.objects.get(id=id, account_id=self.account_id)

    def find_by_name(self, name: str, /) -> Feed | None:
        """This account's feed with `name`, or None. Names aren't unique;
        returns the oldest match (id order) for a stable result."""
        return Feed.objects.filter(account_id=self.account_id, name=name).order_by("id").first()

    def lock(self, ids: Iterable[str], /) -> set[str]:
        """Lock these feeds' rows until the caller's transaction ends (FOR
        UPDATE, in id order so two writers can't deadlock); returns the ones
        that exist in this account. The seam between deleting a feed and
        subscribing a watch to it: feed delete locks the feed before checking
        for watches, and a watch locks the feeds it's adding before inserting,
        so neither sees the other half-done. Call inside `transaction.atomic()`."""
        wanted = sorted(set(ids))
        found: set[str] = set()
        for chunk in itertools.batched(wanted, ID_IN_CHUNK, strict=False):
            rows = Feed.objects.select_for_update().filter(account_id=self.account_id, id__in=chunk).order_by("id")
            found.update(str(feed_id) for feed_id in rows.values_list("id", flat=True))
        return found

    def existing_ids(self, ids: list[str], /) -> set[str]:
        """Of `ids`, the subset that are feeds in THIS account. One query;
        callers diff against the input to find unknown / cross-account ids
        (e.g. validating a watch's feed subscription set)."""
        return set(Feed.objects.filter(account_id=self.account_id, id__in=ids).values_list("id", flat=True))

    def get_many(self, ids: Iterable[str], /) -> builtins.dict[str, Feed]:
        """The requested feeds by id (account-scoped), as {id: feed}. Missing /
        other-account ids are simply absent from the map. The runs audit view
        uses this to resolve the (few) feeds backing a page of runs without an
        N+1, then keys each run's item to its feed in the response envelope.
        `id__in` is chunked by ID_IN_CHUNK to stay under the per-statement
        parameter ceiling; the caller bounds how many ids it passes."""
        result: builtins.dict[str, Feed] = {}
        for chunk in itertools.batched(ids, ID_IN_CHUNK, strict=False):
            result.update(
                (str(feed.id), feed) for feed in Feed.objects.filter(account_id=self.account_id, id__in=chunk)
            )
        return result

    def list(self, *, after: str | None = None, limit: int = 50, name_contains: str = "") -> list[Feed]:
        """This account's feeds, newest first (by ULID pk), narrowed to names
        containing `name_contains` (any case) when given.

        Cursor-paginated: pass `after=<id>` to fetch rows whose id is
        strictly less than that (ULIDs sort by creation, so "less than"
        = "older than"). `limit` caps the page size."""
        qs = Feed.objects.filter(account_id=self.account_id)
        if name_contains:
            qs = qs.filter(name__icontains=name_contains)
        if after:
            qs = qs.filter(id__lt=after)
        return list(qs.order_by("-id")[:limit])

    def build(
        self,
        *,
        user_id: str,
        name: str,
        kind: str,
        poll_interval_seconds: int,
        data: dict[str, Any],
        is_active: bool = True,
    ) -> Feed:
        """Validate inputs and return an UNSAVED Feed (dry-run preview). `is_active`
        False creates the feed paused (the poll pass skips inactive feeds)."""
        validated = validate_config(kind, data)
        normalized_data = validated.model_dump(mode="json")
        return Feed(
            user_id=user_id,
            account_id=self.account_id,
            kind=kind,
            name=name,
            poll_interval_seconds=poll_interval_seconds,
            data=normalized_data,
            is_active=is_active,
        )

    def create(
        self,
        *,
        user_id: str,
        name: str,
        kind: str,
        poll_interval_seconds: int,
        data: dict[str, Any],
        is_active: bool = True,
        # builtins.list: the class defines a `list` method that shadows the
        # builtin in annotation scope.
        sources: builtins.list[SourceInput] | None = None,
    ) -> Feed:
        """Create a Feed plus, optionally, its starter Source rows in one
        atomic step (`sources` already validated upstream). The inner
        `set_sources` runs the set verb's diff-and-bulk_create; from zero rows
        every source is an add. A refused source raises
        `SourcesRefused` and the feed rolls back."""
        feed = self.build(
            user_id=user_id,
            name=name,
            kind=kind,
            poll_interval_seconds=poll_interval_seconds,
            data=data,
            is_active=is_active,
        )
        with transaction.atomic():
            feed.save()
            if sources:
                try:
                    self.source_svc.set_sources(feed, sources)
                except PolicyError as exc:  # keyed under `sources`, as an edit's; the feed rolls back
                    raise SourcesRefused(str(exc)) from exc
        return feed

    def build_update(
        self,
        feed: Feed,
        /,
        *,
        name: str,
        poll_interval_seconds: int,
        data: dict[str, Any],
    ) -> Feed:
        """Validate an edit's settings, apply them to the EXISTING feed (unsaved).
        `kind` is immutable (changing it would swap the config schema). The active
        flag isn't a setting here: turning a feed on or off has consequences, so
        it goes through `_save_active` (update() and set_active() both)."""
        self._assert_scope(str(feed.account_id), "feed")

        # parse_config = shape only. Policy runs on the MERGE OUTPUT (what
        # persists); merge_preserving handles edit round-trip state.
        submitted = parse_config(str(feed.kind), data)
        prior = load_config(feed)
        try:
            merged = submitted.merge_preserving(prior)
        except ValueError as exc:
            # merge refusal (shouldn't happen for curated feeds w/o secrets,
            # but the contract is shared) -> 400, never a 500.
            raise PolicyError(str(exc)) from exc
        merged = enforce_policy(merged)

        feed.name = name
        feed.poll_interval_seconds = poll_interval_seconds
        feed.data = merged.model_dump(mode="json")
        return feed

    def update(
        self,
        feed: Feed,
        /,
        *,
        name: str,
        poll_interval_seconds: int,
        data: dict[str, Any],
        is_active: bool,
        sources: builtins.list[SourceInput] | None = None,
        dry_run: bool = False,
    ) -> Feed:
        """Replace a feed's settings and, when `sources` is given, its whole set
        of sources too, in one transaction: a refused source (`SourcesRefused`)
        or a concurrent source change (`ConcurrentSetSourcesError`) saves
        nothing. Sources follow `set_sources`: ones kept keep their polling
        positions, new ones start at their checked `last_event_at` or now
        (`check_starts`), missing ones go. `dry_run`
        validates both and saves nothing; it returns the unsaved settings (the
        feed's sources are still the saved ones, so a preview's answer lists
        those, not the replacement). Turning the feed on here is a resume
        (`_save_active`). NOTE the PUT wire is full-replace: its serializer
        defaults is_active to True, so a PUT body that OMITS it turns the feed on.
        The targeted toggle is set_active() (PATCH / `feed pause|resume`)."""
        feed = self.build_update(feed, name=name, poll_interval_seconds=poll_interval_seconds, data=data)
        if dry_run:
            # The preview shows the requested flag; only a real save turns the
            # feed on (`_save_active`).
            feed.is_active = is_active
            if sources is not None:
                try:
                    self.source_svc.set_sources(feed, sources, dry_run=True)
                except PolicyError as exc:
                    raise SourcesRefused(str(exc)) from exc
            return feed
        # Replacing sources: the feed's source-set lock first, then ONE
        # transaction for the settings and the sources, so the lock outlives
        # the commit (taken inside, it would let another source change read
        # the set before this one commits).
        locked = source_set_locked(str(feed.id)) if sources is not None else nullcontext()
        with locked:
            with transaction.atomic():
                self._save_active(
                    feed,
                    is_active=is_active,
                    name=feed.name,
                    poll_interval_seconds=feed.poll_interval_seconds,
                    data=feed.data,
                )
                if sources is not None:
                    try:
                        self.source_svc.apply_set(feed, sources)
                    except PolicyError as exc:
                        raise SourcesRefused(str(exc)) from exc
        return feed

    def set_active(self, feed: Feed, /, *, is_active: bool) -> Feed:
        """Pause/resume, leaving the config and the source set alone. The poll pass
        skips inactive feeds, so this is the whole 'stop/start syncing' op. A
        lightweight alternative to update() (which re-validates + merges the config).
        A resume also moves the sources' watermarks past what was published while
        the feed was paused, in the same transaction (a seek rewinds them)."""
        self._assert_scope(str(feed.account_id), "feed")
        with transaction.atomic():
            self._save_active(feed, is_active=is_active)
        return feed

    def _save_active(self, feed: Feed, /, *, is_active: bool, **fields: object) -> None:
        """The one place a feed turns on or off: write `is_active` and `fields`
        to the row (once) and, when turning on, move its sources to now. Run
        inside the caller's transaction.

        Turning on is a guarded UPDATE (`... WHERE is_active = false`), so of
        two resumes only the one that flips the row moves the sources; a late
        second one matches no row and writes its fields plainly, so it can't
        undo a resync made after the first. `.update()` skips auto_now, hence
        `updated_at` here (the same guarded flip as `WatchCursorsMixin._save_active`,
        which also returns whether it flipped the row; nothing here needs that)."""
        values = {**fields, "is_active": is_active, "updated_at": timezone.now()}
        row = Feed.objects.filter(account_id=self.account_id, id=feed.id)
        if is_active and not feed.is_active and row.filter(is_active=False).update(**values):
            self.source_svc.start_from_now(feed)
        else:
            row.update(**values)
        for field, value in values.items():
            setattr(feed, field, value)

    def delete(self, feed: Feed, /) -> None:
        """Delete a Feed and its Source rows now, and queue its FeedItems for
        the `clean_deleted_feeds` job (a `FeedCleanup` row), all in one
        transaction: the item log can be large, and deleting it here would
        hold the feed's locks for as long as that takes. FeedItem.feed_id and
        Source.feed_id are plain CharFields, not FKs (no DB-level cascade);
        the service owns the cleanup."""
        self._assert_scope(str(feed.account_id), "feed")
        with transaction.atomic():
            self.source_svc.delete_for_feed(feed)
            FeedCleanup.objects.create(account_id=self.account_id, feed_id=str(feed.id))
            feed.delete()

    def update_poll_state(
        self,
        feed: Feed,
        /,
        *,
        last_polled_at: datetime,
        data: dict | None,
    ) -> None:
        """Persist the poll cadence + (optionally) the config blob.

        `data=None` means "don't touch `feed.data`"; used on full-outage
        cycles where no source ran, so there are no advanced watermarks to
        persist and writing the pre-cycle snapshot back would just clobber
        any concurrent operator edit. We still advance last_polled_at /
        next_poll_at so the scheduler respects the operator's cadence
        instead of tight-looping the outage.

        Detect-and-log the poller-vs-editor race on `feed.data`: if the
        row was updated by a PUT between the start of this poll cycle and
        this save, the operator's edit is about to be reverted (we're
        writing the pre-edit shape + advanced watermarks). One single-row
        SELECT per poll cycle; observable without changing behavior, so
        we can decide whether to add a poll_lock to the PUT path later.
        """
        self._assert_scope(str(feed.account_id), "feed")
        if data is not None:
            try:
                db_updated_at = Feed.objects.only("updated_at").get(id=feed.id).updated_at
            except Feed.DoesNotExist:
                db_updated_at = feed.updated_at
            if db_updated_at and feed.updated_at and db_updated_at > feed.updated_at:
                logger.warning(
                    "feed=%s was updated mid-poll (db=%s, snapshot=%s); operator's edit may be "
                    "reverted by this save; investigate adding poll_lock to FeedService.update "
                    "if this fires in practice",
                    feed.id,
                    db_updated_at.isoformat(),
                    feed.updated_at.isoformat(),
                )
        feed.last_polled_at = last_polled_at
        feed.next_poll_at = last_polled_at + timedelta(seconds=int(feed.poll_interval_seconds))
        update_fields = ["last_polled_at", "next_poll_at", "updated_at"]
        if data is not None:
            feed.data = data
            update_fields.insert(2, "data")
        feed.save(update_fields=update_fields)
