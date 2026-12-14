"""Build the enriched inputs an action's `run` consumes.

Turns the runs + their FeedItems + the owning Watch into the `ActionItem` list
and `ActionContext` the drain (one item) and the flush (a digest batch) hand to
`run()`. READS only (source label/kind off the FeedItem, the watch name, the
runs of the steps a delivery maps values from) ; the operations layer owns the
writes. Used for EVERY kind ; a filter ignores the parts it doesn't need.

A delivery with a value map gets it filled in here, per item: one query for
the whole batch loads the runs of the steps the map names (`load_step_runs`),
then each item's `values` / `missing` are worked out as it's built
(`actions._values.fill_in`), so the delivery only reads them.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from typing import NamedTuple

from pydantic import ValidationError

from feeds.models import FeedItem
from openmagpie_schema.watch_actions import DeliveryConfigBase, ValueRef, step_values
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionRunState
from watches.actions._values import StepRun, with_values
from watches.actions.protocol import ActionContext, ActionItem
from watches.delivery_key import delivery_key
from watches.models import Watch, WatchAction, WatchActionRun
from watches.registry import get_config_class, known_kinds, load_config
from watches.services import WatchActionRunService, WatchService


class RunItem(NamedTuple):
    """One feed item a step is about to run on: the step's queued run for it,
    and the feed item. A send is a list of them: one for an instant run, a
    digest's slice for a batch."""

    run: WatchActionRun
    feed_item: FeedItem


# Each item's (by id) runs of the steps a delivery maps values from (by step id).
StepRuns = dict[str, dict[str, StepRun]]


def value_map_of(action: WatchAction | None) -> Mapping[str, ValueRef]:
    """`action`'s value map (a delivery's `fields` / `columns`); empty for a
    kind without one, or a config that doesn't read (its run says so)."""
    if action is None:
        return {}
    try:
        config = load_config(action)
    except (ValidationError, ValueError, KeyError):
        return {}
    return config.value_map() if isinstance(config, DeliveryConfigBase) else {}


def load_step_runs(action: WatchAction, run_items: list[RunItem]) -> StepRuns:
    """The runs `action`'s map needs, for every feed item in `run_items`: ONE
    query, only for the steps the map names; none when it names none."""
    refs = step_values(value_map_of(action))
    if not refs or not run_items:
        return {}
    first = run_items[0].run
    rows = WatchActionRunService(account_id=str(first.account_id)).outcomes(
        watch_id=str(first.watch_id),
        action_ids=sorted({ref.step for ref in refs.values()}),
        feed_item_ids=[str(run_item.run.feed_item_id) for run_item in run_items],
    )
    kinds = known_kinds()
    found: StepRuns = {}
    for (step_id, item_id), (kind, state, result) in rows.items():
        # Only a finished run has values; a kind no longer registered has none
        # (its values then go out null, with the reason on the run).
        ok = state == WatchActionRunState.SUCCEEDED and kind in kinds
        values = get_config_class(kind).offered_values(result) if ok else {}
        found.setdefault(item_id, {})[step_id] = StepRun(state=state, values=values)
    return found


def within_bytes(run_items: list[RunItem], max_bytes: int | None, step_runs: StepRuns | None = None) -> list[RunItem]:
    """The leading run items whose feed items' data and mapped step values, as JSON,
    fit `max_bytes`; at least the first, so one oversized item still goes
    out (and fails alone) rather than stalling the window. The rest stay
    pending for the next slice. Together they're the upper bound on what a
    delivery sends."""
    if max_bytes is None:
        return run_items
    kept: list[RunItem] = []
    total = 0
    for run_item in run_items:
        runs = (step_runs or {}).get(str(run_item.run.feed_item_id), {})
        size = len(json.dumps(run_item.feed_item.data, default=str).encode())
        if runs:
            size += len(json.dumps([step_run.values for step_run in runs.values()], default=str).encode())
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
    action: WatchAction | None = None,
    step_runs: StepRuns | None = None,
) -> tuple[list[ActionItem], ActionContext]:
    """`(items, context)` for one send: one run item for the drain, a digest's
    slice for the flush. With `action` (and its `load_step_runs`), each item
    carries its value map filled in (`values`, `missing`)."""
    value_map = value_map_of(action)
    items = [
        with_values(
            ActionItem(
                data=feed_item.data,
                key=delivery_key(feed_item),
                source_label=feed_item.source_label,
                source_kind=feed_item.source_kind,
                source_meta=feed_item.source_meta,
            ),
            value_map,
            (step_runs or {}).get(str(run.feed_item_id)),
        )
        for run, feed_item in run_items
    ]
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
