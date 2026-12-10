"""Cross-tenant drain operations for the `process_due_runs` cron: the `_due`
filter (single source of truth for "due") + `WatchActionRunGlobal` (reap
stale, claim due, count due). Cross-tenant by design: one drain serves every
account.

The drain finds work BY WATCH: each round takes the active watches whose
oldest due run is oldest, and claims up to `_PER_WATCH` of each one's due runs,
oldest first. A paused watch is never probed, so its queued runs cost a pass
nothing however many pile up, and nothing is written to them when it pauses
or resumes: `Watch.is_active` is the one truth, re-checked in every claim.
Served by `watchrun_watch_due_idx` (queued runs by account, watch, due time)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import (
    Count,
    Exists,
    F,
    IntegerField,
    OuterRef,
    Subquery,
    Sum,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from watches import run_messages
from watches.models import Watch, WatchActionDigestWindow, WatchActionRun

from ._common import _CLAIMABLE, _FAILED, _RUNNING, retry_at_sql

# A round's size: how many watches it takes (bounds the ids held and each
# round's query) and how many of each one's due runs (so a watch with a big
# backlog, a backfill say, takes a share per round instead of the whole pass;
# among the work due when the pass started, as `ts` is fixed for the pass).
# Module constants, not settings: internal tuning with no per-deployment
# meaning, like `_ENQUEUE_CHUNK`.
_WATCH_BATCH = 500
_PER_WATCH = 20


def _due(ts: datetime):
    """Runs eligible to drain at `ts`, whatever their watch: claimable state
    and not finished (the `watchrun_watch_due_idx` condition, matched exactly
    so the planner uses it), under the attempts cap, scheduled time elapsed,
    NOT a digest action's (those are the flush's, derived from the action's
    window row). SINGLE source of truth for "due", so `count_due` can't drift
    from what `claim_due` yields. Unordered.

    The digest exclusion is per row, not in the index: a run doesn't record
    that its step batches (the step's window row does), so a digest step's
    queued runs sit in the watch's range of `watchrun_watch_due_idx` and the
    probe skips them one by one. Normally the flush empties them within a
    tick; a digest whose destination keeps failing leaves them there, and
    each round's probe of that watch reads past them."""
    has_window = Exists(
        WatchActionDigestWindow.objects.filter(account_id=OuterRef("account_id"), action_id=OuterRef("action_id"))
    )
    return WatchActionRun.objects.filter(
        state__in=_CLAIMABLE,
        completed_at__isnull=True,
        attempts__lt=settings.WATCH_RUN_MAX_ATTEMPTS,
        scheduled_at__lte=ts,
    ).filter(~has_window)


def _of_watch():
    """The due-runs filter correlated to an outer Watch row (its account and id)."""
    return {"account_id": OuterRef("account_id"), "watch_id": OuterRef("id")}


def _watch_on():
    """The run's watch is on: re-checked in each claim, so a pause committed
    after a round chose its watches still stops their unclaimed runs."""
    return Exists(Watch.objects.filter(account_id=OuterRef("account_id"), id=OuterRef("watch_id"), is_active=True))


def _watches_with_work(ts: datetime) -> list[tuple[str, str]]:
    """Up to `_WATCH_BATCH` active watches with due work, the one whose oldest
    due run is oldest first, as (account_id, watch_id). One index probe per
    active watch (its oldest due run); paused watches aren't read. In SQL:

        SELECT w.account_id, w.id,
               (SELECT r.scheduled_at FROM watches_watchactionrun r
                 WHERE r.account_id = w.account_id AND r.watch_id = w.id
                   AND <_due(ts)>
                 ORDER BY r.scheduled_at LIMIT 1) AS next_due
          FROM watches_watch w
         WHERE w.is_active
         ORDER BY next_due NULLS LAST, w.id
         LIMIT _WATCH_BATCH;   -- rows with a NULL next_due dropped in Python
    """
    oldest = _due(ts).filter(**_of_watch()).order_by("scheduled_at").values("scheduled_at")[:1]
    # `next_due` is selected and sorted with no work last, not filtered: a
    # filter on it is a second copy of the subquery Postgres runs again per
    # watch. The watches with no work at the batch's tail are dropped here.
    rows = (
        Watch.objects.filter(is_active=True)
        .annotate(next_due=Subquery(oldest))
        .order_by(F("next_due").asc(nulls_last=True), "id")
        .values_list("account_id", "id", "next_due")[:_WATCH_BATCH]
    )
    return [(str(account_id), str(watch_id)) for account_id, watch_id, next_due in rows if next_due is not None]


class WatchActionRunGlobal:
    """Cross-tenant run operations for the drain cron. Static methods."""

    @staticmethod
    def reap_stale(*, now: datetime | None = None) -> int:
        """Reset runs stuck in RUNNING past WATCH_RUN_STALE_SECONDS to
        FAILED (presumed crashed worker). Their attempt was already burned
        at claim, so this can't loop forever. Returns the count reaped.
        Runs first in each drain pass so a crashed run rejoins the retry
        pool (or hits the attempts cap and stays FAILED terminally).

        Branches on the attempts cap so the message tells the truth: a run
        crashed on its FINAL attempt won't be re-claimed (claim_due needs
        attempts < MAX), so it gets a terminal message (`TIMED_OUT_EXHAUSTED`)."""
        ts = now or timezone.now()
        cutoff = ts - timedelta(seconds=settings.WATCH_RUN_STALE_SECONDS)
        max_attempts = settings.WATCH_RUN_MAX_ATTEMPTS
        stale = WatchActionRun.objects.filter(state=_RUNNING, started_at__lt=cutoff)
        # Exhausted: timed out with no retries left -> terminal. completed_at
        # set (it's truly done), honest message (claim_due skips it).
        exhausted = stale.filter(attempts__gte=max_attempts).update(
            state=_FAILED,
            error=run_messages.TIMED_OUT_EXHAUSTED,
            completed_at=ts,
        )
        # Retryable: attempts left -> rejoins the pool after its backoff
        # (`retry_at_sql`, the same rule as `retry_at`). completed_at cleared
        # (not done yet), a cause-only message. Disjoint from `exhausted` on
        # attempts, so order is irrelevant.
        retryable = stale.filter(attempts__lt=max_attempts).update(
            state=_FAILED,
            error=run_messages.TIMED_OUT,
            completed_at=None,
            scheduled_at=retry_at_sql(ts),
        )
        return exhausted + retryable

    @staticmethod
    def claim_due(*, now: datetime | None = None) -> Iterator[WatchActionRun]:
        """Yield runs due now, each already CLAIMED (CAS to RUNNING), found
        watch by watch: each round takes the watches with the oldest work
        (`_watches_with_work`) and up to `_PER_WATCH` of each one's due runs,
        oldest first, then asks again. A round that claims nothing ends the
        pass, so it never spins on runs another drain took. Lazy: the drain
        claims only as it has room (`--concurrency`).

        "Due" is `_due`. Each run is claimed by a conditional UPDATE keyed on
        the state and attempts it was read with (under the cap), and its watch
        still on (`_watch_on`); only a row actually flipped (updated == 1) is
        yielded, so two concurrent drains never both execute the same run, and
        a run another drain took, or whose watch paused, since its round was
        read is simply skipped."""
        ts = now or timezone.now()
        max_attempts = settings.WATCH_RUN_MAX_ATTEMPTS
        while watches := _watches_with_work(ts):
            claimed_any = False
            for account_id, watch_id in watches:
                share = _due(ts).filter(account_id=account_id, watch_id=watch_id).order_by("scheduled_at")
                for run_id, state, attempts in list(share.values_list("id", "state", "attempts")[:_PER_WATCH]):
                    # Keyed on the state AND attempts read: a run another pass
                    # claimed and failed meanwhile is back in the same state
                    # with one more attempt and a later retry time, and must
                    # not be taken again now. Started at the real time, not the
                    # pass's start (`ts`, the due horizon): the reaper judges a
                    # run stalled from `started_at`, so a run claimed late in a
                    # long pass mustn't look old on arrival.
                    claimed = WatchActionRun.objects.filter(
                        _watch_on(), id=run_id, state=state, attempts=attempts, attempts__lt=max_attempts
                    ).update(state=_RUNNING, started_at=timezone.now(), attempts=F("attempts") + 1)
                    if not claimed:
                        continue
                    claimed_any = True
                    # Gone if its watch was deleted since the claim: skipped,
                    # not raised (that would end the pass for every watch).
                    run = WatchActionRun.objects.filter(id=run_id).first()
                    if run is not None:
                        yield run
            if not claimed_any:
                return

    @staticmethod
    def count_due(*, now: datetime | None = None) -> int:
        """How many runs `claim_due` would yield at `now` (same filter, no
        claim). Used only to size the drain's progress/ETA line, read at the
        pass's start and again about once a minute (a pass also runs the next
        steps it queues), so it's approximate between reads. Counted per
        active watch (an index range each), so paused backlog isn't read. In
        SQL:

            SELECT COALESCE(SUM(
                     (SELECT count(*) FROM watches_watchactionrun r
                       WHERE r.account_id = w.account_id AND r.watch_id = w.id
                         AND <_due(now)>)), 0)
              FROM watches_watch w
             WHERE w.is_active;
        """
        per_watch = (
            _due(now or timezone.now())
            .filter(**_of_watch())
            .order_by()
            .values("watch_id")
            .annotate(n=Count("id"))
            .values("n")
        )
        counted = Watch.objects.filter(is_active=True).aggregate(
            total=Coalesce(Sum(Subquery(per_watch, output_field=IntegerField())), 0)
        )
        return int(counted["total"])

    @staticmethod
    def count_by_state_since(since: datetime) -> dict[str, int]:
        """{run state: count} for runs completed since `since`, all accounts
        (the heartbeat's 24h rollup)."""
        rows = WatchActionRun.objects.filter(completed_at__gte=since).values("state").annotate(n=Count("id"))
        return {row["state"]: row["n"] for row in rows}
