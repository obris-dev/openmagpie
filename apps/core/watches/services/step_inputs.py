"""StepInputsService: what a step takes in, from the item and other steps.

A step's input map (its config's `input_map()`: a delivery's `fields` /
`columns`) names, under each key, an item field (`"title"`) or another step's
output (`{"step": <id>, "field": "company"}`, one of that step's
`output_fields`, an Extract's field names). This service reads it:

- `options_for`: what a step of a kind on a watch can name (the item's
  fields, the outputs of the steps above it), before it exists, for a form
  adding one (`GET /v1/watches/<id>/fields?kind=&rank=`); `options`, the same
  for a saved step (`GET /v1/actions/<id>/fields`);
- `for_run`: each item's inputs when a step runs, by feed item id. ONE query
  for the runs of the steps the map names, on the run's items, none when it
  names none; an output with no finished run for the item is None, with the
  reason in `missing`. An empty map takes the item as it is.

The checks a chain change runs on the maps are pure functions over the chain
(`watches/_step_input_checks.py`), so the chain service can use them.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from functools import cached_property
from typing import Any, NamedTuple

from pydantic import ValidationError

from feeds.models import FeedItem
from integrations.openbower.columns import OUTPUT_COLUMN_TYPE, cell_columns
from openmagpie_schema.watch import FieldOption, ItemFieldOption, StepInputsResponse, StepOutputsOption
from openmagpie_schema.watch_actions import (
    InputRef,
    MissingInput,
    MissingReason,
    step_outputs,
)
from openmagpie_schema.watch_enums import FAILED_STATES, BowerColumnType, WatchActionKind, WatchActionRunState
from watches.models import Watch, WatchAction, WatchActionRun
from watches.registry import get_config_class, known_kinds

from .item_fields import WatchItemFieldsService, field_label
from .runs import WatchActionRunService
from .watches import WatchActionService, WatchService
from .watches._step_input_checks import chain_steps, gives_before, step_config

logger = logging.getLogger("watches")


class StepRun(NamedTuple):
    """Another step's run for an item: its state, and its output values by
    field name (empty unless it succeeded)."""

    state: str
    values: dict[str, Any]
    readable: bool = True  # False when it finished but its result didn't read


class ItemInputs(NamedTuple):
    """One item's inputs, key by key in the map's order, and the outputs from
    other steps it took as None (and why)."""

    inputs: dict[str, Any]
    missing: list[MissingInput]


# Each item's inputs for a run, by feed item id (`for_run`).
RunInputs = dict[str, ItemInputs]


class StepInputsService:
    """Account-scoped: what a step's input map can name, and what it reads
    for the items a run is about to process."""

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("StepInputsService requires account_id")
        self.account_id = account_id

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    @cached_property
    def action_svc(self) -> WatchActionService:
        return WatchActionService(account_id=self.account_id)

    @cached_property
    def run_svc(self) -> WatchActionRunService:
        return WatchActionRunService(account_id=self.account_id)

    @cached_property
    def item_fields_svc(self) -> WatchItemFieldsService:
        return WatchItemFieldsService(account_id=self.account_id)

    # ── The map ────────────────────────────────────────────────────────

    @staticmethod
    def input_map(step: WatchAction) -> Mapping[str, InputRef]:
        """`step`'s input map; empty (the item as it is) for a config that
        doesn't read (its run says so)."""
        config = step_config(step)
        return config.input_map() if config is not None else {}

    # ── What a map can name ────────────────────────────────────────────

    def options(self, step: WatchAction, /) -> StepInputsResponse:
        """What saved `step` can take: `options_for` its watch, kind and path,
        at its own place (the steps above it)."""
        watch = self.watch_svc.get(self.watch_svc.watch_id_for_path(str(step.path_id)))
        return self.options_for(watch, str(step.kind), path_id=str(step.path_id), step_id=str(step.id))

    def options_for(
        self,
        watch: Watch,
        kind: str,
        /,
        *,
        path_id: str | None = None,
        step_id: str | None = None,
        rank: int | None = None,
    ) -> StepInputsResponse:
        """What a step of `kind` on `watch`'s path (its first, unless
        `path_id`) can take, before or after it exists: the item's fields
        (every field the watch's items have; for an OpenBower step, the ones a
        cell can hold, each with its column type) and every step of the path
        with outputs that runs before it, in chain order, each output with its
        label (and its column type, text, for an OpenBower step). Before it:
        above `step_id`'s place, or a new one's going in at `rank` (every step
        when it's added last), as a step only takes values from steps above
        it. Reads configs, never runs."""
        item_fields = self.item_fields_svc.fields(watch)  # none when its feeds have no sources yet
        # An OpenBower step: only what a cell can hold (no list or object),
        # each with the type a new signal's column for it has.
        column_types = (
            {column.field: BowerColumnType(column.type) for column in cell_columns(item_fields)}
            if kind == WatchActionKind.BOWER
            else None
        )
        if column_types is not None:
            item_fields = [field for field in item_fields if field.name in column_types]
        chain = chain_steps(self.action_svc.list_for_path(path_id or watch.initial_path_id))
        # The asking step's place (a new one's, at `rank`; None: it goes last).
        places = [place for place, other in enumerate(chain) if other.id == step_id]
        asking_at = places[0] if places else rank
        output_type = OUTPUT_COLUMN_TYPE if column_types is not None else None
        steps = [
            StepOutputsOption(
                step=other.id,
                rank=place,
                kind=other.kind,
                fields=other.config.output_fields(),
                outputs=[
                    FieldOption(field=name, label=field_label(name), column_type=output_type)
                    for name in other.config.output_fields()
                ],
            )
            for place, other in enumerate(chain)
            if (asking_at is None or gives_before(place, asking_at))
            and other.id is not None
            and other.id != step_id
            and other.config is not None
            and other.config.output_fields()
        ]
        return StepInputsResponse(
            item=[
                ItemFieldOption(
                    field=field.name,
                    label=field.label,
                    column_type=column_types.get(field.name) if column_types is not None else None,
                )
                for field in item_fields
            ],
            steps=steps,
        )

    # ── When a step runs ───────────────────────────────────────────────

    def for_run(self, step: WatchAction, *, watch_id: str, feed_items: Sequence[FeedItem]) -> RunInputs:
        """Each of `feed_items`' inputs when `step` runs on them, by feed item
        id. ONE query, for the runs of the steps its map names on these items;
        none when it names none."""
        input_map = self.input_map(step)
        refs = step_outputs(input_map)
        step_ids = sorted({ref.step for ref in refs.values()})
        step_runs = self._step_runs(watch_id, step_ids, feed_items) if step_ids and feed_items else {}
        return {
            str(feed_item.id): self.item_inputs(input_map, feed_item.data, step_runs.get(str(feed_item.id)))
            for feed_item in feed_items
        }

    def _step_runs(
        self, watch_id: str, step_ids: list[str], feed_items: Sequence[FeedItem]
    ) -> dict[str, dict[str, StepRun]]:
        """The named steps' runs on these items, by feed item id then step id."""
        rows = self.run_svc.runs_for_items(
            watch_id=watch_id, action_ids=step_ids, feed_item_ids=[str(item.id) for item in feed_items]
        )
        kinds = known_kinds()
        found: dict[str, dict[str, StepRun]] = {}
        for (step_id, item_id), row in rows.items():
            found.setdefault(item_id, {})[step_id] = _step_run(row, kinds)
        return found

    @staticmethod
    def item_inputs(
        input_map: Mapping[str, InputRef], data: dict[str, Any], step_runs: Mapping[str, StepRun] | None = None
    ) -> ItemInputs:
        """One item's inputs for `input_map`: an item field off `data` (left out
        when the item has none), another step's output off that step's run for
        the item (`step_runs`, by step id), None with its reason when there's no
        finished run with that field. An empty map takes the item as it is."""
        if not input_map:
            return ItemInputs(inputs=data, missing=[])
        inputs: dict[str, Any] = {}
        missing: list[MissingInput] = []
        for key, ref in input_map.items():
            if isinstance(ref, str):  # an item field
                if ref in data:
                    inputs[key] = data[ref]
                continue
            run = (step_runs or {}).get(ref.step)
            if run is not None and run.state == WatchActionRunState.SUCCEEDED and ref.field in run.values:
                inputs[key] = run.values[ref.field]
                continue
            inputs[key] = None
            missing.append(MissingInput(key=key, step=ref.step, field=ref.field, reason=_why(run)))
        return ItemInputs(inputs=inputs, missing=missing)


def _step_run(row: WatchActionRun, kinds: frozenset[str]) -> StepRun:
    """A run as an input reads it. Only a finished run has output values; one
    whose result can't be read (its kind no longer registered, or a result its
    model no longer takes, or a plugin kind's `output_values` that raises)
    costs only its own inputs (None, `unreadable`), the cause to the log,
    never the run: this runs before the taking step's own error handling, so
    nothing here may escape it."""
    state, kind = str(row.state), str(row.kind)
    if state != WatchActionRunState.SUCCEEDED:
        return StepRun(state=state, values={})
    if kind not in kinds:
        logger.warning("run=%s kind=%s not registered: its outputs are unreadable", row.id, kind)
        return StepRun(state=state, values={}, readable=False)
    try:
        return StepRun(state=state, values=get_config_class(kind).output_values(row.result or {}))
    except (ValidationError, ValueError, KeyError, TypeError) as exc:
        logger.warning("run=%s result unreadable: %s", row.id, exc)
        return StepRun(state=state, values={}, readable=False)
    except Exception:  # a plugin kind's hook: its bug costs this input, never the taking step's run
        logger.exception("run=%s kind=%s output_values raised", row.id, kind)
        return StepRun(state=state, values={}, readable=False)


def _why(run: StepRun | None) -> MissingReason:
    """Why an output isn't there: no run yet (not reached, still waiting,
    stopped before it), a failed run, a finished run whose result didn't
    read, or a finished run without that field."""
    if run is not None and not run.readable:
        return MissingReason.UNREADABLE
    if run is not None and run.state in FAILED_STATES:
        return MissingReason.FAILED
    if run is None or run.state != WatchActionRunState.SUCCEEDED:
        return MissingReason.NOT_RUN
    return MissingReason.NO_VALUE
