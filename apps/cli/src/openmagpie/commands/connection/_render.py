"""Rendering for `magpie connection` reads: the `list` columns and the detail
field-table (as `webhook`'s). Secrets come masked from the server."""

from __future__ import annotations

from contextlib import suppress
from typing import Any

from openmagpie_schema.connection_kinds import UnknownApiError, settings_class
from openmagpie_schema.connections import ConnectionKind

from ... import console
from ...api.connection import ConnectionMutationResponse, ConnectionWire
from .._shared import col

# Default `connection list` columns: what it is, its name and whether it's
# the default (a kind an account keeps several of), and where it connects
# (`address`, from `connection_record`).
_CONNECTION_COLUMNS = [
    col("ID:id"),
    col("KIND:kind"),
    col("NAME:name"),
    col("DEFAULT:is_default", fmt=lambda v: is_default_word(v)),
    col("URL:address"),
]


def is_default_word(is_default: bool) -> str:
    """Whether a connection is its kind's default, the same in the list and
    the detail view."""
    return "yes" if is_default else console.EMPTY


def connection_record(connection: ConnectionWire) -> dict[str, Any]:
    """A connection as a `list` row: its fields, plus `address`, its kind's
    address setting (empty for a kind or an API this version doesn't know)."""
    record = connection.model_dump(mode="json")
    address = ""
    if isinstance(connection.kind, ConnectionKind):
        with suppress(UnknownApiError):
            address = connection.settings.get(settings_class(connection.kind, connection.settings).ADDRESS_FIELD, "")
    record["address"] = address
    return record


def _print_connection(connection: ConnectionWire | ConnectionMutationResponse, title: str) -> None:
    """A connection as a FIELD | VALUE table, like every other detail view;
    each setting on its own row, secrets as `***`."""
    console.header(title)
    rows: list[tuple[str, str]] = [
        ("kind", str(connection.kind)),
        *((("name", connection.name), ("default", is_default_word(connection.is_default))) if connection.name else ()),
        *((name, console.EMPTY if value in (None, "") else str(value)) for name, value in connection.settings.items()),
    ]
    columns: list[console.Column[tuple[str, str]]] = [
        console.Column("FIELD", lambda kv: kv[0], width=16),
        console.Column("VALUE", lambda kv: kv[1], width=64),
    ]
    console.table(rows, columns)
