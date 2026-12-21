"""The Activity read across an account's watches: what happened to items
(`GET /v1/activity?outcome=`), and the range's figures with each watch's share
and the account's setup (`GET /v1/activity/summary`). Both take `?watch=` to
narrow to one watch and the summary's range (`parse_summary_range`)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_after, parse_limit
from common.fields import is_valid_ulid
from common.keyset import decode_cursor, encode_cursor
from feeds.services import FeedItemService, FeedService
from openmagpie_schema.watch import (
    ActivityFigures,
    ActivityItem,
    ActivityListResponse,
    ActivityPoint,
    ActivitySeries,
    ActivityStep,
    ActivitySummary,
    ActivityWatch,
    ActivityWatchFigures,
)
from openmagpie_schema.watch_enums import ActivityList, choices

from ..api import WatchNotFound, WatchSvcMixin
from ..models import Watch, WatchActionRun
from ..serializers.audit import run_feed_item_wire, run_feed_wire, watch_action_run_wire
from ..serializers.steps import resource_names_of
from ..services.activity_setup import ActivitySetupService
from ..services.runs import run_outcome
from .summary import SUMMARY_MAX_DAYS, SUMMARY_REACH_SLACK, parse_summary_range


def _figures(counts: Counter[ActivityList]) -> ActivityFigures:
    return ActivityFigures(
        judged=counts[ActivityList.JUDGED],
        filtered_out=counts[ActivityList.FILTERED_OUT],
        delivered=counts[ActivityList.DELIVERED],
        failed=counts[ActivityList.FAILED],
        waiting=counts[ActivityList.WAITING],
    )


def _watch_row(watch: Watch) -> ActivityWatch:
    return ActivityWatch(id=str(watch.id), name=watch.name, is_active=watch.is_active)


class _ActivityView(WatchSvcMixin, AccountScopedAPIView):
    """What both reads share: the `?watch=` they narrow to."""

    def watch_rows(self, ids: Iterable[str]) -> dict[str, ActivityWatch]:
        """The named watches among `ids`, by id; one query. A watch deleted
        since its runs is absent."""
        return {watch_id: _watch_row(watch) for watch_id, watch in self.watch_svc.get_many(ids).items()}

    def watch_scope(self) -> Watch | None:
        """The `?watch=` watch, one of the account's (a 404 otherwise, as any
        watch-scoped read; anything that isn't an id never reaches a query),
        or None for every watch."""
        watch_id = self.request.query_params.get("watch")
        if not watch_id:
            return None
        if not is_valid_ulid(watch_id):
            raise WatchNotFound(watch_id)
        try:
            return self.watch_svc.get(watch_id)
        except Watch.DoesNotExist as exc:
            raise WatchNotFound(watch_id) from exc


class ActivityListView(_ActivityView):
    """GET /v1/activity?outcome=: the runs on that list across the
    account's watches (or `?watch=`'s), newest first by when they finished
    (waiting: newest queued first, by id), in the summary's range (waiting:
    the queue now). Each row is an item's run in a watch, labelled from the run alone (`run_outcome`). Paged by `next_cursor`
    (`?after=`: an opaque (time, id) cursor, or for waiting the last run's
    id), one row past the page proving there's more. A fixed number of
    queries whatever the page: the page (one query over the list's
    slices), then the watches, the steps, their resources' names, the items
    and their feeds."""

    def get(self, request):
        raw = request.query_params.get("outcome")
        try:
            listed = ActivityList(raw)
        except ValueError:
            problem = "outcome is required" if not raw else f"unknown outcome {raw!r}"
            return Response(
                {"outcome": [f"{problem}; known: {choices(ActivityList)}"]}, status=status.HTTP_400_BAD_REQUEST
            )
        scope = self.watch_scope()
        watch_id = str(scope.id) if scope is not None else None
        asked, bad = parse_summary_range(request)
        if bad is not None or asked is None:
            return bad
        limit = parse_limit(request)
        if listed == ActivityList.WAITING:
            # The queue pages by id; the finished lists by (time, id).
            runs = self.run_svc.queue_page(watch_id=watch_id, after=parse_after(request), limit=limit + 1)
        else:
            raw_after = request.query_params.get("after")
            after = decode_cursor(raw_after) if raw_after else None
            runs = self.run_svc.activity_page(
                listed, since=asked.since, until=asked.until, watch_id=watch_id, after=after, limit=limit + 1
            )
        has_more = len(runs) > limit
        runs = runs[:limit]
        next_cursor = None
        if has_more:
            last = runs[-1]
            waiting = listed == ActivityList.WAITING
            next_cursor = str(last.id) if waiting else encode_cursor(last.completed_at, str(last.id))
        rows = self._rows(runs)
        return Response(self._page(rows, next_cursor=next_cursor).model_dump(mode="json"))

    def _rows(self, runs: list[WatchActionRun]) -> list[ActivityItem]:
        """Each run's row, labelled by `run_outcome`. A run the serializer
        can't render is left out (it logs the first)."""
        return [
            ActivityItem(outcome=run_outcome(run), run=wire)
            for run in runs
            if (wire := watch_action_run_wire(run)) is not None
        ]

    def _page(self, rows: list[ActivityItem], *, next_cursor: str | None) -> ActivityListResponse:
        """The page with its side tables, each read in one batch."""
        account_id = self.request.account_id
        steps = self.action_svc.get_many({row.run.action_id for row in rows})
        names = resource_names_of(list(steps.values()))
        actions = {
            step_id: ActivityStep(
                id=step_id,
                kind=str(step.kind),
                rank=step.rank,
                resource_name=names.get(resource) if (resource := step.known_resource) else None,
            )
            for step_id, step in steps.items()
        }
        items = FeedItemService(account_id=account_id).get_many([row.run.feed_item_id for row in rows])
        feeds = FeedService(account_id=account_id).get_many({str(item.feed_id) for item in items.values()})
        return ActivityListResponse(
            items=rows,
            next_cursor=next_cursor,
            watches=self.watch_rows({row.run.watch_id for row in rows}),
            actions=actions,
            feed_items={item_id: run_feed_item_wire(item) for item_id, item in items.items()},
            feeds={feed_id: run_feed_wire(feed) for feed_id, feed in feeds.items()},
        )


def _total(counts: dict[str, Counter[ActivityList]]) -> Counter[ActivityList]:
    total: Counter[ActivityList] = Counter()
    for watch_counts in counts.values():
        total.update(watch_counts)
    return total


class ActivitySummaryView(_ActivityView):
    """GET /v1/activity/summary: the range's figures across the account's
    watches (or `?watch=`'s), each watch with something in the range (or the
    one asked) by name, the previous range's figures for each one's change,
    and the account's setup (account-wide). A fixed number of queries: the
    two grouped counts, the previous range's, the watches (none more when
    `?watch=` is asked: its watch is read once), the setup's checks."""

    def _previous(self, since, until, watch_id: str | None) -> ActivityFigures | None:
        """The figures over the range of the same length just before this
        one (no queue: it's now); None when it would reach back further than
        a range may."""
        now = timezone.now()
        start = since - ((until or now) - since)
        if now - start > timedelta(days=SUMMARY_MAX_DAYS) + SUMMARY_REACH_SLACK:
            return None
        counts = self.run_svc.activity_counts(since=start, until=since, watch_id=watch_id, queue=False)
        return _figures(_total(counts))

    def get(self, request):
        scope = self.watch_scope()
        watch_id = str(scope.id) if scope is not None else None
        asked, bad = parse_summary_range(request)
        if bad is not None or asked is None:
            return bad
        counts = self.run_svc.activity_counts(since=asked.since, until=asked.until, watch_id=watch_id)
        # The asked watch is already read; the rest by the ids the counts name.
        named = {str(scope.id): _watch_row(scope)} if scope is not None else self.watch_rows(set(counts))
        watches = sorted(
            (
                ActivityWatchFigures(id=wid, name=row.name, is_active=row.is_active, figures=_figures(counts[wid]))
                for wid, row in named.items()
            ),
            key=lambda row: (row.name.lower(), row.id),
        )
        summary = ActivitySummary(
            window=asked.window,
            since=asked.since,
            until=asked.until,
            figures=_figures(_total(counts)),
            previous=self._previous(asked.since, asked.until, watch_id),
            watches=watches,
            setup=ActivitySetupService(account_id=request.account_id).setup(),
        )
        return Response(summary.model_dump(mode="json"))


class ActivitySeriesView(_ActivityView):
    """GET /v1/activity/series?tz=: the summary's figures over time across
    the account's watches (or `?watch=`'s), over the summary's range, a point
    per hour (a range of two days or less) or per day in the reader's time
    zone (`?tz=`, an IANA name; none is UTC). Every bucket is present, so the
    points add up to the figures. One grouped query."""

    def get(self, request):
        scope = self.watch_scope()
        asked, bad = parse_summary_range(request)
        if bad is not None or asked is None:
            return bad
        raw_tz = request.query_params.get("tz") or "UTC"
        try:
            tz = ZoneInfo(raw_tz)
        except (ZoneInfoNotFoundError, ValueError):
            return Response({"tz": [f"unknown time zone {raw_tz!r}"]}, status=status.HTTP_400_BAD_REQUEST)
        step, buckets = self.run_svc.activity_series(
            since=asked.since,
            until=asked.until or timezone.now(),
            tz=tz,
            watch_id=str(scope.id) if scope is not None else None,
        )
        series = ActivitySeries(
            tz=raw_tz,
            step=step,
            points=[
                ActivityPoint(
                    start=start,
                    judged=counted[ActivityList.JUDGED],
                    filtered_out=counted[ActivityList.FILTERED_OUT],
                    delivered=counted[ActivityList.DELIVERED],
                    failed=counted[ActivityList.FAILED],
                )
                for start, counted in buckets
            ],
        )
        return Response(series.model_dump(mode="json"))
