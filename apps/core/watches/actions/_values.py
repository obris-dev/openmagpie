"""Fill in a delivery's value map for one item.

A delivery's map says what it sends under each key: an item field by name
(`"title"`) or another step's value (`{"step": <id>, "field": "company"}`).
`fill_in` works it out for one item, from the item's own data and that
item's runs of the steps the map names (loaded for the whole send batch in
one query, `operations.run_inputs.load_step_runs`). The result rides on the
`ActionItem` (`values`, `missing`), so a delivery only reads it.

An item field the item doesn't have is left out, as deliveries always have.
A step value with no finished run to read goes out as None, and `missing`
says why.
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

from openmagpie_schema.watch_actions import MissingReason, MissingValue, ValueRef
from openmagpie_schema.watch_enums import WatchActionRunState

from .protocol import ActionItem

_FAILED = frozenset({WatchActionRunState.FAILED, WatchActionRunState.ERRORED})


class StepRun(NamedTuple):
    """Another step's run for an item: its state, and the values it produced
    by field name (empty unless it succeeded)."""

    state: str
    values: dict[str, Any]


def fill_in(
    value_map: Mapping[str, ValueRef], data: dict[str, Any], step_runs: Mapping[str, StepRun]
) -> tuple[dict[str, Any], list[MissingValue]]:
    """What one item sends under each key of `value_map`, in its order, and
    the step values it sends as None (and why). `data` is the item's own
    fields; `step_runs` its runs of the steps the map names, by step id."""
    values: dict[str, Any] = {}
    missing: list[MissingValue] = []
    for key, ref in value_map.items():
        if isinstance(ref, str):  # an item field
            if ref in data:
                values[key] = data[ref]
            continue
        run = step_runs.get(ref.step)
        if run is not None and run.state == WatchActionRunState.SUCCEEDED and ref.field in run.values:
            values[key] = run.values[ref.field]
            continue
        values[key] = None
        missing.append(MissingValue(key=key, step=ref.step, field=ref.field, reason=_why(run)))
    return values, missing


def with_values(
    item: ActionItem, value_map: Mapping[str, ValueRef], step_runs: Mapping[str, StepRun] | None = None
) -> ActionItem:
    """`item` with `value_map` filled in for it (`values`, `missing`): how
    every item a delivery sends gets them (`build_run_inputs`)."""
    values, missing = fill_in(value_map, item.data, step_runs or {})
    return dataclasses.replace(item, values=values, missing=missing)


def _why(run: StepRun | None) -> MissingReason:
    """Why a step value isn't there: no run yet (later in the chain, not
    reached, still waiting, stopped before it), a failed run, or a finished
    run without that field."""
    if run is not None and run.state in _FAILED:
        return MissingReason.FAILED
    if run is None or run.state != WatchActionRunState.SUCCEEDED:
        return MissingReason.NOT_RUN
    return MissingReason.NO_VALUE


def tally(missing: Iterable[MissingValue]) -> list[MissingValue]:
    """What a send went without, one entry per value and reason counting the
    items: what its run's result keeps, bounded by the map however many items
    it sent."""
    counts = Counter((m.key, m.step, m.field, m.reason) for m in missing)
    return [
        MissingValue(key=key, step=step, field=field, reason=reason, items=items)
        for (key, step, field, reason), items in counts.items()
    ]
