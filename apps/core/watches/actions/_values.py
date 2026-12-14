"""A delivery's value map, worked out for each item it sends.

`outgoing_item` takes one item and the step's map (output key -> value) and
returns the item with what it sends under each key and the step values it
went without. A delivery builds the list once (`outgoing_items`), builds its
body from each entry's `item` and `values`, and passes the list to `tally`
for the run's `missing`.

An item field comes off the item (`ActionItem.data`), its key left out when
the item has none, as deliveries always have. A step value comes off that
step's run for the item (`ActionItem.steps`, loaded per send batch): when
there's none to read, it goes out as None and the item records why
(`MissingValue`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from openmagpie_schema.watch_actions import MissingReason, MissingValue, StepValue, ValueRef
from openmagpie_schema.watch_enums import WatchActionRunState

from .protocol import ActionItem, StepOutcome

# A run that ended without its values: the reason a send gives for a null.
_FAILED_STATES = frozenset({WatchActionRunState.FAILED, WatchActionRunState.ERRORED})


@dataclass(frozen=True)
class OutgoingItem:
    """One item of a send with its map worked out: what it sends under each
    key, in the map's order, and the step values it sends as None (and why)."""

    item: ActionItem
    values: dict[str, Any]
    missing: list[MissingValue]


def outgoing_item(item: ActionItem, value_map: Mapping[str, ValueRef]) -> OutgoingItem:
    """`item` with what it sends under each key of `value_map`."""
    values: dict[str, Any] = {}
    missing: list[MissingValue] = []
    for key, ref in value_map.items():
        if isinstance(ref, str):
            if ref in item.data:
                values[key] = item.data[ref]
            continue
        reason = _missing_reason(item.steps.get(ref.step), ref)
        if reason is None:
            values[key] = item.steps[ref.step].values[ref.field]
        else:
            values[key] = None
            missing.append(MissingValue(key=key, step=ref.step, field=ref.field, reason=reason))
    return OutgoingItem(item=item, values=values, missing=missing)


def outgoing_items(items: Iterable[ActionItem], value_map: Mapping[str, ValueRef]) -> list[OutgoingItem]:
    """`outgoing_item` for every item of a send, in its order."""
    return [outgoing_item(item, value_map) for item in items]


def _missing_reason(outcome: StepOutcome | None, ref: StepValue) -> MissingReason | None:
    if outcome is None or outcome.state not in (WatchActionRunState.SUCCEEDED, *_FAILED_STATES):
        # No run yet, or one still waiting or stopped before it (gated).
        return MissingReason.NOT_RUN
    if outcome.state in _FAILED_STATES:
        return MissingReason.FAILED
    return None if ref.field in outcome.values else MissingReason.NO_VALUE


def tally(outgoing: Iterable[OutgoingItem]) -> list[MissingValue]:
    """What a send went without, one entry per value and reason counting the
    items: what its run's result keeps, bounded by the map however many
    items it sent."""
    counts = Counter((m.key, m.step, m.field, m.reason) for out in outgoing for m in out.missing)
    return [
        MissingValue(key=key, step=step, field=field, reason=reason, items=items)
        for (key, step, field, reason), items in counts.items()
    ]
