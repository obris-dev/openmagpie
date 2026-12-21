"""AccountActivityMixin: what happened to items across an account's watches,
for the Activity read (`/v1/activity`, `/v1/activity/summary`).

Read from the runs, never from the chains: each outcome is a fact about one
run, its state and its step's `kind` (on the run since it was queued), so a
chain edited since doesn't rewrite what already happened (`ActivityList`).
A gated run is an item filtered out, one that gave up (failed on its last try,
or errored) a failure, an unfinished one an item waiting, a succeeded run of a
delivery kind a delivery. A run with no prior run is where its item entered
its watch (the trigger's, or a first-step backfill's: every other run records
the run that caused it), counted when it was created.

Each finished list is one slice per (state, kind) it covers, read newest first
from `watchrun_acct_state_kind_idx (account_id, state, kind, -completed_at,
-id, watch_id)`: each slice stops at the page, and the slices are merged in one
query, so a page reads at most slices x (page + 1) rows whatever the range, the
slice count set by the server's kinds. Entered reads the entries created in
the range newest first (`watchrun_acct_entered_idx`), one walk. Waiting reads
the queue newest queued first by id (`watchrun_acct_queue_idx`), which no
range bounds.

Kinds are the action registry's, read live: a finished run of a kind this
server no longer has (a plugin removed) drops out of the finished lists and
their counts alike, a read that degrades rather than fails. Entered and
waiting read no kinds.

Split out of `WatchActionRunService` (`_service.py`) so it stays under the
350-line cap; account-scoped like its host (reads `self.account_id`).
"""

from __future__ import annotations

import builtins
from collections import Counter, defaultdict
from datetime import UTC, datetime, time, timedelta
from typing import Literal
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
from watches.actions.registry import action_kinds, delivery_action_kinds
from watches.models import WatchActionRun

_RUN = WatchActionRunState
# A finished run in one of these gave up (its last try failed, or it errored).
_GAVE_UP = FAILED_STATES
# The states a finished outcome can be in: what the counts read.
_FINISHED = (_RUN.SUCCEEDED, _RUN.GATED, *_GAVE_UP)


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
    (`delivery_action_kinds`), so it reads the fewest slices. Entered and
    waiting aren't slices (`_entered`, `queue_page`).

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
    else:
        raise ValueError(f"activity has no finished list for {listed!r}")
    return sorted(pairs)


class _Fold:
    """How a finished run counts toward the lists, one rule for the figures
    and the series alike, so their totals agree: gated is filtered out, gave
    up is failed, a succeeded delivery kind is delivered. Entered is counted
    from the entries (`_entered`), not the finished runs."""

    def __init__(self) -> None:
        self.sending = delivery_action_kinds()

    def add(self, counted: Counter[ActivityList], state: str, kind: str, n: int) -> None:
        if state == _RUN.GATED:
            counted[ActivityList.FILTERED_OUT] += n
        elif state in _GAVE_UP:
            counted[ActivityList.FAILED] += n
        elif kind in self.sending:
            counted[ActivityList.DELIVERED] += n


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
    """What a listed run was, from the run alone. A succeeded run of a step
    that sends to no receiver passed (a filter let the item through; a log or
    extract step, listed as where an item entered, handled it). Every
    finished state has an outcome (an entered list holds a first step's run
    in any of them); raises for a finished run in a state it doesn't know."""
    if run.completed_at is None:
        return ActivityRowOutcome.WAITING
    if run.state == _RUN.GATED:
        return ActivityRowOutcome.FILTERED_OUT
    if run.state in _GAVE_UP:
        return ActivityRowOutcome.FAILED
    if run.state == _RUN.SUCCEEDED and run.kind in delivery_action_kinds():
        return ActivityRowOutcome.DELIVERED
    if run.state == _RUN.SUCCEEDED:
        return ActivityRowOutcome.PASSED
    if run.state == _RUN.SKIPPED:
        return ActivityRowOutcome.SKIPPED
    raise ValueError(f"no Activity list holds a {run.state} {run.kind} run")


_PagedBy = Literal["created_at", "completed_at"]


def _paged_by(listed: ActivityList) -> _PagedBy:
    """The time a list is newest first by, and pages by: entered by when its
    runs were created (when their items came in), every other finished list
    by when they finished. What the page, the merge and the cursor
    (`page_time`) read; `_entered` and `_finished` range on the same columns.
    Raises for waiting (it pages by id) and for a list it doesn't know."""
    match listed:
        case ActivityList.ENTERED:
            return "created_at"
        case ActivityList.FILTERED_OUT | ActivityList.DELIVERED | ActivityList.FAILED:
            return "completed_at"
        case ActivityList.WAITING:
            raise ValueError("waiting pages by id, not time")
    raise ValueError(f"no page time for {listed!r}")


def page_time(listed: ActivityList, run: WatchActionRun) -> datetime:
    """The time a list's page continues from at `run` (`_paged_by`). Raises
    for waiting or a run without that time."""
    at = getattr(run, _paged_by(listed))
    if at is None:
        raise ValueError(f"run {run.id} has no {listed} time")
    return at


def _newest_page(
    runs: QuerySet[WatchActionRun], after: Cursor | None, limit: int, at: _PagedBy
) -> QuerySet[WatchActionRun]:
    """One page of `runs`, newest by `at` (when they finished; for entered,
    when they were created) then id, continuing past `after` (earlier, or
    the same time with a smaller id). The separate `at <= edge` is what lets
    the index walk start at the cursor; the OR alone would be a filter on
    every row since the newest."""
    if after is not None:
        runs = runs.filter(**{f"{at}__lte": after.at}).filter(Q(**{f"{at}__lt": after.at}) | Q(id__lt=after.id))
    return runs.order_by(f"-{at}", "-id")[:limit]


def _merged_page(
    slices: list[QuerySet[WatchActionRun]], after: Cursor | None, limit: int, at: _PagedBy
) -> list[WatchActionRun]:
    """Each slice's newest page, merged into one query and one page:
    Postgres merges the slices' ordered pages (a Merge Append) and stops at
    the page, so it reads at most slices x `limit` rows."""
    pages = [_newest_page(runs, after, limit, at) for runs in slices]
    if len(pages) <= 1:
        return list(pages[0]) if pages else []
    return list(pages[0].union(*pages[1:], all=True).order_by(f"-{at}", "-id")[:limit])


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

    def _entered(self, *, since: datetime, until: datetime | None, watch_id: str | None) -> QuerySet[WatchActionRun]:
        """Where items entered their watches in [since, until): the runs with
        no prior run (one per item per watch: `_priors` leaves it blank only
        for an item with no entry in the watch), by when they were created, from
        `watchrun_acct_entered_idx`. Reads every entry in the range, as the
        counts read every finished run in it; with `?watch=` a page checks
        the watch on each entry, as the slices do."""
        runs = self._runs(watch_id).filter(prior_run_id="", created_at__gte=since)
        return runs if until is None else runs.filter(created_at__lt=until)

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
        """A list's runs (not waiting: `queue_page`), one page past `after`:
        entered's newest created first (`page_time`), the rest newest
        finished first, the range's slices merged."""
        if listed == ActivityList.ENTERED:
            entered = self._entered(since=since, until=until, watch_id=watch_id)
            return list(_newest_page(entered, after, limit, _paged_by(listed)))
        finished = self._finished(since=since, until=until, watch_id=watch_id)
        slices = [finished.filter(state=state, kind=kind) for state, kind in _slices(listed)]
        return _merged_page(slices, after, limit, _paged_by(listed))

    def _finished_slices(
        self, *, since: datetime, until: datetime | None, watch_id: str | None
    ) -> QuerySet[WatchActionRun]:
        """The runs the counts read: finished in [since, until) in a state and
        kind a list counts, from `watchrun_acct_state_kind_idx`'s slices."""
        return self._finished(since=since, until=until, watch_id=watch_id).filter(
            state__in=_FINISHED, kind__in=action_kinds()
        )

    def activity_counts(
        self, *, since: datetime, until: datetime | None, watch_id: str | None = None
    ) -> dict[str, Counter[ActivityList]]:
        """Each watch's count per list: the runs that finished in [since,
        until), the items that entered in it, and the queue now for waiting. Three grouped queries: the finished
        runs by (watch, state, kind), one index scan over every run the
        account finished in the range; the entries created in the range by
        watch; and the queue by watch. A watch with
        nothing is absent. Counts what the lists list."""
        finished = self._finished_slices(since=since, until=until, watch_id=watch_id)
        counts: dict[str, Counter[ActivityList]] = defaultdict(Counter)
        fold = _Fold()
        grouped = finished.values("watch_id", "state", "kind").annotate(n=Count("id"))
        for watch, state, kind, n in grouped.values_list("watch_id", "state", "kind", "n"):
            # Into a fresh counter: a run no list counts (a pass) leaves no
            # trace, so a watch with nothing on any list stays absent.
            counted: Counter[ActivityList] = Counter()
            fold.add(counted, state, kind, n)
            if counted:
                counts[str(watch)].update(counted)
        entered = self._entered(since=since, until=until, watch_id=watch_id)
        for watch, n in entered.values("watch_id").annotate(n=Count("id")).values_list("watch_id", "n"):
            counts[str(watch)][ActivityList.ENTERED] += n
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
        figures. Two grouped queries, the finished runs by bucket, state and
        kind and the entries by bucket of when they were created; at most 366
        buckets (a range reaches back a year at most)."""
        step = series_step(since, until)
        trunc = TruncHour if step == ActivitySeriesStep.HOUR else TruncDay
        entered = (
            self._entered(since=since, until=until, watch_id=watch_id)
            .annotate(bucket=trunc("created_at", tzinfo=tz))
            .values("bucket")
            .annotate(n=Count("id"))
            .values_list("bucket", "n")
        )
        grouped = (
            self._finished_slices(since=since, until=until, watch_id=watch_id)
            .annotate(bucket=trunc("completed_at", tzinfo=tz))
            .values("bucket", "state", "kind")
            .annotate(n=Count("id"))
            .values_list("bucket", "state", "kind", "n")
        )
        by_start: dict[datetime, Counter[ActivityList]] = {
            start.astimezone(UTC): Counter() for start in _buckets(since, until, tz, step)
        }

        def at(bucket: datetime) -> Counter[ActivityList]:
            counted = by_start.get(bucket.astimezone(UTC))
            if counted is None:
                # The queries keep to [since, until): a bucket outside them is
                # a bucketing bug, not data to drop.
                raise ValueError(f"run bucket {bucket.isoformat()} outside {since.isoformat()} to {until.isoformat()}")
            return counted

        fold = _Fold()
        for bucket, state, kind, n in grouped:
            fold.add(at(bucket), state, kind, n)
        for bucket, n in entered:
            at(bucket)[ActivityList.ENTERED] += n
        return step, [(start.astimezone(tz), counted) for start, counted in by_start.items()]
