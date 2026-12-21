"""Activity across an account's watches: what happened to items in each watch
(`GET /v1/activity`), and the range's figures with each watch's share and the
account's setup (`GET /v1/activity/summary`). Each outcome is a fact about one
run, its state and its step's kind (`ActivityList`, `ActivityRowOutcome`)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from ..watch_enums import ActivityRowOutcome, ActivitySeriesStep, WatchActivityWindow
from ._runs import RunFeed, RunFeedItem, WatchActionRunWire


class ActivityItem(BaseModel):
    """One run of an item in a watch and what it was (`outcome`). The item,
    its feed, the step and the watch are in the response's side tables, by
    the run's ids."""

    outcome: ActivityRowOutcome
    run: WatchActionRunWire


class ActivityWatch(BaseModel):
    """A watch as an Activity row or figure names it."""

    id: str
    name: str
    is_active: bool


class ActivityStep(BaseModel):
    """A step as an Activity row names it: its kind (open: a plugin's kind is
    any string), its place in the chain (`rank`, from 0), and the name of the
    saved resource it sends to (null when none, or gone). Its settings are
    its own read (`/v1/actions/<id>`)."""

    id: str
    kind: str
    rank: int
    resource_name: str | None = None


class ActivityListResponse(BaseModel):
    """`GET /v1/activity?outcome=`: the runs with that outcome across the
    account's watches (or one, `?watch=`), newest first, paged by
    `next_cursor` (null exactly when nothing is left). The side tables are
    keyed by the runs' ids: `watches` by `watch_id`, `actions` by `action_id`
    (the step: its kind, its place, what it sends to), `feed_items` by
    `feed_item_id`, `feeds` by the item's `feed_id`. Any entry may be absent
    (a deleted watch or step, a pruned item or feed) and the row renders by
    id."""

    items: list[ActivityItem] = Field(default_factory=list)
    next_cursor: str | None = None
    watches: dict[str, ActivityWatch] = Field(default_factory=dict)
    actions: dict[str, ActivityStep] = Field(default_factory=dict)
    feed_items: dict[str, RunFeedItem] = Field(default_factory=dict)
    feeds: dict[str, RunFeed] = Field(default_factory=dict)


class ActivityFigures(BaseModel):
    """Runs per list (`ActivityList`): finished in the summary's range,
    except `waiting`, which is the queue now (no range). Events, not items:
    an item sent to two receivers is two deliveries, and an item two filters
    decided on is two judgements. `judged` includes the filter runs
    `filtered_out` counts, so the figures don't add up to a total."""

    judged: int = 0
    filtered_out: int = 0
    delivered: int = 0
    failed: int = 0
    waiting: int = 0


class ActivityWatchFigures(ActivityWatch):
    """One watch's share of the figures."""

    figures: ActivityFigures = Field(default_factory=ActivityFigures)


class ActivitySetup(BaseModel):
    """What the account has, for a first-run guide: a feed, a watch, a live
    watch, a filter step, a step that sends to a receiver, and any activity
    at all. Account-wide, whatever the summary's `?watch=`."""

    feed: bool = False
    watch: bool = False
    live_watch: bool = False
    filter_step: bool = False
    delivery_step: bool = False
    activity: bool = False


class ActivitySummary(BaseModel):
    """`GET /v1/activity/summary`: the range's figures across the account's
    watches (or one, `?watch=`), each watch's share (`watches`: each watch
    with runs finished in the range or waiting now, or only `?watch=`'s, by
    name; runs of a watch deleted since count in `figures` with no share),
    and the account's setup. `window` is the
    preset asked (`?window=`, default the last 7 days), None for a range
    asked by `completed_since` / `completed_until`; `since` / `until` its
    bounds (`until` None: up to now). `previous` is the same figures over the
    range of the same length just before (waiting left at 0: the queue is
    now), for each figure's change; null when that range would reach back
    further than a range may."""

    window: WatchActivityWindow | None = None
    since: datetime
    until: datetime | None = None
    figures: ActivityFigures = Field(default_factory=ActivityFigures)
    previous: ActivityFigures | None = None
    watches: list[ActivityWatchFigures] = Field(default_factory=list)
    setup: ActivitySetup = Field(default_factory=ActivitySetup)


class ActivityPoint(BaseModel):
    """One bucket of `ActivitySeries`: the runs that finished from `start`
    (the bucket's start in the series' time zone) to the next point's, per
    list, counted as the summary's figures are (waiting has none: it's now)."""

    start: datetime
    judged: int = 0
    filtered_out: int = 0
    delivered: int = 0
    failed: int = 0


class ActivitySeries(BaseModel):
    """`GET /v1/activity/series`: the summary's figures over time, a point per
    `step` (an hour for a range of two days or less, else a day) in the
    reader's time zone `tz`, every bucket of the range present, empty ones
    at 0, so their totals are the figures."""

    tz: str
    step: ActivitySeriesStep
    points: list[ActivityPoint] = Field(default_factory=list)
