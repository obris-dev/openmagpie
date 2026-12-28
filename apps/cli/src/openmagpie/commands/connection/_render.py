"""Rendering for `magpie connection` reads: the `list` columns and the detail
field-table (as `webhook`'s). Secrets come masked from the server."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.connections import ConnectionKind, settings_class

from ... import console
from ...api.connection import ConnectionMutationResponse, ConnectionWire
from .._shared import col

# Default `connection list` columns: what it is, its name and whether it's
# the default (an LLM's), and where it connects (`address`, from `record_of`).
_CONNECTION_COLUMNS = [
    col("ID:id"),
    col("KIND:kind"),
    col("NAME:name"),
    col("DEFAULT:is_default"),
    col("URL:address"),
]


def connection_record(connection: ConnectionWire) -> dict[str, Any]:
    """A connection as a `list` row: its fields, plus `address`, its kind's
    address setting (empty for a kind this version doesn't know)."""
    record = connection.model_dump(mode="json")
    kind = connection.kind
    record["address"] = (
        connection.settings.get(settings_class(kind).ADDRESS_FIELD, "") if isinstance(kind, ConnectionKind) else ""
    )
    return record


def _print_connection(connection: ConnectionWire | ConnectionMutationResponse, title: str) -> None:
    """A connection as a FIELD | VALUE table, like every other detail view;
    each setting on its own row, secrets as `***`."""
    console.header(title)
    rows: list[tuple[str, str]] = [
        ("kind", str(connection.kind)),
        *(
            (("name", connection.name), ("default", "yes" if connection.is_default else "no"))
            if connection.name
            else ()
        ),
        *((name, console.EMPTY if value in (None, "") else str(value)) for name, value in connection.settings.items()),
    ]
    columns: list[console.Column[tuple[str, str]]] = [
        console.Column("FIELD", lambda kv: kv[0], width=16),
        console.Column("VALUE", lambda kv: kv[1], width=64),
    ]
    console.table(rows, columns)
