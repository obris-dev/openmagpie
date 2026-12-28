"""`magpie connection check`: ask the service whether a saved connection
still works, one line, and on a failure the edit that fixes it."""

from __future__ import annotations

from typing import Any

import typer

from openmagpie_schema.connections import ConnectionSettingsBase

from ... import console
from ...api.connection import ConnectionWire
from ...context import app_ctx
from .._shared import _handle_api_errors
from .._shared.connections import ADDRESS_FLAG, SECRET_FLAG
from ._apps import connection_app
from ._kinds import label, settings_class_or_refuse


@connection_app.command("check")
@_handle_api_errors
def check(connection_id: str = typer.Argument(..., help="Connection id.")) -> None:
    """Check a connection with its service. Exits 1 when it doesn't work."""
    ac = app_ctx()
    connection = ac.api.connection.get(connection_id)
    cls = settings_class_or_refuse(connection, "check")
    result = ac.api.connection.check(_check_body(connection))
    if result.ok:
        console.success(f"{label(connection)} works | {result.duration_ms} ms")
        if result.models:
            console.log(f"Models: {', '.join(result.models)}")
        return
    console.error(f"{label(connection)}: {result.error or 'the check failed'} | {result.duration_ms} ms")
    if result.models:
        console.log(f"Models it serves: {', '.join(result.models)}")
    if hint := _fix_for(cls, connection, result.field):
        console.hint(hint)
    raise typer.Exit(code=1)


def _fix_for(cls: type[ConnectionSettingsBase], connection: ConnectionWire, field: str | None) -> str | None:
    """The edit that fixes a failed check, by the setting it failed on: a
    secret -> a new key; the address -> a new address (which takes the key
    again); anything else (the service down) -> none."""
    if field in cls.SECRET_FIELDS:
        return f"Enter a new one: `magpie connection edit {connection.id} {SECRET_FLAG}`."
    if field == cls.ADDRESS_FIELD:
        return f"Change the address: `magpie connection edit {connection.id} {ADDRESS_FLAG} <address> {SECRET_FLAG}`."
    return None


def _check_body(connection: ConnectionWire) -> dict[str, Any]:
    """A saved connection as a check body: its settings as read (secrets
    masked, so the server checks the saved ones)."""
    return {"kind": str(connection.kind), "settings": dict(connection.settings), "connection_id": connection.id}
