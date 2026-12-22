"""ActivitySeriesMixin: Activity's figures over time (`GET /v1/activity/series`),
a bucket per hour or day in the reader's time zone, counted as the figures
are (`AccountActivityMixin`'s fold and querysets), so the buckets add up.

A bucket is the instant its local hour or day starts. An hour's is computed
the same way in the query and here: the moment less the local minutes past
the hour (every zone's offset is whole minutes), so the hour a fall-back
repeats is two buckets and a half-hour zone's hours start at :30. A day's is
its local midnight (`TruncDay` in the zone).

Split out of `AccountActivityMixin` (`_activity.py`) for the 350-line cap;
account-scoped like its host (reads `self.account_id`).
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from datetime import UTC, datetime, time, timedelta
from functools import cache
from typing import override
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import connection
from django.db.models import Count, DateTimeField, Func, Value
from django.db.models.functions import TruncDay

from openmagpie_schema.watch_enums import ActivityList, ActivitySeriesBucket

from ._activity import AccountActivityMixin, _Fold

# A summary range reaches a year back at most (views/summary.py's
# SUMMARY_MAX_DAYS, an end past now read as now): the most a series spans.
_MAX_SPAN = timedelta(days=370)
# How far apart two local hour starts can be in UTC minutes (a zone's offset
# is a multiple of 15 minutes), what `_hour_starts` steps by.
_OFFSET_STEP = timedelta(minutes=15)


@cache
def _database_zones() -> frozenset[str]:
    """The time zone names the database converts with, read once a process."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM pg_timezone_names")
        return frozenset(name for (name,) in cursor.fetchall())


def series_zone(name: str) -> ZoneInfo:
    """The time zone a series buckets in, by IANA name. Both Python (the
    buckets) and the database (the runs' buckets) convert with it, so a name
    either doesn't know raises ValueError."""
    try:
        tz = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown time zone {name!r}") from exc
    if name not in _database_zones():
        raise ValueError(f"unknown time zone {name!r}")
    return tz


def series_bucket(since: datetime, until: datetime) -> ActivitySeriesBucket:
    """A series' bucket: an hour for a range of two days or less, else a day."""
    return ActivitySeriesBucket.HOUR if until - since <= timedelta(days=2) else ActivitySeriesBucket.DAY


class _LocalHourStart(Func):
    """The instant the local hour holding a moment started: the moment to the
    minute, less the local minutes past the hour (`_hour_start` in SQL)."""

    output_field = DateTimeField()

    @override
    def as_sql(self, compiler, connection, function=None, template=None, arg_joiner=None, **extra_context):
        column, zone = self.get_source_expressions()
        col_sql, col_params = compiler.compile(column)
        zone_sql, zone_params = compiler.compile(zone)
        sql = (
            f"(DATE_TRUNC('minute', {col_sql}) - "
            f"EXTRACT(MINUTE FROM {col_sql} AT TIME ZONE {zone_sql}) * INTERVAL '1 minute')"
        )
        return sql, (*col_params, *col_params, *zone_params)


def _hour_start(at: datetime, tz: ZoneInfo) -> datetime:
    """The instant the local hour holding `at` started (`_LocalHourStart`)."""
    local = at.astimezone(tz)
    return at.replace(second=0, microsecond=0) - timedelta(minutes=local.minute)


def _buckets(since: datetime, until: datetime, tz: ZoneInfo, step: ActivitySeriesBucket) -> list[datetime]:
    """Every bucket's start, as an instant, from the one holding `since` to the
    one holding the moment before `until`, in `tz`: each local hour's start
    (so a fall-back day has 25), or each local midnight. Raises for a span
    past `_MAX_SPAN`."""
    if until - since > _MAX_SPAN:
        raise ValueError(f"a series spans at most {_MAX_SPAN.days} days, not {until - since}")
    if step == ActivitySeriesBucket.HOUR:
        starts = [_hour_start(since, tz)]
        at = starts[0] + _OFFSET_STEP
        while at < until:
            if at.astimezone(tz).minute == 0:
                starts.append(at)
            at += _OFFSET_STEP
        return starts
    day, end = since.astimezone(tz).date(), (until - timedelta(microseconds=1)).astimezone(tz).date()
    starts = []
    while day <= end:
        starts.append(datetime.combine(day, time(), tzinfo=tz).astimezone(UTC))
        day += timedelta(days=1)
    return starts


class ActivitySeriesMixin(AccountActivityMixin):
    """The Activity figures over time, over the account's watches or one."""

    def activity_series(
        self, *, since: datetime, until: datetime, tz: ZoneInfo, watch_id: str | None = None
    ) -> tuple[ActivitySeriesBucket, list[tuple[datetime, Counter[ActivityList]]]]:
        """The counts over time: every bucket of [since, until) in `tz` (an
        hour for two days or less, else a day), folded as `activity_counts`
        folds them, so the buckets add up to the figures. Two grouped queries
        (finished runs, entries); at most `_MAX_SPAN` of days (`_buckets`)."""
        step = series_bucket(since, until)

        def bucket(column: str):
            if step == ActivitySeriesBucket.HOUR:
                return _LocalHourStart(column, Value(tz.key))
            return TruncDay(column, tzinfo=tz)

        entered = (
            self._entered(since=since, until=until, watch_id=watch_id)
            .annotate(bucket=bucket("created_at"))
            .values("bucket")
            .annotate(n=Count("id"))
            .values_list("bucket", "n")
        )
        grouped = (
            self._finished_slices(since=since, until=until, watch_id=watch_id)
            .annotate(bucket=bucket("completed_at"))
            .values("bucket", "state", "kind")
            .annotate(n=Count("id"))
            .values_list("bucket", "state", "kind", "n")
        )
        starts = [start.astimezone(UTC) for start in _buckets(since, until, tz, step)]
        by_start: dict[datetime, Counter[ActivityList]] = {start: Counter() for start in starts}

        def at(key: datetime) -> Counter[ActivityList]:
            # The bar holding the query's bucket: the last start at or before
            # it. Across a half-hour clock change a run's hour start can fall
            # between two bars' starts; it still belongs to the earlier one.
            index = bisect_right(starts, key.astimezone(UTC)) - 1
            if index < 0:
                # The queries keep to [since, until): a bucket before the first
                # bar is a bucketing bug, not data to drop.
                raise ValueError(f"run bucket {key.isoformat()} before {since.isoformat()}")
            return by_start[starts[index]]

        fold = _Fold()
        for start, state, kind, n in grouped:
            fold.add(at(start), state, kind, n)
        for start, n in entered:
            at(start)[ActivityList.ENTERED] += n
        return step, [(start.astimezone(tz), counted) for start, counted in by_start.items()]
