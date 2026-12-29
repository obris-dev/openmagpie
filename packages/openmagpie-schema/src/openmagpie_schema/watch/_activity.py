"""Activity across an account's watches: what happened to items in each watch
(`GET /v1/activity`), the range's figures with each watch's share and the
account's setup (`GET /v1/activity/summary`), and the figures over time
(`GET /v1/activity/series`). Each stage is a fact about one
run, read from the run alone (`ActivityList`, `ActivityRowStatus`)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from ..watch_enums import ActivityRowStatus, ActivitySeriesBucket, WatchActivityWindow
from ._runs import RunFeed, RunFeedItem, WatchActionRunWire


class ActivityItem(BaseModel):
    """One run of an item in a watch and what it was (`status`). The item,
    its feed, the step and the watch are in the response's side tables, by
    the run's ids."""

    status: ActivityRowStatus
    run: WatchActionRunWire


class ActivityWatch(BaseModel):
    """A watch as an Activity row or figure names it."""

    id: str
    name: str
    is_active: bool


class ActivityStep(BaseModel):
    """A step as an Activity row names it: its kind (open: a plugin's kind is
    any string), its place in the chain (`rank`, from 0), and the name of the
    resource it points at: what it sends to, or the LLM connection it runs
    on (null when none, or gone). Its settings are
    its own read (`/v1/actions/<id>`)."""

    id: str
    kind: str
    rank: int
    resource_name: str | None = None


class ActivityListResponse(BaseModel):
    """`GET /v1/activity?stage=`: the runs on that list across the
    account's watches (or one, `?watch=`), newest first (entered by when
    created, waiting by when queued, the rest by when finished), paged by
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
    """Each list's count (`ActivityList`): `entered` is the items that entered
    a watch in the summary's range (when their run there with no prior run,
    their entry, was created),
    the others the runs that finished in it, except `waiting`, which is the
    queue now (no range). The two are on different clocks, so `filtered_out`
    isn't a share of `entered`. An item enters a watch once (again only when
    a `replace` backfill deletes its entry, which also moves the replaced
    runs' finished counts to when it ran); deliveries are events (an item sent
    to two receivers is two deliveries)."""

    entered: int = 0
    filtered_out: int = 0
    delivered: int = 0
    failed: int = 0
    waiting: int = 0


class ActivityWatchFigures(ActivityWatch):
    """One watch's share of the figures."""

    figures: ActivityFigures = Field(default_factory=ActivityFigures)


class ActivitySetup(BaseModel):
    """What the account has, for a first-run guide: a feed, a watch, a watch
    with a step (any kind: a watch with none never runs), a live watch, a
    filter step, a delivery step (a receiver or the log), and any activity at all.
    Account-wide, whatever the summary's `?watch=`."""

    feed: bool = False
    watch: bool = False
    step: bool = False
    live_watch: bool = False
    filter_step: bool = False
    delivery_step: bool = False
    activity: bool = False


class ActivitySummary(BaseModel):
    """`GET /v1/activity/summary`: the range's figures across the account's
    watches (or one, `?watch=`), each watch's share (`watches`: each watch
    with something in the range (items that entered, runs that finished) or
    waiting now, or only `?watch=`'s, by
    name; runs of a watch deleted since count in `figures` with no share),
    and the account's setup. `window` is the
    preset asked (`?window=`, default the last 7 days), None for a range
    asked by `completed_since` / `completed_until`; `since` / `until` its
    bounds (`until` the moment the figures were counted to, for a range to
    now, so a list or series read with it stops at the same instant), on when
    runs finished, and for
    `entered` on when they were created."""

    window: WatchActivityWindow | None = None
    since: datetime
    until: datetime | None = None
    figures: ActivityFigures = Field(default_factory=ActivityFigures)
    watches: list[ActivityWatchFigures] = Field(default_factory=list)
    setup: ActivitySetup = Field(default_factory=ActivitySetup)


class ActivityPoint(BaseModel):
    """One bucket of `ActivitySeries`: from `start` (the bucket's start in the
    series' time zone) to the next point's, the items that entered and the
    runs that finished, per list, counted as the summary's figures are
    (waiting has none: it's now)."""

    start: datetime
    entered: int = 0
    filtered_out: int = 0
    delivered: int = 0
    failed: int = 0


class ActivitySeries(BaseModel):
    """`GET /v1/activity/series`: the summary's figures over time, a point per
    `bucket` (an hour for a range of two days or less, else a day) in the
    reader's time zone `tz`, every bucket of the range present, empty ones
    at 0, so their totals are the figures."""

    tz: str
    bucket: ActivitySeriesBucket
    points: list[ActivityPoint] = Field(default_factory=list)
