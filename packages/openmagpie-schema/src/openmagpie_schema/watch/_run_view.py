"""`WatchActionRunView`: one run in full, the detail a run's drawer reads.
Its own module (beside `_runs.py`, the run wires and lists) so the detail can
grow without crowding the list shapes."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ._nodes import WatchActionWire
from ._runs import RunFeed, RunFeedItem, WatchActionDeliveryWire, WatchActionRunWire

# How much of a post's own text a run's detail carries (`excerpt`): enough to
# see what the step read, not the whole post (the post is a link away).
RUN_EXCERPT_LENGTH = 400

# How much of each value a run's detail carries of its delivered item
# (`delivery.item`): a long field (a post's body) is cut, the delivery itself
# keeps it.
RUN_DELIVERED_ITEM_VALUE_LENGTH = 1000


class RunDelivery(WatchActionDeliveryWire):
    """A run's latest delivery attempt, with the run's own feed item as that
    attempt carried it (`item`, its delivered item). The attempt is shared by
    every run in its batch; the item is this run's alone.

    `item` is read from the stored body (OpenBower: its row's cells by column;
    a webhook: its item's fields), each value cut at
    RUN_DELIVERED_ITEM_VALUE_LENGTH (the cut one ends in "…" within that
    length); a non-text value as its JSON text. The entry is found by the key
    the attempt recorded for the item when it was sent, so it still reads once
    the item itself is pruned. A webhook field sent as null or empty reads
    null; OpenBower leaves a blank column out of its row, so it has no nulls (a
    column that went blank is absent). Keys in the order the step's kind
    keeps, if it keeps one (a plugin's), else by name (the body's own order
    isn't kept).
    Null for a kind with no reader for its body, an attempt with no key for
    the item (one sent before keys were recorded, whose item was already
    pruned), or a body with no readable entry for it."""

    item: dict[str, str | None] | None = None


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
    chain). Empty when the watch is gone.

    `delivery` is the run's latest delivery attempt (a webhook or OpenBower
    step's; null for a step that delivers nothing, or before its first
    attempt), with what it carried for this run's item (`RunDelivery.item`)."""

    run: WatchActionRunWire
    feed_item: RunFeedItem | None = None
    feed: RunFeed | None = None
    action: WatchActionWire | None = None
    excerpt: str = ""
    journey: list[WatchRunJourneyStep] = Field(default_factory=list)
    delivery: RunDelivery | None = None
