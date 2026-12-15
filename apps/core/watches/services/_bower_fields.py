"""The item fields a watch can send to OpenBower: one column per field its
items have (`WatchItemFieldsService`) that a cell can hold, each with the
OpenBower type its values fit, narrowed to the fields a connect names."""

from __future__ import annotations

import types
import typing
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from openmagpie_schema.watch_enums import BowerColumnType

from ._bower_errors import BowerConnectError

if TYPE_CHECKING:
    from .item_fields import ItemField

# String fields holding an absolute link, so OpenBower renders them as one.
# Reddit's `permalink` is a path (`/r/.../comments/...`), so it stays text;
# the item's `url` carries the same post as an absolute link.
_URL_FIELDS = frozenset({"url", "external_url", "feed_url"})


@dataclass(frozen=True)
class DerivedColumn:
    field: str
    label: str
    type: str


@dataclass(frozen=True)
class ChosenColumns:
    """The columns a connect sends, and the item fields it leaves out."""

    columns: list[DerivedColumn]
    left_out: list[str]


def cell_columns(fields: Sequence[ItemField]) -> list[DerivedColumn]:
    """A column for each of `fields` a cell can hold (`column_type`), in
    their order: lists and objects are left out."""
    typed = [(field, column_type(field.name, field.annotation)) for field in fields]
    return [DerivedColumn(field=f.name, label=f.label, type=t) for f, t in typed if t is not None]


def choose(derived: list[DerivedColumn], names: list[str]) -> ChosenColumns:
    """The derived columns for `names`, in that order; every column when
    `names` is empty. A name the watch's sources do not produce is refused,
    naming the ones they do."""
    if not names:
        return ChosenColumns(columns=derived, left_out=[])
    by_field = {column.field: column for column in derived}
    unknown = [name for name in names if name not in by_field]
    if unknown:
        raise BowerConnectError(
            f"the watch's items have no field {', '.join(unknown)}; "
            f"its fields are {', '.join(column.field for column in derived)}"
        )
    chosen = set(names)
    left_out = [column.field for column in derived if column.field not in chosen]
    return ChosenColumns(columns=[by_field[name] for name in names], left_out=left_out)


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
