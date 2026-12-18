"""Rendering for `magpie connection` reads: the `list` columns and the detail
field-table (as `webhook`'s). Secrets come masked from the server."""

from __future__ import annotations

from openmagpie_schema.connections import OpenBowerSettings

from ... import console
from ...api.connection import ConnectionMutationResponse, ConnectionWire
from .._shared import col

# Default `connection list` columns: what it is and where it connects (its
# kind's address setting; one kind today, so the column reads OpenBower's).
_CONNECTION_COLUMNS = [
    col("ID:id"),
    col("KIND:kind"),
    col(f"URL:settings.{OpenBowerSettings.ADDRESS_FIELD}"),
]


def _print_connection(connection: ConnectionWire | ConnectionMutationResponse, title: str) -> None:
    """A connection as a FIELD | VALUE table, like every other detail view;
    each setting on its own row, secrets as `***`."""
    console.header(title)
    rows: list[tuple[str, str]] = [
        ("kind", str(connection.kind)),
        *((name, console.EMPTY if value in (None, "") else str(value)) for name, value in connection.settings.items()),
    ]
    columns: list[console.Column[tuple[str, str]]] = [
        console.Column("FIELD", lambda kv: kv[0], width=16),
        console.Column("VALUE", lambda kv: kv[1], width=64),
    ]
    console.table(rows, columns)
