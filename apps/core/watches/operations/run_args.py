"""Build the arguments an action's `run` call takes (`build_run_args`).

Turns the runs + their FeedItems + the owning Watch into the `ActionItem` list
and `ActionContext` the drain (one item) and the flush (a digest batch) hand to
`run()`. READS only (source label/kind off the FeedItem, the watch name) ; the
operations layer owns the writes. Used for EVERY kind ; a filter ignores the
parts it doesn't need.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from pydantic import ValidationError

from feeds.models import FeedItem
from openmagpie_schema.watch_actions import DeliveryConfigBase
from openmagpie_schema.watch_enums import DeliveryCadence
from watches.actions.protocol import ActionContext, ActionItem
from watches.delivery_key import delivery_key
from watches.models import Watch, WatchAction, WatchActionDigestWindow, WatchActionRun
from watches.registry import load_config
from watches.services import WatchService
from watches.services.step_inputs import RunInputs


def within_bytes(
    pairs: list[tuple[WatchActionRun, FeedItem]], max_bytes: int | None, step_inputs: RunInputs
) -> list[tuple[WatchActionRun, FeedItem]]:
    """The leading pairs whose inputs (`step_inputs`, what a delivery sends),
    as JSON, fit `max_bytes`. At least the first, so one oversized item still
    goes out (and fails alone) rather than stalling the window. The rest stay
    pending for the next slice."""
    if max_bytes is None:
        return pairs
    kept: list[tuple[WatchActionRun, FeedItem]] = []
    total = 0
    for run, item in pairs:
        size = len(json.dumps(step_inputs[str(item.id)].inputs, default=str).encode())
        if kept and total + size > max_bytes:
            break
        kept.append((run, item))
        total += size
    return kept


def window_bounds(window: WatchActionDigestWindow, action: WatchAction) -> tuple[datetime | None, datetime | None]:
    """The window a digest run covers, for its context: `until` = the window
    close, `since` = close minus the configured interval. `since` is None when
    the config no longer loads (the run ERRORs on it anyway) or has no interval."""
    close_at = window.close_at
    if close_at is None:
        return None, None
    try:
        config = load_config(action)
    except ValidationError:
        return None, close_at
    # Only a delivery kind has a digest window: read the interval off its typed
    # base, not a duck-typed getattr (a non-delivery config here has no window).
    if not isinstance(config, DeliveryConfigBase) or not config.digest_interval_seconds:
        return None, close_at
    return close_at - timedelta(seconds=config.digest_interval_seconds), close_at


def build_run_args(
    pairs: list[tuple[WatchActionRun, FeedItem]],
    *,
    watch_id: str,
    delivery: DeliveryCadence,
    window_since: datetime | None = None,
    window_until: datetime | None = None,
    window_total: int | None = None,
    step_inputs: RunInputs,
) -> tuple[list[ActionItem], ActionContext]:
    """`(items, context)` for one run: one `(run, item)` pair for the drain, N
    for a digest batch; each item carries its `inputs` from `step_inputs`
    (`StepInputsService.for_run`, which has an entry for every item: a missing
    one is a bug and raises, never an empty item sent)."""
    items = []
    for _run, item in pairs:
        item_inputs = step_inputs[str(item.id)]
        items.append(
            ActionItem(
                data=item.data,
                key=delivery_key(item),
                source_label=item.source_label,
                source_kind=item.source_kind,
                source_meta=item.source_meta,
                inputs=item_inputs.inputs,
            )
        )
    context = ActionContext(
        watch_id=watch_id,
        watch_name=_watch_name(watch_id),
        delivery=delivery,
        window_since=window_since,
        window_until=window_until,
        window_total=window_total,
    )
    return items, context


def _watch_name(watch_id: str) -> str:
    """The watch's display name for the payload ; empty if it was deleted out
    from under an in-flight run (a benign race, not a failure)."""
    try:
        return WatchService.Global.get(watch_id).name
    except Watch.DoesNotExist:
        return ""
