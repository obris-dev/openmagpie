"""Our item fields in OpenBower's terms, and back: the column type a
field's values fit, a column for each field a cell can hold, which column
types take a field's values, a signal's columns matched to item fields by
label, and a created signal's columns keyed back to the fields they were
made for."""

from __future__ import annotations

import types
import typing
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from openmagpie_schema.watch_enums import BowerColumnType

from .exceptions import SignalCreatedOddly
from .services.client import CreatedSignal, SignalColumn

# String fields holding an absolute link, so OpenBower renders them as one.
# Reddit's `permalink` is a path (`/r/.../comments/...`), so it stays text;
# the item's `url` carries the same post as an absolute link.
_URL_FIELDS = frozenset({"url", "external_url", "feed_url"})


# A field's derived type -> the column types that take its values. A text
# column takes anything; a date column keeps a timestamp's day.
_TAKES: dict[str, set[str]] = {
    BowerColumnType.TEXT: {BowerColumnType.TEXT},
    BowerColumnType.NUMBER: {BowerColumnType.NUMBER, BowerColumnType.TEXT},
    BowerColumnType.URL: {BowerColumnType.URL, BowerColumnType.TEXT},
    BowerColumnType.DATETIME: {BowerColumnType.DATETIME, BowerColumnType.DATE, BowerColumnType.TEXT},
}


class NamedField(Protocol):
    """An item field as a column is made from it (a watch's `ItemField`)."""

    @property
    def name(self) -> str: ...

    @property
    def label(self) -> str: ...

    @property
    def annotation(self) -> Any: ...


@dataclass(frozen=True)
class DerivedColumn:
    field: str
    label: str
    type: str


@dataclass(frozen=True)
class FilledColumn:
    """A signal column and the item field that fills it (`field` empty for
    one left blank): OpenBower's key, label and type for it. The
    integration's own shape; each endpoint answers it in its own wire
    model."""

    key: str
    label: str
    type: str
    field: str


@dataclass(frozen=True)
class SignalMatch:
    """How a watch's item fields fill an existing signal: `columns` lists
    every signal column (`field` empty for one left blank), `column_map` is the
    action's column key -> item field map, and `unmatched_fields` the item
    fields no column takes."""

    columns: list[FilledColumn]
    column_map: dict[str, str]
    unmatched_fields: list[str]


def cell_columns(fields: Sequence[NamedField]) -> list[DerivedColumn]:
    """A column for each of `fields` a cell can hold (`column_type`), in
    their order: lists and objects are left out."""
    typed = [(field, column_type(field.name, field.annotation)) for field in fields]
    return [DerivedColumn(field=f.name, label=f.label, type=t) for f, t in typed if t is not None]


def column_type(name: str, annotation: Any) -> str | None:
    """The OpenBower column type a field's values fit, or None when a cell
    can't hold them (a list or an object)."""
    # Every value Magpie sends must fit its column's type, or OpenBower
    # refuses the whole push, so only an integer is a `number`, and a
    # timestamp is a `datetime` (an item's timestamps are UTC-aware, dumped
    # with their offset).
    base = _without_none(annotation)
    if base is bool:
        return BowerColumnType.TEXT
    if base is int:
        return BowerColumnType.NUMBER
    if base is datetime:
        return BowerColumnType.DATETIME
    if base is str:
        return BowerColumnType.URL if name in _URL_FIELDS else BowerColumnType.TEXT
    return None


def _without_none(annotation: Any) -> Any:
    """`X | None` -> `X`; anything else unchanged."""
    if isinstance(annotation, types.UnionType) or typing.get_origin(annotation) is typing.Union:
        members = [arg for arg in typing.get_args(annotation) if arg is not type(None)]
        if len(members) == 1:
            return members[0]
    return annotation


def match(columns: list[SignalColumn], item_fields: list[tuple[str, str, str]]) -> SignalMatch:
    """Each signal column filled by the item field whose label matches its
    own (case aside) and whose values its type takes. `item_fields` is
    (field, label, type) per field the watch's sources produce."""
    by_label = {label.casefold(): (field, field_type) for field, label, field_type in item_fields}
    answered: list[FilledColumn] = []
    column_map: dict[str, str] = {}
    for column in columns:
        field = ""
        found = by_label.get(column.label.casefold())
        if found is not None and column.type in _TAKES.get(found[1], set()):
            field = found[0]
            column_map[column.key] = field
        answered.append(FilledColumn(key=column.key, label=column.label, type=column.type, field=field))
    used = set(column_map.values())
    unmatched = [field for field, _label, _type in item_fields if field not in used]
    return SignalMatch(columns=answered, column_map=column_map, unmatched_fields=unmatched)


def keyed_columns(created: CreatedSignal, derived: list[DerivedColumn]) -> tuple[list[FilledColumn], dict[str, str]]:
    """The created signal's columns, keyed back to the item fields they were
    made for (by label), and the column key -> field map. A column the answer
    lacks is `SignalCreatedOddly`, naming the signal it made."""
    by_label = {column.label: column for column in created.sheet.columns}
    column_map: dict[str, str] = {}
    answered: list[FilledColumn] = []
    for column in derived:
        made = by_label.get(column.label)
        if made is None:
            raise SignalCreatedOddly(
                f"OpenBower created the signal without a {column.label!r} column",
                external_id=created.sheet.id,
                label=created.sheet.label,
            )
        column_map[made.key] = column.field
        answered.append(FilledColumn(key=made.key, label=made.label, type=made.type, field=column.field))
    return answered, column_map
