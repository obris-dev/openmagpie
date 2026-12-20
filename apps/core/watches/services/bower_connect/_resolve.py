"""What a bower connect resolves a connect to before the step is saved: the
columns it sends and what fills each (`columns_for`, by how it asks:
`sourced` for columns named with their sources, `choose` for item fields,
`default_columns` for a new signal that names none), and the signal, saved in Settings |
OpenBower, with the step's column key -> source map. A new signal resolves
when it is made (in BowerConnectService); an existing one's columns, and a
dry run's would-be new one, resolve here."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from common.pydantic_errors import loc_to_path
from integrations.openbower.columns import OUTPUT_COLUMN_TYPE, DerivedColumn, FilledColumn
from integrations.openbower.services.client import SignalColumn
from integrations.openbower.services.signals import OpenBowerSignalService
from openmagpie_schema.watch import (
    BowerConnectColumn,
    BowerConnectExisting,
    BowerConnectInput,
    BowerConnectNew,
    NewSignalColumn,
)
from openmagpie_schema.watch_actions import INPUT_MAP_MAX_ENTRIES, BowerConfig, InputRef, StepOutput
from openmagpie_schema.watch_enums import BowerColumnType
from watches.models import WatchAction
from watches.registry import load_config

from ..item_fields import field_label
from ._errors import BowerConnectError, NoItemFields, StepSettingsUnreadable


@dataclass(frozen=True)
class PlannedColumn:
    """A column a connect sends: its label, its type, and what fills it (an
    item field by name, or another step's output)."""

    label: str
    type: BowerColumnType
    source: InputRef


@dataclass(frozen=True)
class ChosenColumns:
    """The columns a connect sends, and the item fields it leaves out."""

    columns: list[PlannedColumn]
    left_out: list[str]

    def derived(self) -> list[DerivedColumn]:
        """The item-field columns, as the integration matches them."""
        return [
            DerivedColumn(field=c.source, label=c.label, type=c.type) for c in self.columns if isinstance(c.source, str)
        ]


def columns_for(
    spec: BowerConnectInput, item_columns: list[DerivedColumn], *, earlier_outputs: list[StepOutput]
) -> ChosenColumns:
    """The columns `spec` asks for, out of what's available: `item_columns`
    (the item's fields a cell can hold, each with its column type) and
    `earlier_outputs` (the outputs of the steps before it). Refused when it
    names something that isn't there, or there's nothing to send."""
    if isinstance(spec, BowerConnectNew) and spec.columns:
        # A new signal's columns, named one by one, each with what fills it.
        return sourced(item_columns, spec.columns)
    if spec.fields:
        # The item fields picked, in that order.
        return choose(_with_item_fields(item_columns), spec.fields)
    if isinstance(spec, BowerConnectNew):
        # A new signal that names none: the earlier steps' outputs, then title and url.
        chosen = default_columns(item_columns, earlier_outputs)
        if not chosen.columns:
            raise NoItemFields("the watch's feeds have no sources and no step before it has outputs to send")
        return chosen
    # An existing signal: every item field, matched to its columns by name.
    return choose(_with_item_fields(item_columns), [])


def _with_item_fields(item_columns: list[DerivedColumn]) -> list[DerivedColumn]:
    if not item_columns:
        raise NoItemFields("the watch's feeds have no sources, so there are no item fields to send")
    return item_columns


def choose(item_columns: list[DerivedColumn], names: list[str]) -> ChosenColumns:
    """The item columns for `names`, in that order; every column when
    `names` is empty. A name the watch's sources do not produce is refused,
    naming the ones they do."""
    if not names:
        return ChosenColumns(columns=[_planned(column) for column in item_columns], left_out=[])
    by_field = {column.field: column for column in item_columns}
    _refuse_unknown(
        [(loc_to_path(("fields", index)), name) for index, name in enumerate(names)], by_field, item_columns
    )
    chosen = set(names)
    left_out = [column.field for column in item_columns if column.field not in chosen]
    return ChosenColumns(columns=[_planned(by_field[name]) for name in names], left_out=left_out)


def sourced(item_columns: list[DerivedColumn], columns: list[NewSignalColumn]) -> ChosenColumns:
    """The columns a connect names, each with its source: an item field's
    type is its own (`item_columns`, the fields a cell can hold), another step's
    output is text. An item field the watch's sources do not produce is
    refused, naming the ones they do."""
    by_field = {column.field: column for column in item_columns}
    named = [
        (loc_to_path(("columns", index, "source")), c.source)
        for index, c in enumerate(columns)
        if isinstance(c.source, str)
    ]
    _refuse_unknown(named, by_field, item_columns)
    planned = [
        PlannedColumn(label=c.label, type=OUTPUT_COLUMN_TYPE, source=c.source)
        if isinstance(c.source, StepOutput)
        else _planned(by_field[c.source], label=c.label)
        for c in columns
    ]
    return ChosenColumns(columns=planned, left_out=[])


# The item fields a new signal starts with, after the earlier steps' outputs.
DEFAULT_ITEM_FIELDS = ("title", "url")


def default_columns(item_columns: list[DerivedColumn], outputs: list[StepOutput]) -> ChosenColumns:
    """A new signal's columns when the connect names none: the outputs of
    the steps before it (what it was made to send), then the item's title and
    url; each named once (a repeat numbered). At most a step's
    `INPUT_MAP_MAX_ENTRIES`: past that, the last outputs are left for a
    client to offer, so title and url keep their place. The other item
    fields are left out, for a client to offer."""
    by_field = {column.field: column for column in item_columns}
    items = [_planned(by_field[name]) for name in DEFAULT_ITEM_FIELDS if name in by_field]
    room = INPUT_MAP_MAX_ENTRIES - len(items)
    planned = [PlannedColumn(label=field_label(o.field), type=OUTPUT_COLUMN_TYPE, source=o) for o in outputs[:room]]
    planned += items
    taken: set[str] = set()
    named: list[PlannedColumn] = []
    for column in planned:
        label, number = column.label, 2
        while label.casefold() in taken:
            label, number = f"{column.label} {number}", number + 1
        taken.add(label.casefold())
        named.append(PlannedColumn(label=label, type=column.type, source=column.source))
    left_out = [column.field for column in item_columns if column.field not in DEFAULT_ITEM_FIELDS]
    return ChosenColumns(columns=named, left_out=left_out)


def _planned(column: DerivedColumn, *, label: str | None = None) -> PlannedColumn:
    """An item field's column: its label (or `label`) and its type, as the
    integration derives it."""
    return PlannedColumn(label=label or column.label, type=BowerColumnType(column.type), source=column.field)


def _refuse_unknown(
    names_at: list[tuple[str, str]], by_field: dict[str, DerivedColumn], item_columns: list[DerivedColumn]
) -> None:
    """Refuse item fields the watch's items don't have, each under its path
    in the body (`names_at`: path, name), naming the fields they do have."""
    unknown = [(path, name) for path, name in names_at if name not in by_field]
    if unknown:
        known = ", ".join(column.field for column in item_columns) or "none"
        message = (
            f"the watch's items have no field {', '.join(name for _path, name in unknown)}; its fields are {known}"
        )
        errors = {path: [f"the watch's items have no field {name}; its fields are {known}"] for path, name in unknown}
        raise BowerConnectError(message, errors=errors)


@dataclass(frozen=True)
class ResolvedSignal:
    """The signal a connect sends to: its saved id and name in Settings |
    OpenBower (no id on a dry run), OpenBower's id (none on a dry run that
    would create it), its columns, the step's column key -> source map, and
    the chosen item fields no column takes."""

    signal_id: str | None
    label: str
    external_id: str | None
    columns: list[BowerConnectColumn]
    column_map: dict[str, InputRef]
    unmatched_fields: list[str]

    def not_saved(self, reason: str) -> str:
        """Why the step wasn't saved, the signal being saved already, and what
        to do: send a step to it, never make another."""
        return (
            f"The signal {self.label} was saved, but the step wasn't ({reason}). "
            f"Point a step at {self.label} rather than making another signal."
        )


def planned(label: str, chosen: ChosenColumns) -> ResolvedSignal:
    """A new signal as a dry run shows it: no ids and no column keys yet."""
    columns = [connect_column(c.label, c.type, c.source) for c in chosen.columns]
    return ResolvedSignal(
        signal_id=None, label=label, external_id=None, columns=columns, column_map={}, unmatched_fields=[]
    )


def existing(
    spec: BowerConnectExisting, chosen: ChosenColumns, signals: OpenBowerSignalService, *, label: str
) -> tuple[ResolvedSignal, list[SignalColumn]]:
    """An existing signal before it's saved: its id from the URL, its columns
    read (once: returned too, for its import) and matched to the item fields."""
    external_id = signals.external_id_of(spec.webhook_url)
    read = signals.read_columns(spec.webhook_url)
    matched = signals.matched(read, chosen.derived(), every_field=bool(spec.fields))
    resolved = ResolvedSignal(
        signal_id=None,
        label=label,
        external_id=external_id,
        columns=filled_columns(matched.columns),
        column_map=dict(matched.column_map),
        unmatched_fields=matched.unmatched_fields,
    )
    return resolved, read


def connect_column(label: str, type_: BowerColumnType | str, source: InputRef, *, key: str = "") -> BowerConnectColumn:
    """A column as connect-bower answers it: what fills it (`source`), an
    item field or a step's output, and that field's name alone (`field`)."""
    field = source.field if isinstance(source, StepOutput) else source
    return BowerConnectColumn(key=key, label=label, type=type_, field=field, source=source)


def filled_columns(columns: list[FilledColumn]) -> list[BowerConnectColumn]:
    """The integration's filled columns as connect-bower answers them."""
    return [
        BowerConnectColumn(key=c.key, label=c.label, type=c.type, field=c.field, source=c.field or None)
        for c in columns
    ]


# The settings of a step that say when it sends.
_TIMING = frozenset({"delivery", "digest_interval_seconds"})


def pointed_config(spec: BowerConnectInput, signal: ResolvedSignal, current: BowerConfig | None) -> BowerConfig:
    """The step's settings, sending to `signal` with its columns: a new
    step's timing is `spec`'s (instant when it names none); the watch's own
    step (`current`, its saved settings) keeps its own unless `spec` names it."""
    if current is None:
        return BowerConfig(
            signal_id=signal.signal_id,
            columns=signal.column_map,
            delivery=spec.delivery,
            digest_interval_seconds=spec.digest_interval_seconds,
        )
    named = spec.model_dump(include=set(_TIMING & spec.model_fields_set))
    # Validated as a whole (a timing named alone is checked against the step's own).
    return BowerConfig.model_validate(
        {**current.model_dump(), "signal_id": signal.signal_id, "url": None, "columns": signal.column_map, **named}
    )


def saved_config(step: WatchAction) -> BowerConfig:
    """The watch's own step's saved settings, which pointing it at a signal
    starts from. Settings this server can't read are refused (nothing is made)."""
    try:
        config = load_config(step)
    except (ValidationError, ValueError, KeyError) as exc:
        raise StepSettingsUnreadable() from exc
    if not isinstance(config, BowerConfig):
        raise TypeError(f"step {step.id} is {step.kind}, not an OpenBower step")
    return config
