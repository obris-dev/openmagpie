"""WatchService: account-scoped CRUD on the Watch aggregate.

A Watch is an aggregate: the Watch row + its WatchFeed subscriptions +
one WatchPath + that path's ordered WatchAction chain. This service owns
the whole-aggregate writes (create / update / delete) ; per-action chain
mutation (the sub-router) lives on `WatchActionService`.

Mirrors `FeedService`: account-scoped, `Global` for cross-tenant statics,
cursor-paginated list, build/create transaction.
"""

import builtins
from collections.abc import Iterable
from functools import cached_property

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from common.locks import path_chain_lock
from feeds.services import FeedService
from openmagpie_schema.watch import WATCH_MAX_FEEDS, WatchActionInput
from watches.models import Watch, WatchAction, WatchActionDigestWindow, WatchActionRun, WatchFeed, WatchPath

from ._actions import WatchActionService
from ._chain_errors import ConcurrentChainError
from ._cursors import WatchCursorsMixin
from ._feeds import WatchFeedsMixin
from ._global import WatchGlobal
from ._lookup import WatchLookupMixin
from ._resource_steps import WatchResourceStepsMixin


class FeedsGoneError(Exception):
    """Feeds a watch is subscribing to were deleted before it saved (after
    the request was validated). Nothing was saved. Carries their ids."""

    def __init__(self, feed_ids: builtins.list[str]) -> None:
        super().__init__(f"no such feed in this account: {', '.join(feed_ids)}")
        self.feed_ids = feed_ids


class TooManyFeedsError(ValueError):
    """A watch save named more than `WATCH_MAX_FEEDS` distinct feeds. The
    serializer refuses this first (400 on `feed_ids`); this is the service's
    own check, so a caller that skips the serializer can't exceed it."""


class WatchService(WatchCursorsMixin, WatchFeedsMixin, WatchResourceStepsMixin, WatchLookupMixin):
    """Account-scoped service for Watch aggregate reads + writes."""

    Global = WatchGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WatchService requires account_id")
        self.account_id = account_id

    def _assert_scope(self, account_id: str, what: str) -> None:
        if account_id != self.account_id:
            raise ValueError(f"{what} account_id mismatch: {account_id!r} not in scope {self.account_id!r}")

    @cached_property
    def feed_svc(self) -> FeedService:
        return FeedService(account_id=self.account_id)

    def _lock_feeds(self, feed_ids: Iterable[str]) -> None:
        """Lock the feeds being subscribed to (see `FeedService.lock`), so a
        feed delete can't land between this save's check and its insert;
        `FeedsGoneError` if one was deleted first."""
        wanted = builtins.list(dict.fromkeys(feed_ids))
        present = self.feed_svc.lock(wanted)
        gone = [feed_id for feed_id in wanted if feed_id not in present]
        if gone:
            raise FeedsGoneError(gone)

    @cached_property
    def action_svc(self) -> WatchActionService:
        return WatchActionService(account_id=self.account_id)

    # ── Reads ──────────────────────────────────────────────────────────

    def get(self, id: str) -> Watch:
        """Raises Watch.DoesNotExist if missing (or owned by another account)."""
        return Watch.objects.get(id=id, account_id=self.account_id)

    def find_by_name(self, name: str, /) -> Watch | None:
        """This account's watch with `name`, or None. Names aren't unique;
        returns the oldest match (id order) for a stable result."""
        return Watch.objects.filter(account_id=self.account_id, name=name).order_by("id").first()

    def watch_id_for_path(self, path_id: str, /) -> str:
        """The watch id owning `path_id`. A WatchAction carries only its path_id, so
        the backfill resolves the watch this way to scope + stamp the runs it
        enqueues. Raises WatchPath.DoesNotExist if missing / another account's."""
        return str(WatchPath.objects.get(id=path_id, account_id=self.account_id).watch_id)

    def list(self, *, after: str | None = None, limit: int = 50) -> builtins.list[Watch]:
        """This account's watches, newest first (by ULID pk). Cursor-
        paginated: `after=<id>` fetches rows older than that id."""
        qs = Watch.objects.filter(account_id=self.account_id)
        if after:
            qs = qs.filter(id__lt=after)
        return builtins.list(qs.order_by("-id")[:limit])

    def feed_ids(self, watch: Watch, /) -> builtins.list[str]:
        """The watch's subscribed feed ids (WatchFeed rows), creation
        order. The wire shape's `feed_ids`."""
        self._assert_scope(str(watch.account_id), "watch")
        return builtins.list(
            WatchFeed.objects.filter(account_id=self.account_id, watch_id=watch.id)
            .order_by("id")
            .values_list("feed_id", flat=True)
        )

    def feed_ids_by_watch(self, watches: Iterable[Watch], /) -> builtins.dict[str, builtins.list[str]]:
        """Each watch's feed ids (creation order), for a whole page in ONE query:
        the list's batch twin of `feed_ids`, so a page's cost doesn't grow with
        its size. Every given watch has a key; one with no feeds maps to []."""
        ids = [str(w.id) for w in watches]
        result: builtins.dict[str, builtins.list[str]] = {watch_id: [] for watch_id in ids}
        rows = (
            WatchFeed.objects.filter(account_id=self.account_id, watch_id__in=ids)
            .order_by("watch_id", "id")
            .values_list("watch_id", "feed_id")
        )
        for watch_id, feed_id in rows:
            result[str(watch_id)].append(str(feed_id))
        return result

    def watch_feeds(self, watch: Watch, /) -> builtins.list[WatchFeed]:
        """The watch's WatchFeed rows (subscription + per-feed watermark),
        creation order. The trigger pass reads `last_item_id` off each to
        scan only new FeedItems, then advances it via `advance_watermark`."""
        self._assert_scope(str(watch.account_id), "watch")
        return builtins.list(WatchFeed.objects.filter(account_id=self.account_id, watch_id=watch.id).order_by("id"))

    def advance_watermark(self, watch_feed: WatchFeed, /, *, last_item_id: str) -> int:
        """Compare-and-set: move one (watch, feed) cursor to `last_item_id`
        ONLY if the row still holds the cursor this trigger pass read
        (`watch_feed.last_item_id`). Called by the trigger pass after
        enqueuing runs for the items in `(prev, last_item_id]`.

        A resume (`_cursors.py`) can move the cursor to the feed's head
        between the pass's read and this write. A plain save would pull the
        cursor back to this pass's upper bound, and the next pass would
        enqueue the items the resume meant to skip. Keying the UPDATE on the
        read value makes the stale write match no row, so the resume's
        position stands (mirrors `SourceService.advance_watermark`).
        Returns the row count: 0 = the cursor moved under this pass, or the
        row is gone."""
        self._assert_scope(str(watch_feed.account_id), "watch feed")
        return WatchFeed.objects.filter(
            account_id=self.account_id, id=watch_feed.id, last_item_id=watch_feed.last_item_id
        ).update(last_item_id=last_item_id, updated_at=timezone.now())

    def initial_actions(self, watch: Watch, /) -> builtins.list[WatchAction]:
        """The watch's initial-path actions, ordered by rank (the chain).

        A committed watch ALWAYS has an initial path (create makes it in
        the same transaction as the Watch row), so a blank
        `initial_path_id` is corruption, not a normal empty state ; raise
        loudly so a create-path bug surfaces instead of masquerading as a
        watch with no actions. (An actionless watch returns [] from
        the chain query finding no rows, which is the legit empty case.)"""
        return builtins.list(self._initial_chain(watch))

    def initial_action_ids(self, watch: Watch, /) -> builtins.list[str]:
        """The chain's action ids alone, in rank order (no step rows loaded)."""
        return [str(action_id) for action_id in self._initial_chain(watch).values_list("id", flat=True)]

    def _initial_chain(self, watch: Watch, /) -> QuerySet[WatchAction]:
        """The one query both chain reads build on (rows or ids)."""
        self._assert_scope(str(watch.account_id), "watch")
        if not watch.initial_path_id:
            raise ValueError(f"watch {watch.id} has no initial_path_id (corrupt; every watch gets one at create)")
        return self.action_svc.chain_for_path(str(watch.initial_path_id))

    # ── Writes ─────────────────────────────────────────────────────────

    def build(self, *, name: str, is_active: bool) -> Watch:
        """An UNSAVED Watch (dry-run preview). Feed/path/action validation
        happens in the serializer + action registry before this; the
        preview row carries no id."""
        return Watch(account_id=self.account_id, name=name, is_active=is_active)

    def create(
        self,
        *,
        user_id: str,
        name: str,
        is_active: bool = True,
        feed_ids: builtins.list[str],
        actions: builtins.list[WatchActionInput],
    ) -> Watch:
        """Create the whole aggregate: the Watch row, its single WatchPath
        (pointed at by initial_path_id), one WatchFeed per feed, and the
        path's ordered WatchAction chain (dense rank 0..N-1).

        The row, path, feeds and chain save in one transaction, so a chain it
        refuses (an `id` not on the watch) takes the watch with it rather than
        leave one behind; nobody else can see the new path, so its chain takes
        no lock (`replace_chain_locked`).
        `actions` are already checked (serializer); list order is the rank. Raises `FeedsGoneError`
        (nothing saved) if a feed was deleted after the request was checked:
        the feeds are locked before they're subscribed (see `_lock_feeds`).
        Each subscription starts from now (see `_cursors.py`)."""
        wanted = _subscription_ids(feed_ids)
        with transaction.atomic():
            watch = Watch(account_id=self.account_id, user_id=user_id, name=name, is_active=is_active)
            watch.save()

            path = WatchPath(account_id=self.account_id, watch_id=watch.id)
            path.save()
            watch.initial_path_id = str(path.id)
            watch.save(update_fields=["initial_path_id", "updated_at"])

            self._lock_feeds(wanted)
            WatchFeed.objects.bulk_create(
                self._at_head(WatchFeed(account_id=self.account_id, watch_id=watch.id, feed_id=fid) for fid in wanted)
            )
            self.action_svc.replace_chain_locked(path_id=str(path.id), actions=actions)
        return watch

    def update(
        self,
        watch: Watch,
        /,
        *,
        name: str,
        is_active: bool,
        feed_ids: builtins.list[str],
        actions: builtins.list[WatchActionInput],
    ) -> Watch:
        """Full-replace edit of the aggregate: watch scalars, the feed
        subscription set, and the action chain. `actions` are pre-validated.

        NOTE the PUT wire is full-replace: its serializer defaults is_active to True,
        so a PUT body that OMITS it resets the watch to active (as an omitted feed_ids
        / actions empties them). The targeted change is patch() (PATCH /
        `watch pause|start`, rename, the feed set), which leaves the chain untouched.

        One scope: the path's chain lock (taken outside the transaction, so it outlives the
        commit), then one transaction for the scalars, the feeds and the chain; a refusal saves
        nothing. `ConcurrentChainError`: a chain edit in progress, or the lock lapsed while this
        waited on the feeds' and the watch's rows (renewed before the chain is written).
        `FeedsGoneError`: a feed being added was deleted after the request was checked.
        Turning the watch on here is a resume (`_save_active`); a feed added here starts from now."""
        self._assert_scope(str(watch.account_id), "watch")
        if not watch.initial_path_id:
            raise ValueError(f"watch {watch.id} has no initial_path_id (corrupt; every watch gets one at create)")
        path_id = watch.initial_path_id
        _subscription_ids(feed_ids)  # the cap, before anything is written
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            with transaction.atomic():
                self._set_feeds(watch, feed_ids)
                self._save_active(watch, is_active=is_active, name=name)
                if not acquired.renew():  # lapsed while waiting on row locks: another edit may hold it
                    raise ConcurrentChainError()
                self.action_svc.replace_chain_locked(path_id=path_id, actions=actions)
        return watch

    def patch(
        self,
        watch: Watch,
        /,
        *,
        is_active: bool | None = None,
        name: str | None = None,
        feed_ids: builtins.list[str] | None = None,
    ) -> bool:
        """Change any of on/off, name and feed set, never the chain (unlike update(),
        so no step's masked config round-trips). Turning on moves the cursors to now
        (catching up is a backfill); a kept feed keeps its watermark, an added one
        starts from now. One transaction (the caller's, when it has one); `FeedsGoneError`
        if an added feed is gone. True when this call turned the watch on."""
        self._assert_scope(str(watch.account_id), "watch")
        fields = {} if name is None else {"name": name}
        with transaction.atomic():
            if feed_ids is not None:
                self._set_feeds(watch, feed_ids)
            return self._save_active(watch, is_active=is_active, **fields)

    def delete(self, watch: Watch, /) -> None:
        """Delete a Watch and everything under it: WatchFeed subscriptions,
        the WatchPath(s), their WatchActions (and any digest-window rows
        keyed on those actions), and the WatchActionRun audit rows. Plain
        CharField pointers (no FK cascade), so the service owns the cleanup ;
        atomic so a mid-cascade failure can't orphan."""
        self._assert_scope(str(watch.account_id), "watch")
        with transaction.atomic():
            WatchActionRun.objects.filter(account_id=self.account_id, watch_id=watch.id).delete()
            path_ids = builtins.list(
                WatchPath.objects.filter(account_id=self.account_id, watch_id=watch.id).values_list("id", flat=True)
            )
            if path_ids:
                action_ids = builtins.list(
                    WatchAction.objects.filter(account_id=self.account_id, path_id__in=path_ids).values_list(
                        "id", flat=True
                    )
                )
                if action_ids:
                    # Digest windows are keyed on action_id (not watch_id), so
                    # they don't fall out of the watch/path deletes ; clear them
                    # explicitly or a deleted watch leaves orphan window rows.
                    WatchActionDigestWindow.objects.filter(
                        account_id=self.account_id, action_id__in=action_ids
                    ).delete()
                WatchAction.objects.filter(account_id=self.account_id, path_id__in=path_ids).delete()
            WatchPath.objects.filter(account_id=self.account_id, watch_id=watch.id).delete()
            WatchFeed.objects.filter(account_id=self.account_id, watch_id=watch.id).delete()
            watch.delete()

    # ── internals ──────────────────────────────────────────────────────

    def _set_feeds(self, watch: Watch, feed_ids: builtins.list[str]) -> None:
        """Replace the watch's WatchFeed set with `feed_ids`, preserving
        the per-feed watermark on rows that survive (so an edit that keeps
        a feed doesn't reset its progress); an added feed starts from now."""
        desired = _subscription_ids(feed_ids)
        existing = {wf.feed_id: wf for wf in WatchFeed.objects.filter(account_id=self.account_id, watch_id=watch.id)}
        desired_set = set(desired)
        to_remove = [wf.id for fid, wf in existing.items() if fid not in desired_set]
        if to_remove:
            WatchFeed.objects.filter(id__in=to_remove).delete()
        to_add = [
            WatchFeed(account_id=self.account_id, watch_id=watch.id, feed_id=fid)
            for fid in desired
            if fid not in existing
        ]
        if to_add:
            # Only the feeds being added: one already subscribed can't be
            # deleted out from under it (delete refuses a feed in use).
            self._lock_feeds(row.feed_id for row in to_add)
            WatchFeed.objects.bulk_create(self._at_head(to_add))


def _subscription_ids(feed_ids: builtins.list[str]) -> builtins.list[str]:
    """The feeds a save subscribes to: duplicates dropped in first-seen order
    (subscribing twice is a no-op, not an error; `dict.fromkeys`, not `set`,
    so the operator's order survives), at most `WATCH_MAX_FEEDS` of them
    (`TooManyFeedsError`). Every walk of a watch's feeds (locks, inserts,
    the trigger pass, a resume) relies on that bound. Blank ids are
    already rejected at the serializer."""
    wanted = builtins.list(dict.fromkeys(feed_ids))
    if len(wanted) > WATCH_MAX_FEEDS:
        raise TooManyFeedsError(f"a watch takes at most {WATCH_MAX_FEEDS} feeds, got {len(wanted)}")
    return wanted
