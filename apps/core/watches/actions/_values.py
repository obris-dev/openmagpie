"""Resolve a delivery's value map for one post: what it sends under each key.

A post field comes off the post (`ActionItem.data`), left out when the post
has none, as deliveries always have. A step value comes off that step's run
for the post (`ActionItem.steps`, loaded per send batch): when there's none
to read, it goes out as None and the send records why (`MissingValue`),
tallied across the batch so a digest's result stays one line per value.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from openmagpie_schema.watch_actions import MissingReason, MissingValue, StepValue, ValueRef
from openmagpie_schema.watch_enums import WatchActionRunState

from .protocol import ActionItem, StepOutcome

# A run that ended without its values: the reason a send gives for a null.
_FAILED_STATES = frozenset({WatchActionRunState.FAILED, WatchActionRunState.ERRORED})


def resolve(item: ActionItem, values: Mapping[str, ValueRef]) -> tuple[dict[str, Any], list[MissingValue]]:
    """`values` for `item`, in the map's order, and the step values it went
    without."""
    sent: dict[str, Any] = {}
    missing: list[MissingValue] = []
    for key, ref in values.items():
        if isinstance(ref, str):
            if ref in item.data:
                sent[key] = item.data[ref]
            continue
        reason = _missing_reason(item.steps.get(ref.step), ref)
        if reason is None:
            sent[key] = item.steps[ref.step].values[ref.field]
        else:
            sent[key] = None
            missing.append(MissingValue(key=key, step=ref.step, field=ref.field, reason=reason))
    return sent, missing


def _missing_reason(outcome: StepOutcome | None, ref: StepValue) -> MissingReason | None:
    if outcome is None or outcome.state not in (WatchActionRunState.SUCCEEDED, *_FAILED_STATES):
        # No run yet, or one still waiting or stopped before it (gated).
        return MissingReason.NOT_RUN
    if outcome.state in _FAILED_STATES:
        return MissingReason.FAILED
    return None if ref.field in outcome.values else MissingReason.NO_VALUE


def tally(missing: Iterable[MissingValue]) -> list[MissingValue]:
    """One entry per value and reason, counting the posts: what a send's
    result keeps, bounded by the map, however many posts it sent."""
    counts = Counter((m.key, m.step, m.field, m.reason) for m in missing)
    return [
        MissingValue(key=key, step=step, field=field, reason=reason, posts=posts)
        for (key, step, field, reason), posts in counts.items()
    ]


def missing_values(items: Iterable[ActionItem], values: Mapping[str, ValueRef]) -> list[MissingValue]:
    """The step values a send of `items` goes without, tallied (`tally`)."""
    return tally(m for item in items for m in resolve(item, values)[1])
