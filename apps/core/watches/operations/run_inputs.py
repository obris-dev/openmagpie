"""Build the enriched inputs an action's `run` consumes.

Turns the run items (a step's queued run + its feed item) and the owning
Watch into the `ActionItem` list and `ActionContext` the drain (one item) and
the flush (a digest batch) hand to `run()`. READS only (source label/kind off
the FeedItem, the watch name) ; the operations layer owns the writes. Used for
EVERY kind ; a filter ignores the parts it doesn't need.

A delivery with a value map gets each item's values from
`DeliveryValuesService.for_send` (called by the drain / flush, before the
digest's byte budget), and they're attached here (`ActionItem.values`,
`missing`), so the delivery only reads them.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import NamedTuple

from feeds.models import FeedItem
from openmagpie_schema.watch_enums import DeliveryCadence
from watches.actions.protocol import ActionContext, ActionItem
from watches.delivery_key import delivery_key
from watches.models import Watch, WatchActionRun
from watches.services import WatchService
from watches.services.delivery_values import DeliveryValues


class RunItem(NamedTuple):
    """One feed item a step is about to run on: the step's queued run for it,
    and the feed item. A send is a list of them: one for an instant run, a
    digest's slice for a batch."""

    run: WatchActionRun
    feed_item: FeedItem


def within_bytes(
    run_items: list[RunItem], max_bytes: int | None, values: DeliveryValues | None = None
) -> list[RunItem]:
    """The leading run items whose sent data fits `max_bytes`, as JSON: each
    item's map values when it has them (what a delivery with a map sends),
    else its own data. At least the first, so one oversized item still goes
    out (and fails alone) rather than stalling the window; the rest stay
    pending for the next slice."""
    if max_bytes is None:
        return run_items
    kept: list[RunItem] = []
    total = 0
    for run_item in run_items:
        item_values = (values or {}).get(str(run_item.feed_item.id))
        sent = item_values.values if item_values is not None else run_item.feed_item.data
        size = len(json.dumps(sent, default=str).encode())
        if kept and total + size > max_bytes:
            break
        kept.append(run_item)
        total += size
    return kept


def build_run_inputs(
    run_items: list[RunItem],
    *,
    watch_id: str,
    delivery: DeliveryCadence,
    window_since: datetime | None = None,
    window_until: datetime | None = None,
    values: DeliveryValues | None = None,
) -> tuple[list[ActionItem], ActionContext]:
    """`(items, context)` for one send: one run item for the drain, a digest's
    slice for the flush; each item carries its map's values from `values`
    (`DeliveryValuesService.for_send`), empty when the step has no map."""
    items = []
    for _run, feed_item in run_items:
        item_values = (values or {}).get(str(feed_item.id))
        items.append(
            ActionItem(
                data=feed_item.data,
                key=delivery_key(feed_item),
                source_label=feed_item.source_label,
                source_kind=feed_item.source_kind,
                source_meta=feed_item.source_meta,
                values=item_values.values if item_values is not None else {},
                missing=item_values.missing if item_values is not None else [],
            )
        )
    context = ActionContext(
        watch_id=watch_id,
        watch_name=_watch_name(watch_id),
        delivery=delivery,
        window_since=window_since,
        window_until=window_until,
    )
    return items, context


def _watch_name(watch_id: str) -> str:
    """The watch's display name for the payload ; empty if it was deleted out
    from under an in-flight run (a benign race, not a failure)."""
    try:
        return WatchService.Global.get(watch_id).name
    except Watch.DoesNotExist:
        return ""
