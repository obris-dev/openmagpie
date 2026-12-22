"""The watch summary's read view: what every step of a watch did over a
range, and the range's parsing (a preset, or bounds on when runs finished;
Activity's, which shares it, ranges its entered list on when runs were
created).
Its own module beside the run and delivery reads (`views/audit.py`), whose
window helpers it shares."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import NamedTuple

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from openmagpie_schema.run_windows import RUN_WINDOW_DEFAULT_SPAN, resolve_window_value
from openmagpie_schema.watch import WatchRunSummary, WatchStepRunCounts
from openmagpie_schema.watch_enums import WatchActivityWindow

from ..api import WatchScopedAPIView
from .audit import _parse_window, _window_bounds


class SummaryRange(NamedTuple):
    """A watch summary's resolved range: the preset it was asked by (None
    for one asked by its bounds), the bounds, and the moment it was resolved
    against (`now`: a range to now ends there, so every read of it ends at
    the same instant)."""

    window: WatchActivityWindow | None
    since: datetime
    until: datetime | None
    now: datetime


# How far back a summary's range can reach: its counts group every run the
# chain finished (Activity's entered: was created) in the range, so an older start is refused rather than a
# whole history scanned on the request path. The web's range picker stops at
# the same day (`MAX_RANGE_DAYS` in watches/_lib/range.ts), counted in the
# reader's calendar days, so its earliest start can be a little more than 365
# times 24 hours back (late in the day, across a daylight saving change, or on
# a clock a little ahead of this one): the slack accepts those.
SUMMARY_MAX_DAYS = 365
SUMMARY_REACH_SLACK = timedelta(days=2)
SUMMARY_RANGE_PARAMS = ("completed_since", "completed_until")


def parse_summary_range(request) -> tuple[SummaryRange | None, Response | None]:
    """The watch summary's range: a `?window=` preset (default the last 7
    days), or `?completed_since=` / `?completed_until=` (when runs finished,
    and for Activity's entered when they were created:
    a relative duration like `36h` or an ISO time, the run list's grammar),
    which leave the window None. A lone `completed_until` reaches back the
    default span. A 400, under the param that's wrong: a value that doesn't
    read, a window with bounds, a start in the future or more than
    SUMMARY_MAX_DAYS back, an end not after the start. An end past now reads
    as up to now (the web's range for today ends at midnight), so a range
    lies within the last SUMMARY_MAX_DAYS."""
    now = timezone.now()
    raw = {param: value for param in SUMMARY_RANGE_PARAMS if (value := request.query_params.get(param))}

    def refuse(param: str, message: str) -> tuple[None, Response]:
        return None, Response({param: [message]}, status=status.HTTP_400_BAD_REQUEST)

    if not raw:
        window, bad = _parse_window(request)
        since, until = _window_bounds(window, now)
        return SummaryRange(window, since, until, now), bad
    if request.query_params.get("window"):
        return refuse("window", "ask for a window or for completed_since / completed_until, not both")
    bounds: dict[str, datetime] = {}
    for param, value in raw.items():
        try:
            bounds[param] = resolve_window_value(value, now=now)
        except ValueError as exc:
            return refuse(param, str(exc))
    until = bounds.get("completed_until")
    since = bounds.get("completed_since")
    # A lone end reaches back the default span; a start it derives is refused
    # under the end, the param the caller sent.
    since_param = "completed_since"
    if since is None and until is not None:
        since_param = "completed_until"
        try:
            since = until - RUN_WINDOW_DEFAULT_SPAN
        except OverflowError:
            return refuse(since_param, "too early to reach back from")
    if since is None:
        since = now
    reaches = (
        "" if since_param == "completed_since" else f" (the range starts {RUN_WINDOW_DEFAULT_SPAN.days} days before)"
    )
    if since > now:
        return refuse(since_param, f"must not start in the future{reaches}")
    if now - since > timedelta(days=SUMMARY_MAX_DAYS) + SUMMARY_REACH_SLACK:
        return refuse(since_param, f"must start at most {SUMMARY_MAX_DAYS} days back{reaches}")
    if until is not None and until <= since:
        return refuse("completed_until", "must be after completed_since")
    if until is not None and until >= now:
        until = None  # nothing has happened after now: an end past it is "up to now"
    return SummaryRange(None, since, until, now), None


class WatchSummaryView(WatchScopedAPIView):
    """GET /v1/watches/<watch_id>/summary: what every step of the watch did
    in the `?window=` preset (default the last 7 days) or the
    `?completed_since=` / `?completed_until=` range (`parse_summary_range`;
    finished runs by state)
    and its queue (unfinished runs). A fixed number of queries
    whatever the chain's length: the watch, its chain's ids (only the ids,
    no step configs), and the two grouped counts (a pair per COUNT_BATCH
    steps; plus the request's auth and account lookups)."""

    def get(self, request, watch_id: str):
        asked, bad = parse_summary_range(request)
        if bad is not None or asked is None:
            return bad
        window, since, until, _ = asked
        chain = self.watch_svc.initial_action_ids(self.watch)
        counts = self.run_svc.counts_for_actions(chain, since=since, until=until)
        steps = [
            WatchStepRunCounts(id=step, finished=counts[step].finished, unfinished=counts[step].unfinished)
            for step in chain
        ]
        return Response(WatchRunSummary(window=window, since=since, until=until, steps=steps).model_dump(mode="json"))
