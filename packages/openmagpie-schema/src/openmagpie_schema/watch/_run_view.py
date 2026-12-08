"""`WatchActionRunView`: one run in full, the detail a run's drawer reads.
Its own module (beside `_runs.py`, the run wires and lists) so the detail can
grow without crowding the list shapes."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ._nodes import WatchActionWire
from ._runs import RunFeed, RunFeedItem, WatchActionRunWire

# How much of a post's own text a run's detail carries (`excerpt`): enough to
# see what the step read, not the whole post (the post is a link away).
RUN_EXCERPT_LENGTH = 400


class WatchRunJourneyStep(BaseModel):
    """One step of a run's journey: a step of the watch's chain and the same
    post's run there, or null when that step has no run for it (an earlier
    step stopped the post, or the step came after the post went by)."""

    id: str  # the step's (action's) id, as the watch summary keys a step
    run: WatchActionRunWire | None = None


class WatchActionRunView(BaseModel):
    """`GET /v1/action-activity/<id>`: one run ("activity entry") in full, with
    the joined item / feed / action so a reader sees WHAT it judged and under
    WHICH action without a second call. `run` is NESTED (not inherited the way
    WatchActionDeliveryView extends its wire) because the item / feed / action are
    peer joins onto the run, not extra columns on it. The list returns the same
    join as keyed side tables; the detail inlines the one item + feed it needs.
    `feed_item` / `feed` are null when the item has been pruned by retention (the
    run still renders by `run.feed_item_id`); `action` is null only if it was
    removed.

    `excerpt` is the start of the post's own text (its `content`, whitespace
    folded, cut near RUN_EXCERPT_LENGTH characters, at a word where one falls
    in the second half): "" when the post has no text of its own (a bare
    link) or is gone.

    `journey` is the post's way through the watch: every step of the watch's
    chain as it is now, in order, each with the same post's run there (this
    run in its own place, unless its step has since been removed from the
    chain: its runs outlive it, so it opens, but has no place in today's
    chain). Empty when the watch is gone."""

    run: WatchActionRunWire
    feed_item: RunFeedItem | None = None
    feed: RunFeed | None = None
    action: WatchActionWire | None = None
    excerpt: str = ""
    journey: list[WatchRunJourneyStep] = Field(default_factory=list)
