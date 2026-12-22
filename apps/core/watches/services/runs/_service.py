"""WatchActionRunService: account-scoped run reads + writes (enqueue,
complete, summary). The digest-batch surface (digest_batch /
complete_batch / fail_batch) is the DigestBatchMixin, the run list the
RunListingMixin, a watch summary's per-step counts the RunCountsMixin, the
Activity read across an account's watches the AccountActivityMixin (its
series over time the ActivitySeriesMixin), queueing
a stream of items at once the BatchEnqueueMixin."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import NamedTuple

from django.utils import timezone

from openmagpie_schema.watch_enums import WatchActionRunState
from watches.models import WatchActionRun

from .._run_batches import DigestBatchMixin
from ._backfill_select import BackfillSelectMixin
from ._common import _PENDING, _RUNNING, completion_ts, retry_at
from ._counts import RunCountsMixin
from ._drain import WatchActionRunGlobal
from ._enqueue_many import BatchEnqueueMixin
from ._listing import RunListingMixin
from ._series import ActivitySeriesMixin

logger = logging.getLogger("watches")

# The states a run can rest in unfinished (no completed_at, per completion_ts),
# each a backlog bucket of the per-action summary.
_QUEUE_STATES = frozenset({WatchActionRunState.PENDING, WatchActionRunState.RUNNING, WatchActionRunState.FAILED})


class ActionRunSummary(NamedTuple):
    """`summary_for_action` result. Named (not a bare tuple) so the view reads
    by attribute and a future bucket doesn't shift positional unpacks."""

    evaluated: dict[WatchActionRunState, int]  # terminal states judged in the window
    pending: int
    running: int
    retrying: int


class WatchActionRunService(
    BatchEnqueueMixin, DigestBatchMixin, RunListingMixin, BackfillSelectMixin, RunCountsMixin, ActivitySeriesMixin
):
    """Account-scoped run reads + writes (enqueue, complete). Queueing a stream
    of items at once is BatchEnqueueMixin; the digest-batch
    surface (digest_batch / complete_batch / fail_batch) is DigestBatchMixin; an
    action's run list is RunListingMixin; the backfill source-selection +
    terminal-delete surface is BackfillSelectMixin; a watch summary's per-step
    counts are RunCountsMixin; the Activity read across an account's watches
    is AccountActivityMixin, its series over time ActivitySeriesMixin."""

    Global = WatchActionRunGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WatchActionRunService requires account_id")
        self.account_id = account_id

    def has_prior_succeeded(self, *, watch_id: str, exclude_run_id: str) -> bool:
        """Whether this account's watch has any OTHER succeeded run. Backs the
        telemetry first_match guard (so the milestone fires only on a watch's
        first match). Scoped to (account_id, watch_id) -- a left-prefix of the run
        table's unique constraint -- so it rides that index rather than scanning.

        Best-effort under concurrency, NOT exact-once: two runs of the same watch
        committing SUCCEEDED at once can each read no-prior and both emit (and a
        reaped+replayed run can under-count). That's acceptable for a coarse
        activation gauge; don't lean on it as a precise counter."""
        return (
            WatchActionRun.objects.filter(
                account_id=self.account_id, watch_id=watch_id, state=WatchActionRunState.SUCCEEDED.value
            )
            .exclude(pk=exclude_run_id)
            .exists()
        )

    def enqueue(
        self,
        *,
        watch_id: str,
        action_id: str,
        kind: str,
        feed_item_id: str,
        scheduled_at: datetime,
        prior_run_id: str = "",
    ) -> WatchActionRun | None:
        """Create one PENDING run for (watch, feed_item, action). The pipeline
        queues through `enqueue_many` (the trigger, a backfill) and
        `enqueue_advance_batch` (the drain); this is for one run at a time,
        and its default blank `prior_run_id` makes it an entry. `kind` is the
        action's kind, denormalized onto the run so its typed result stays
        renderable even if the action is later deleted. Idempotent
        on that triple (unique constraint) ; returns the new run, or None if
        one already exists (so the trigger can re-scan a window safely and a
        completed run is never re-queued). `scheduled_at` is when it's
        relevant (now for instant ; the window close for a digest action).

        Uses get_or_create, not a bare exists()+create: that was TOCTOU (a
        concurrent enqueue of the same triple between the check and the
        insert would raise IntegrityError). Called inside an outer
        transaction, a raised IntegrityError would roll it all back ;
        get_or_create wraps the insert in a savepoint and absorbs the
        conflict (re-fetching the winner), so the outer transaction survives.
        Same race-safety enqueue_many gets from ignore_conflicts."""
        run, created = WatchActionRun.objects.get_or_create(
            account_id=self.account_id,
            watch_id=watch_id,
            action_id=action_id,
            feed_item_id=feed_item_id,
            defaults={"kind": kind, "state": _PENDING, "scheduled_at": scheduled_at, "prior_run_id": prior_run_id},
        )
        return run if created else None

    def complete(
        self,
        run: WatchActionRun,
        /,
        *,
        state: WatchActionRunState,
        result: dict | None = None,
        error: str = "",
        delivery_id: str = "",
        now: datetime | None = None,
    ) -> WatchActionRun | None:
        """Write a terminal state + result onto a claimed (RUNNING) run.
        The drain calls this after the action returns ; `state` is the
        outcome (succeeded / gated / errored / skipped) or failed.

        `run.kind`, stamped at enqueue, is left as it is: an action's kind is
        fixed once it exists, so the kind that ran is the kind it was enqueued as.

        `state` is the enum, not a bare str: the column has no `choices=`,
        so a typo'd / non-terminal value would persist silently and match no
        claim/reap filter (an orphaned row). The service is the enforcement
        point ("no state magic strings") ; `.value` is taken inside.

        Guarded CAS, not a blind save: writes only if the row is STILL
        RUNNING under THIS claim (state == RUNNING AND attempts == the value
        this claim stamped). Returns the run if it won, else None ; None
        means the claim was LOST: the run sat in RUNNING past the stale
        timeout, the reaper flipped it to FAILED, and another drain
        re-claimed (attempts++) and is handling it while this one was still
        judging. The stale completer must then NOT advance the chain (the
        fresh winner does), or it would clobber the authoritative result and
        enqueue the next action a second time (double delivery). The attempts
        match makes the FRESH claim win and the stale one lose deterministically.
        `.update()` bypasses auto_now, so updated_at is set explicitly."""
        if str(run.account_id) != self.account_id:
            raise ValueError(f"run account_id mismatch: {run.account_id!r} not in scope {self.account_id!r}")
        # When it actually finished: `now` is the drain pass's start (one for
        # the whole pass), so a run finishing an hour into a long pass would
        # otherwise read as done before it started, and a retry's backoff
        # would already be over.
        ts = max(now, timezone.now()) if now else timezone.now()
        # completed_at only when this outcome is TERMINAL: a retryable FAILED
        # (transient, under the attempts cap) is NOT done, so it stays null and
        # reads as "retrying", not "evaluated". One rule for every site.
        ct = completion_ts(state.value, run.attempts, ts)
        # delivery_id links the run to the WatchActionDelivery (HTTP call) that
        # carried it ; blank for non-delivery runs (filters, the local log) and
        # left untouched (not cleared) when not supplied.
        fields: dict = {
            "state": state.value,
            "result": result or {},
            "error": error,
            "completed_at": ct,
            "updated_at": ts,
        }
        if delivery_id:
            fields["delivery_id"] = delivery_id
        # A retry (failed, not finished) is due again only after its backoff,
        # counted from when it failed.
        retry = ct is None and state == WatchActionRunState.FAILED
        if retry:
            fields["scheduled_at"] = retry_at(run.attempts, ts)
        won = WatchActionRun.objects.filter(id=run.id, state=_RUNNING, attempts=run.attempts).update(**fields)
        if not won:
            return None
        run.state = state.value
        run.result = result or {}
        run.error = error
        run.completed_at = ct
        if retry:
            run.scheduled_at = fields["scheduled_at"]
        if delivery_id:
            run.delivery_id = delivery_id
        return run

    def get(self, run_id: str, /) -> WatchActionRun:
        """One run by its id (account-scoped). Raises WatchActionRun.DoesNotExist
        if missing / another account's. The audit detail
        (`/v1/action-activity/<id>`) loads one run to join its item + feed +
        action."""
        return WatchActionRun.objects.get(id=run_id, account_id=self.account_id)

    def for_item(self, feed_item_id: str, /, *, watch_id: str, action_ids: list[str]) -> dict[str, WatchActionRun]:
        """One post's runs across a watch's steps (a run's journey), by step
        id: at most one each, by the unique `(account_id, watch_id,
        feed_item_id, action_id)`, so ONE query on that index, bounded by `action_ids`."""
        runs = WatchActionRun.objects.filter(
            account_id=self.account_id, watch_id=watch_id, action_id__in=action_ids, feed_item_id=feed_item_id
        )
        return {str(run.action_id): run for run in runs}

    def runs_for_items(
        self, *, watch_id: str, action_ids: list[str], feed_item_ids: list[str]
    ) -> dict[tuple[str, str], WatchActionRun]:
        """Each `(step id, item id)` pair's run, for the steps a step takes inputs
        from and the items it's running on (`for_item` for many items): ONE
        query on the unique `(account_id, watch_id, feed_item_id, action_id)`
        index, bounded by both lists (a run's batch and its input map), loading
        only what an input reads."""
        runs = WatchActionRun.objects.filter(
            account_id=self.account_id, watch_id=watch_id, action_id__in=action_ids, feed_item_id__in=feed_item_ids
        ).only("id", "action_id", "feed_item_id", "kind", "state", "result")
        return {(str(run.action_id), str(run.feed_item_id)): run for run in runs}

    def summary_for_action(
        self,
        action_id: str,
        /,
        *,
        since: datetime,
        until: datetime | None = None,
    ) -> ActionRunSummary:
        """Activity for one action: `(evaluated, pending, running, retrying)`.
        `evaluated` is a per-terminal-state `{state: count}` (enum-keyed) of
        runs JUDGED in [since, until), windowed on `completed_at` (evaluation
        time, NOT enqueue). The rest are the CURRENT (un-windowed) backlog:
        `pending`/`running` haven't run to a resting state; `retrying` is an
        INSTANT-path transient FAILED still under the attempts cap (FAILED
        with no completed_at), surfaced so a retry-pending run isn't invisible.
        NOTE digest-path transient retries stay PENDING (fail_batch keeps them
        there), so they count under `pending`, not `retrying`. `since`
        required (no all-time scan).

        A projection of `counts_for_actions` (one rule for "finished" and "the
        queue" across both summaries; two grouped queries): `evaluated` is the
        finished half, and the backlog reads the unfinished half by state
        (`completion_ts` leaves `completed_at` unset exactly for pending,
        running and a failure still retrying)."""
        counts = self.counts_for_actions([action_id], since=since, until=until)[action_id]
        queue = counts.unfinished
        # A state that rests unfinished but has no bucket here (one the contract
        # gained) would drop out of the backlog silently: say so, in one line.
        unbucketed = {str(state): n for state, n in queue.items() if state not in _QUEUE_STATES}
        if unbucketed:
            logger.error("unfinished runs of action %s with no backlog bucket, by state: %s", action_id, unbucketed)
        return ActionRunSummary(
            evaluated=dict(counts.finished),
            pending=queue.get(WatchActionRunState.PENDING, 0),
            running=queue.get(WatchActionRunState.RUNNING, 0),
            retrying=queue.get(WatchActionRunState.FAILED, 0),
        )
