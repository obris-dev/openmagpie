"""Build the enriched inputs an action's `run` consumes.

Turns the runs + their FeedItems + the owning Watch into the `ActionItem` list
and `ActionContext` the drain (one item) and the flush (a digest batch) hand to
`run()`. READS only (source label/kind off the FeedItem, the watch name, the
runs of the steps a delivery maps values from) ; the operations layer owns the
writes. Used for EVERY kind ; a filter ignores the parts it doesn't need.
"""

from __future__ import annotations

import json
from datetime import datetime

from pydantic import ValidationError

from feeds.models import FeedItem
from openmagpie_schema.watch_actions import DeliveryConfigBase, step_values
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionRunState
from watches.actions.protocol import ActionContext, ActionItem, StepOutcome
from watches.delivery_key import delivery_key
from watches.models import Watch, WatchAction, WatchActionRun
from watches.registry import get_config_class, known_kinds, load_config
from watches.services import WatchActionRunService, WatchService

# Each item's (by id) runs of the steps a delivery maps values from (by step id).
StepOutcomes = dict[str, dict[str, StepOutcome]]


def step_outcomes(action: WatchAction, pairs: list[tuple[WatchActionRun, FeedItem]]) -> StepOutcomes:
    """The runs a send needs for `action`'s map: ONE query for every item in
    `pairs` and only the steps the map names; none when it names none (or
    isn't a delivery, or its config doesn't read: its run says so)."""
    try:
        config = load_config(action)
    except (ValidationError, ValueError, KeyError):
        return {}
    refs = step_values(config.value_map()) if isinstance(config, DeliveryConfigBase) else {}
    if not refs or not pairs:
        return {}
    first = pairs[0][0]
    rows = WatchActionRunService(account_id=str(first.account_id)).outcomes(
        watch_id=str(first.watch_id),
        action_ids=sorted({ref.step for ref in refs.values()}),
        feed_item_ids=[str(run.feed_item_id) for run, _ in pairs],
    )
    kinds = known_kinds()
    outcomes: StepOutcomes = {}
    for (step_id, item_id), (kind, state, result) in rows.items():
        # Only a finished run has values; a kind no longer registered has none
        # (its values then go out null, with the reason on the run).
        ok = state == WatchActionRunState.SUCCEEDED and kind in kinds
        values = get_config_class(kind).offered_values(result) if ok else {}
        outcomes.setdefault(item_id, {})[step_id] = StepOutcome(state=state, values=values)
    return outcomes


def within_bytes(
    pairs: list[tuple[WatchActionRun, FeedItem]], max_bytes: int | None, outcomes: StepOutcomes | None = None
) -> list[tuple[WatchActionRun, FeedItem]]:
    """The leading pairs whose items' data and mapped step values, as JSON,
    fit `max_bytes`; at least the first, so one oversized item still goes
    out (and fails alone) rather than stalling the window. The rest stay
    pending for the next slice. Together they're the upper bound on what a
    delivery sends."""
    if max_bytes is None:
        return pairs
    kept: list[tuple[WatchActionRun, FeedItem]] = []
    total = 0
    for run, item in pairs:
        steps = (outcomes or {}).get(str(run.feed_item_id), {})
        size = len(json.dumps(item.data, default=str).encode())
        if steps:
            size += len(json.dumps([step.values for step in steps.values()], default=str).encode())
        if kept and total + size > max_bytes:
            break
        kept.append((run, item))
        total += size
    return kept


def build_run_inputs(
    pairs: list[tuple[WatchActionRun, FeedItem]],
    *,
    watch_id: str,
    delivery: DeliveryCadence,
    window_since: datetime | None = None,
    window_until: datetime | None = None,
    outcomes: StepOutcomes | None = None,
) -> tuple[list[ActionItem], ActionContext]:
    """`(items, context)` for one run: one `(run, item)` pair for the drain, N
    for a digest batch; `outcomes` from `step_outcomes`, for a delivery's map."""
    items = [
        ActionItem(
            data=item.data,
            key=delivery_key(item),
            source_label=item.source_label,
            source_kind=item.source_kind,
            source_meta=item.source_meta,
            steps=(outcomes or {}).get(str(run.feed_item_id), {}),
        )
        for run, item in pairs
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
