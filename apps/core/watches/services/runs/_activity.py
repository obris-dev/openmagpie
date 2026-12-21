"""AccountActivityMixin: what happened to items across an account's watches,
for the Activity read (`/v1/activity`, `/v1/activity/summary`).

Read from the runs, never from the chains: each outcome is a fact about one
run, its state and its step's `kind` (on the run since it was queued), so a
chain edited since doesn't rewrite what already happened (`ActivityList`).
A gated run is an item filtered out, one that gave up (failed on its last try,
or errored) a failure, an unfinished one an item waiting, a succeeded run of a
delivery kind a delivery, a finished run of a filter kind a judgement.

Each finished list is one slice per (state, kind) it covers, read newest first
from `watchrun_acct_state_kind_idx (account_id, state, kind, -completed_at,
-id, watch_id)`: each slice stops at the page, and the slices are merged in one
query, so a page reads at most slices x (page + 1) rows whatever the range, the
slice count set by the server's kinds. Waiting reads the queue newest
queued first by id (`watchrun_acct_queue_idx`), which no range bounds.

Kinds are the action registry's, read live: a finished run of a kind this
server no longer has (a plugin removed) drops out of the finished lists and
their counts alike, a read that degrades rather than fails. Waiting reads no
kinds.

Split out of `WatchActionRunService` (`_service.py`) so it stays under the
350-line cap; account-scoped like its host (reads `self.account_id`).
"""

from __future__ import annotations

import builtins
from collections import Counter, defaultdict
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Q, QuerySet
from django.db.models.functions import TruncDay, TruncHour

from common.keyset import Cursor
from openmagpie_schema.watch_enums import (
    FAILED_STATES,
    ActivityList,
    ActivityRowOutcome,
    ActivitySeriesStep,
    WatchActionRunState,
)
from watches.actions.registry import action_kinds, delivery_action_kinds, filter_kinds
from watches.models import WatchActionRun

_RUN = WatchActionRunState
# A finished run in one of these gave up (its last try failed, or it errored).
_GAVE_UP = FAILED_STATES
_DECIDED = (_RUN.SUCCEEDED, _RUN.GATED)
# The states a finished outcome can be in: what the counts read.
_FINISHED = (_RUN.SUCCEEDED, _RUN.GATED, *_GAVE_UP)
_NEWEST = ("-completed_at", "-id")


def _slices(listed: ActivityList) -> builtins.list[tuple[str, str]]:
    """The (state, kind) slices a finished list reads, sorted.

    What bounds a page: each slice is one walk of
    `watchrun_acct_state_kind_idx`, newest first, that stops at the page, and
    the walks merge in one query (`_merged_page`). So a page reads at most
    slices x (page + 1) rows, and the slice count comes from the list's
    states and the server's kinds (`action_kinds`, plugins included), never
    the account's size, its watches or steps, or the range. A slice with no
    rows costs only the descent to find it empty.

    Filtered out and failed take every kind, since any step (a plugin's
    included) may gate or fail; delivered takes the delivery kinds
    (`delivery_action_kinds`), judged the filter kinds (`filter_kinds`), so those two read the fewest slices.

    Beyond the bound: past a cursor, each slice also passes the rows sharing
    the cursor's exact `completed_at` (runs a batch completed together), and
    with `?watch=` each slice checks the watch on every index entry, so it
    can walk past other watches' runs before its page fills."""
    kinds = action_kinds()
    if listed == ActivityList.FILTERED_OUT:
        pairs = {(_RUN.GATED.value, kind) for kind in kinds}
    elif listed == ActivityList.FAILED:
        pairs = {(state.value, kind) for state in _GAVE_UP for kind in kinds}
    elif listed == ActivityList.DELIVERED:
        pairs = {(_RUN.SUCCEEDED.value, kind) for kind in delivery_action_kinds()}
    elif listed == ActivityList.JUDGED:
        pairs = {(state.value, kind) for state in _DECIDED for kind in filter_kinds()}
    else:
        raise ValueError(f"activity has no finished list for {listed!r}")
    return sorted(pairs)


class _Fold:
    """How a finished run counts toward the lists, one rule for the figures
    and the series alike, so their totals agree: gated is filtered out, gave
    up is failed, a succeeded delivery kind is delivered, and a filter kind's
    decision (passed or gated) is also judged."""

    def __init__(self) -> None:
        self.sending = delivery_action_kinds()
        self.judging = filter_kinds()

    def add(self, counted: Counter[ActivityList], state: str, kind: str, n: int) -> None:
        if state == _RUN.GATED:
            counted[ActivityList.FILTERED_OUT] += n
        elif state in _GAVE_UP:
            counted[ActivityList.FAILED] += n
        elif kind in self.sending:
            counted[ActivityList.DELIVERED] += n
        if state in _DECIDED and kind in self.judging:
            counted[ActivityList.JUDGED] += n


def series_step(since: datetime, until: datetime) -> ActivitySeriesStep:
    """A series' bucket: an hour for a range of two days or less, else a day."""
    return ActivitySeriesStep.HOUR if until - since <= timedelta(days=2) else ActivitySeriesStep.DAY


def _buckets(since: datetime, until: datetime, tz: ZoneInfo, step: ActivitySeriesStep) -> list[datetime]:
    """Every bucket's start from the one holding `since` to the one holding
    the moment before `until`, in `tz` (a day starts at its local midnight,
    so a DST day is 23 or 25 hours)."""
    first, last = since.astimezone(tz), (until - timedelta(microseconds=1)).astimezone(tz)
    if step == ActivitySeriesStep.HOUR:
        at = first.replace(minute=0, second=0, microsecond=0).astimezone(UTC)
        starts = []
        while at <= last:
            starts.append(at.astimezone(tz))
            at += timedelta(hours=1)
        return starts
    day, end = first.date(), last.date()
    starts = []
    while day <= end:
        starts.append(datetime.combine(day, time(), tzinfo=tz))
        day += timedelta(days=1)
    return starts


def run_outcome(run: WatchActionRun) -> ActivityRowOutcome:
    """What a listed run was, from the run alone. Raises for a run no list
    holds (a succeeded run of a step that neither filters nor sends)."""
    if run.completed_at is None:
        return ActivityRowOutcome.WAITING
    if run.state == _RUN.GATED:
        return ActivityRowOutcome.FILTERED_OUT
    if run.state in _GAVE_UP:
        return ActivityRowOutcome.FAILED
    if run.state == _RUN.SUCCEEDED and run.kind in delivery_action_kinds():
        return ActivityRowOutcome.DELIVERED
    if run.state == _RUN.SUCCEEDED and run.kind in filter_kinds():
        return ActivityRowOutcome.PASSED
    raise ValueError(f"no Activity list holds a {run.state} {run.kind} run")


def _newest_page(runs: QuerySet[WatchActionRun], after: Cursor | None, limit: int) -> QuerySet[WatchActionRun]:
    """One page of `runs`, newest by when they finished then id, continuing
    past `after` (earlier, or the same time with a smaller id). The separate
    `completed_at <= edge` is what lets the index walk start at the cursor;
    the OR alone would be a filter on every row since the newest."""
    if after is not None:
        runs = runs.filter(completed_at__lte=after.at).filter(Q(completed_at__lt=after.at) | Q(id__lt=after.id))
    return runs.order_by(*_NEWEST)[:limit]


def _merged_page(slices: list[QuerySet[WatchActionRun]], after: Cursor | None, limit: int) -> list[WatchActionRun]:
    """Each slice's newest page, merged into one query and one page:
    Postgres merges the slices' ordered pages (a Merge Append) and stops at
    the page, so it reads at most slices x `limit` rows."""
    pages = [_newest_page(runs, after, limit) for runs in slices]
    if len(pages) <= 1:
        return list(pages[0]) if pages else []
    return list(pages[0].union(*pages[1:], all=True).order_by(*_NEWEST)[:limit])


class AccountActivityMixin:
    """The Activity read's pages and counts, over the account's watches or one."""

    account_id: str

    def _runs(self, watch_id: str | None) -> QuerySet[WatchActionRun]:
        runs = WatchActionRun.objects.filter(account_id=self.account_id)
        return runs if watch_id is None else runs.filter(watch_id=watch_id)

    def has_runs(self) -> bool:
        """Whether the account has any run; one query that stops at the first
        row."""
        return self._runs(None).exists()

    def _finished(self, *, since: datetime, until: datetime | None, watch_id: str | None) -> QuerySet[WatchActionRun]:
        """The runs that finished in [since, until)."""
        runs = self._runs(watch_id).filter(completed_at__gte=since)
        return runs if until is None else runs.filter(completed_at__lt=until)

    def queue_page(
        self, *, watch_id: str | None = None, after: str | None = None, limit: int = 50
    ) -> builtins.list[WatchActionRun]:
        """The waiting list: the queue, newest queued first (by id, a ULID
        minted when the run was queued), one page past the run id `after`."""
        queue = self._runs(watch_id).filter(completed_at__isnull=True)
        if after is not None:
            queue = queue.filter(id__lt=after)
        return list(queue.order_by("-id")[:limit])

    def activity_page(
        self,
        listed: ActivityList,
        *,
        since: datetime,
        until: datetime | None,
        watch_id: str | None = None,
        after: Cursor | None = None,
        limit: int = 50,
    ) -> builtins.list[WatchActionRun]:
        """A finished list's runs (not waiting: `queue_page`), newest first
        by when they finished, one page past `after`: the range's slices,
        merged."""
        finished = self._finished(since=since, until=until, watch_id=watch_id)
        slices = [finished.filter(state=state, kind=kind) for state, kind in _slices(listed)]
        return _merged_page(slices, after, limit)

    def _finished_slices(
        self, *, since: datetime, until: datetime | None, watch_id: str | None
    ) -> QuerySet[WatchActionRun]:
        """The runs the counts read: finished in [since, until) in a state and
        kind a list counts, from `watchrun_acct_state_kind_idx`'s slices."""
        return self._finished(since=since, until=until, watch_id=watch_id).filter(
            state__in=_FINISHED, kind__in=action_kinds()
        )

    def activity_counts(
        self, *, since: datetime, until: datetime | None, watch_id: str | None = None, queue: bool = True
    ) -> dict[str, Counter[ActivityList]]:
        """Each watch's runs per list: finished in [since, until), and (with
        `queue`) the queue now for waiting. Two grouped queries: the finished
        runs by (watch, state, kind), one index scan over every run the
        account finished in the range, and the queue by watch. A watch with
        nothing is absent. Counts what the lists list, slice for slice."""
        finished = self._finished_slices(since=since, until=until, watch_id=watch_id)
        counts: dict[str, Counter[ActivityList]] = defaultdict(Counter)
        fold = _Fold()
        grouped = finished.values("watch_id", "state", "kind").annotate(n=Count("id"))
        for watch, state, kind, n in grouped.values_list("watch_id", "state", "kind", "n"):
            fold.add(counts[str(watch)], state, kind, n)
        if not queue:
            return counts
        queue_runs = self._runs(watch_id).filter(completed_at__isnull=True)
        for watch, n in queue_runs.values("watch_id").annotate(n=Count("id")).values_list("watch_id", "n"):
            counts[str(watch)][ActivityList.WAITING] += n
        return counts

    def activity_series(
        self, *, since: datetime, until: datetime, tz: ZoneInfo, watch_id: str | None = None
    ) -> tuple[ActivitySeriesStep, list[tuple[datetime, Counter[ActivityList]]]]:
        """The counts over time: every bucket of [since, until) in `tz` (an
        hour for two days or less, else a day), each with its runs per list
        as `activity_counts` folds them, so the buckets add up to the
        figures. One grouped query over the same slices, by bucket, state and
        kind; at most 366 buckets (a range reaches back a year at most)."""
        step = series_step(since, until)
        trunc = (TruncHour if step == ActivitySeriesStep.HOUR else TruncDay)("completed_at", tzinfo=tz)
        grouped = (
            self._finished_slices(since=since, until=until, watch_id=watch_id)
            .annotate(bucket=trunc)
            .values("bucket", "state", "kind")
            .annotate(n=Count("id"))
            .values_list("bucket", "state", "kind", "n")
        )
        by_start: dict[datetime, Counter[ActivityList]] = {
            start.astimezone(UTC): Counter() for start in _buckets(since, until, tz, step)
        }
        fold = _Fold()
        for bucket, state, kind, n in grouped:
            counted = by_start.get(bucket.astimezone(UTC))
            if counted is None:
                # The query keeps to [since, until): a bucket outside them is a
                # bucketing bug, not data to drop.
                raise ValueError(f"run bucket {bucket.isoformat()} outside {since.isoformat()} to {until.isoformat()}")
            fold.add(counted, state, kind, n)
        return step, [(start.astimezone(tz), counted) for start, counted in by_start.items()]
