"""`magpie connection check`: ask a saved connection's service now (Check
now: the server keeps what it says; while a check of it is already running
it answers with the last one rather than starting another), one line, an
LLM's models, and on a failure the edit that fixes it.

A server older than Check now (its route a 404 page) has its connection
checked with the settings sent, nothing kept. Drop that once the oldest
server this CLI supports has Check now."""

from __future__ import annotations

from typing import Any

import typer

from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import ConnectionSettingsBase

from ... import console
from ...api.connection import ConnectionWire
from ...context import app_ctx
from ...http.errors import ApiError
from .._shared import _handle_api_errors, _is_missing_endpoint
from .._shared.connections import edit_fix
from ._apps import connection_app
from ._kinds import has_saved_key, label, settings_class_of, settings_class_or_refuse


@connection_app.command("check")
@_handle_api_errors
def check(connection_id: str = typer.Argument(..., help="Connection id.")) -> None:
    """Check a connection with its service now. Exits 1 when it doesn't work."""
    ac = app_ctx()
    connection = ac.api.connection.get(connection_id)
    try:
        status = ac.api.connection.check_now(connection.id)
    except ApiError as exc:
        if not _is_missing_endpoint(exc):
            raise
        # This way sends the settings, so only ones this magpie knows.
        _check_settings_unsaved(settings_class_or_refuse(connection, "check"), connection)
        return
    if status.checking:
        console.warn("A check of it is already running: this is the last one.")
    _say(connection, status)


def _say(connection: ConnectionWire, status: ConnectionStatusResponse) -> None:
    """What the check found: it works (and what it serves), or what's wrong
    and the edit that fixes it (exit 1)."""
    cls = settings_class_of(connection)
    if status.available and not status.problem:
        console.success(f"{label(connection)} works{_models(cls, connection, status.available_models)}")
        return
    if status.checked_at is None:
        console.warn(f"{label(connection)} hasn't been checked yet. Run this again in a moment.")
        raise typer.Exit(code=1)
    console.error(f"{label(connection)}: {status.problem or status.unreachable_reason or 'the check failed'}")
    if status.available_models:
        console.log(f"It serves {', '.join(status.available_models)}.")
    if hint := _fix_for(cls, connection, status.field):
        console.hint(hint)
    raise typer.Exit(code=1)


def _models(cls: type[ConnectionSettingsBase] | None, connection: ConnectionWire, models: list[str]) -> str:
    """An LLM's models after the line, its default model marked."""
    if not models:
        return ""
    default = connection.settings.get(cls.MODEL_FIELD) if cls is not None and cls.MODEL_FIELD else None
    return " | models: " + ", ".join(f"{m} (default)" if m == default else m for m in models)


def _check_settings_unsaved(cls: type[ConnectionSettingsBase], connection: ConnectionWire) -> None:
    """A server older than Check now: the saved settings sent and checked,
    nothing kept."""
    result = app_ctx().api.connection.check(_check_body(connection))
    if result.ok:
        console.success(
            f"{label(connection)} works | {result.duration_ms} ms{_models(cls, connection, result.listed())}"
        )
        return
    console.error(f"{label(connection)}: {result.error or 'the check failed'} | {result.duration_ms} ms")
    if hint := _fix_for(cls, connection, result.field):
        console.hint(hint)
    raise typer.Exit(code=1)


def _fix_for(cls: type[ConnectionSettingsBase] | None, connection: ConnectionWire, field: str | None) -> str | None:
    """The edit that fixes a failed check, when it failed on a setting the
    edit sets (its address, key or default model); none for anything else
    (the service down) or a kind or API this magpie doesn't know."""
    if cls is None or field is None or field not in (cls.ADDRESS_FIELD, cls.MODEL_FIELD, *cls.SECRET_FIELDS):
        return None
    return edit_fix(cls, connection.id, [field], has_key=has_saved_key(connection, cls))


def _check_body(connection: ConnectionWire) -> dict[str, Any]:
    """A saved connection as a check body: its settings as read (secrets
    masked, so the server checks the saved ones)."""
    return {"kind": str(connection.kind), "settings": dict(connection.settings), "connection_id": connection.id}
