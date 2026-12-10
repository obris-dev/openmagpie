"""A watch's run summary: what every step of its chain did, in one answer
(`GET /v1/watches/<id>/summary`)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from ..watch_enums import WatchActionRunState, WatchActivityWindow


class WatchStepRunCounts(BaseModel):
    """One step's runs, split by whether they finished: `finished` counts runs
    by state that completed within the summary's [since, until); `unfinished`
    is the live queue now (pending, running, and a failed run still under its
    retry cap), not bound by the range. A failed run that gave up has a
    completion time, so it's in `finished`, never both."""

    id: str
    finished: dict[WatchActionRunState, int] = Field(default_factory=dict)
    unfinished: dict[WatchActionRunState, int] = Field(default_factory=dict)


class WatchRunSummary(BaseModel):
    """`GET /v1/watches/<id>/summary`: what every step of a watch did, in one
    answer. `steps` follows the chain's order and lists every step (empty
    counts when it has no runs). Counts are by run state, not by a step
    kind's outcomes: the web groups states into outcomes (passed, filtered
    out, ...) per kind. `window` is the range preset the counts cover (`?window=`,
    default the last 7 days), or None for a range asked for by its bounds
    (`?completed_since=` / `?completed_until=`, when runs finished); `since`
    / `until` are the bounds the server resolved it to either way."""

    window: WatchActivityWindow | None = None
    since: datetime
    until: datetime | None = None
    steps: list[WatchStepRunCounts] = Field(default_factory=list)
