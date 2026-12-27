"""A change to a watch (`PATCH /v1/watches/<id>`): on or off, a new name, a
new feed set, and with a start, its feeds' items from up to a day back.

A watch moves forward: turning it on starts after its feeds' newest item.
With `occurred_since` the same start also queues a backfill of the chain's
first step over the items from that long ago up to the start, in the one
transaction that turns the watch on: a refused start writes nothing, and a
backfill is queued only by the request that turned the watch on. The
backfill job (`watches.operations.backfill`) does the work on the next cron
pass; it adds runs only for items the first step has none for, so nothing
the watch already judged is judged again.

The window ends at the start: an item dated after it (a publisher's clock
ahead of ours) is past the cursors' move and outside the window, so it's
not run. A watch paused before the job runs still gets the job's runs; they
wait, as every held run does, for its next start."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from django.db import transaction
from django.utils import timezone

from openmagpie_schema.run_windows import RunWindows
from openmagpie_schema.watch import WatchChangeInput, occurred_since_delta
from watches.models import Watch, WatchAction, WatchActionBackfill
from watches.services import WatchActionBackfillService, WatchService


class WatchHasNoStepsError(Exception):
    """A start with earlier posts on a watch with no steps: nothing to run them through."""

    def __init__(self) -> None:
        super().__init__("Add a step first.")


class WatchAlreadyRunningError(Exception):
    """A start with earlier posts on a watch that's already running (or that
    another start turned on first)."""

    def __init__(self) -> None:
        super().__init__("This watch is already running. Pause it first.")


@dataclass(frozen=True)
class WatchChangeResult:
    watch: Watch
    backfill: WatchActionBackfill | None


class WatchChangeOperation:
    """Apply one PATCH body to a watch."""

    def __init__(self, watch: Watch, change: WatchChangeInput, /, *, now: datetime | None = None) -> None:
        self.watch = watch
        self.change = change
        self.now = now or timezone.now()

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=str(self.watch.account_id))

    @cached_property
    def backfill_svc(self) -> WatchActionBackfillService:
        return WatchActionBackfillService(account_id=str(self.watch.account_id))

    def run(self) -> WatchChangeResult:
        """The watch, and the backfill a start with `occurred_since` queued.
        Raises WatchHasNoStepsError / WatchAlreadyRunningError (nothing
        written) for a start with earlier posts that can't take them;
        FeedsGoneError from the patch as usual."""
        if self.change.occurred_since is None:
            self._patch()
            return WatchChangeResult(self.watch, None)
        delta = occurred_since_delta(self.change.occurred_since)
        first = next(iter(self.watch_svc.initial_actions(self.watch)), None)
        if first is None:
            raise WatchHasNoStepsError()
        with transaction.atomic():
            # The row's on/off, not the request's copy of it: a watch paused
            # since the request read it is started, not refused.
            self.watch.is_active = (
                Watch.objects.select_for_update().filter(id=self.watch.id).values_list("is_active", flat=True).get()
            )
            if not self._patch():
                raise WatchAlreadyRunningError()
            backfill = self._queue_backfill(first, since=self.now - delta)
        return WatchChangeResult(self.watch, backfill)

    def _patch(self) -> bool:
        change = self.change
        return self.watch_svc.patch(self.watch, is_active=change.is_active, name=change.name, feed_ids=change.feed_ids)

    def _queue_backfill(self, first: WatchAction, *, since: datetime) -> WatchActionBackfill:
        # Up to the start: the watch's cursors take it from there.
        windows: RunWindows = {"occurred_since": since, "occurred_until": self.now}
        return self.backfill_svc.create(
            watch_id=str(self.watch.id),
            target_action_id=str(first.id),
            source_action_id="",
            source_is_head=True,
            kind=str(first.kind),
            replace=False,
            windows=windows,
            scheduled_at=self.now,
        )
