"""DeliveryValuesService: a delivery step's value map, end to end.

A delivery (Webhook, Log, OpenBower) can carry a value map in its config
(`fields` / `columns`): output key -> where the value comes from, an item
field by name (`"title"`) or another step's value (`{"step": <id>, "field":
"company"}`, an Extract's field). This service owns everything about that
map:

- `options`: what a delivery can name (the item's fields, every other step's
  fields), for the form and `GET /v1/actions/<id>/values`;
- `problem` / `refuse_removal`: the checks every chain change runs, in Python
  over the chain the change already holds, never by querying stored configs:
  every step value names a step of the watch that has that field (where it
  sits doesn't matter), and a step something maps from can't be removed;
- `for_send`: what each item in a send carries, read when the delivery runs:
  ONE query for the mapped steps' runs on the send's items (none when the map
  names no step), then each item's values worked out; a step value with no
  finished run goes out None, with the reason in `missing`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

from pydantic import ValidationError

from feeds.models import FeedItem
from openmagpie_schema.watch import ItemFieldOption, StepFieldsOption, StepValuesResponse
from openmagpie_schema.watch_actions import (
    DeliveryConfigBase,
    MissingReason,
    MissingValue,
    ValueRef,
    WatchActionConfigBase,
    step_values,
)
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.models import WatchAction
from watches.policy import PolicyError
from watches.registry import get_config_class, known_kinds, load_config

from ._bower_errors import NoItemFields
from .runs import WatchActionRunService

_FAILED = frozenset({WatchActionRunState.FAILED, WatchActionRunState.ERRORED})


@dataclass(frozen=True)
class ChainStep:
    """One step as the checks see it: its id (None for one not saved yet),
    kind and config (None when it doesn't read: it offers and maps nothing)."""

    id: str | None
    kind: str
    config: WatchActionConfigBase | None


class StepValueError(PolicyError):
    """A delivery maps a value no step of the watch offers. `index` is the
    delivery's place in the chain, `path` the value's key in its config
    (`fields.company`), so a form can put the message under it."""

    def __init__(self, message: str, *, index: int, path: str) -> None:
        super().__init__(message)
        self.index = index
        self.path = path


class StepInUseError(RuntimeError):
    """Removing a step another one maps values from. Mapped to a 409; its
    message names the steps that use it (user copy)."""


class StepRun(NamedTuple):
    """Another step's run for an item: its state, and the values it produced
    by field name (empty unless it succeeded)."""

    state: str
    values: dict[str, Any]


class ItemValues(NamedTuple):
    """What one item sends under each key of a map, in its order, and the step
    values it sends as None (and why)."""

    values: dict[str, Any]
    missing: list[MissingValue]


# What each item of a send carries, by feed item id (`for_send`).
DeliveryValues = dict[str, ItemValues]


class DeliveryValuesService:
    """Account-scoped: a delivery's value map, what it can name, whether it
    holds, and what it resolves to for the items being sent."""

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("DeliveryValuesService requires account_id")
        self.account_id = account_id

    # ── The map ────────────────────────────────────────────────────────

    @staticmethod
    def value_map(delivery: WatchAction | None) -> Mapping[str, ValueRef]:
        """`delivery`'s value map; empty for a kind without one, or a config
        that doesn't read (its run says so)."""
        if delivery is None:
            return {}
        try:
            config = load_config(delivery)
        except (ValidationError, ValueError, KeyError):
            return {}
        return config.value_map() if isinstance(config, DeliveryConfigBase) else {}

    # ── What it can name ───────────────────────────────────────────────

    def options(self, delivery: WatchAction, /) -> StepValuesResponse:
        """The item's fields (the source kinds the watch's feeds hold, as
        OpenBower's columns are picked from) and every OTHER step of the watch
        with values to give, in chain order. Reads configs, never runs."""
        # Imported here: the chain service imports this module for its checks,
        # so importing the watch services at the top would be a cycle.
        from .bower_connect import BowerConnectService
        from .watches import WatchActionService, WatchService

        watches = WatchService(account_id=self.account_id)
        watch = watches.get(watches.watch_id_for_path(str(delivery.path_id)))
        try:
            columns = BowerConnectService(account_id=self.account_id).columns_for(watch)
        except NoItemFields:
            columns = []  # no feeds or sources yet: no item fields to offer
        chain = self.chain_steps(WatchActionService(account_id=self.account_id).list_for_path(str(delivery.path_id)))
        steps = [
            StepFieldsOption(step=step.id, rank=rank, kind=step.kind, fields=step.config.offered_fields())
            for rank, step in enumerate(chain)
            if step.id is not None
            and step.id != str(delivery.id)
            and step.config is not None
            and step.config.offered_fields()
        ]
        return StepValuesResponse(
            item=[ItemFieldOption(field=column.field, label=column.label) for column in columns], steps=steps
        )

    # ── Checks on every chain change ───────────────────────────────────

    @staticmethod
    def chain_steps(rows: Sequence[WatchAction]) -> list[ChainStep]:
        """Saved rows as the checks see them."""
        return [ChainStep(id=str(row.id), kind=str(row.kind), config=_config(row)) for row in rows]

    def problem(self, chain: Sequence[ChainStep], /) -> StepValueError | None:
        """The first value a delivery in `chain` maps that no step of it has."""
        offered = {step.id: (index, step) for index, step in enumerate(chain) if step.id is not None}
        for index, step in enumerate(chain):
            if not isinstance(step.config, DeliveryConfigBase):
                continue
            for key, ref in step_values(step.config.value_map()).items():
                path = f"{step.config.VALUE_MAP_FIELD}.{key}"
                source = offered.get(ref.step)
                if source is None:
                    return StepValueError(f"no step {ref.step} in this watch", index=index, path=path)
                source_index, source_step = source
                fields = source_step.config.offered_fields() if source_step.config is not None else []
                if ref.field not in fields:
                    label = step_label(source_index, source_step.kind)
                    return StepValueError(f"{label} has no field {ref.field!r}", index=index, path=path)
        return None

    def users_of(self, step_id: str, chain: Sequence[ChainStep], /) -> list[str]:
        """The steps in `chain` that map a value from `step_id`, as labels."""
        return [
            step_label(index, step.kind)
            for index, step in enumerate(chain)
            if isinstance(step.config, DeliveryConfigBase)
            and any(ref.step == step_id for ref in step_values(step.config.value_map()).values())
        ]

    def refuse_removal(self, step_id: str, chain: Sequence[ChainStep], /) -> None:
        """Raise StepInUseError when another step of `chain` maps a value from
        `step_id`, naming those steps."""
        if users := self.users_of(step_id, chain):
            raise StepInUseError(f"{', '.join(users)} sends values from this step; change it first")

    # ── Sending ────────────────────────────────────────────────────────

    def for_send(self, delivery: WatchAction, *, watch_id: str, feed_items: Sequence[FeedItem]) -> DeliveryValues:
        """What each of `feed_items` carries when `delivery` sends them, by feed
        item id. Empty when the delivery has no map. ONE query, for the runs of
        the steps the map names on these items; none when it names no step."""
        value_map = self.value_map(delivery)
        if not value_map or not feed_items:
            return {}
        refs = step_values(value_map)
        step_runs = self._step_runs(watch_id, sorted({ref.step for ref in refs.values()}), feed_items) if refs else {}
        return {
            str(feed_item.id): self.values_for_item(value_map, feed_item.data, step_runs.get(str(feed_item.id)))
            for feed_item in feed_items
        }

    def _step_runs(
        self, watch_id: str, step_ids: list[str], feed_items: Sequence[FeedItem]
    ) -> dict[str, dict[str, StepRun]]:
        """The named steps' runs on these items, by feed item id then step id."""
        rows = WatchActionRunService(account_id=self.account_id).outcomes(
            watch_id=watch_id, action_ids=step_ids, feed_item_ids=[str(item.id) for item in feed_items]
        )
        kinds = known_kinds()
        found: dict[str, dict[str, StepRun]] = {}
        for (step_id, item_id), (kind, state, result) in rows.items():
            # Only a finished run has values; a kind no longer registered has
            # none (its values then go out None, with the reason).
            ok = state == WatchActionRunState.SUCCEEDED and kind in kinds
            values = get_config_class(kind).offered_values(result) if ok else {}
            found.setdefault(item_id, {})[step_id] = StepRun(state=state, values=values)
        return found

    @staticmethod
    def values_for_item(
        value_map: Mapping[str, ValueRef], data: dict[str, Any], step_runs: Mapping[str, StepRun] | None = None
    ) -> ItemValues:
        """What one item sends under each key of `value_map`: an item field off
        `data` (left out when the item has none), a step value off that step's
        run for the item (`step_runs`, by step id), None with its reason when
        there's no finished run with that field."""
        values: dict[str, Any] = {}
        missing: list[MissingValue] = []
        for key, ref in value_map.items():
            if isinstance(ref, str):  # an item field
                if ref in data:
                    values[key] = data[ref]
                continue
            run = (step_runs or {}).get(ref.step)
            if run is not None and run.state == WatchActionRunState.SUCCEEDED and ref.field in run.values:
                values[key] = run.values[ref.field]
                continue
            values[key] = None
            missing.append(MissingValue(key=key, step=ref.step, field=ref.field, reason=_why(run)))
        return ItemValues(values=values, missing=missing)


def step_label(index: int, kind: str) -> str:
    """A step as a message names it: "Step 4 (webhook)"."""
    return f"Step {index + 1} ({kind})"


def _config(row: WatchAction) -> WatchActionConfigBase | None:
    try:
        return load_config(row)
    except (ValidationError, ValueError, KeyError):
        return None


def _why(run: StepRun | None) -> MissingReason:
    """Why a step value isn't there: no run yet (later in the chain, not
    reached, still waiting, stopped before it), a failed run, or a finished
    run without that field."""
    if run is not None and run.state in _FAILED:
        return MissingReason.FAILED
    if run is None or run.state != WatchActionRunState.SUCCEEDED:
        return MissingReason.NOT_RUN
    return MissingReason.NO_VALUE
