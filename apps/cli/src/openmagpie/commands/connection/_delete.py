"""`magpie connection delete`: disconnect, the saved key deleted. A
connection a step uses (an LLM it runs on, a Slack workspace it posts
through) is refused (409 `llm_connection_in_use`, `slack_connection_in_use`):
the server's words, then the list of the watches using it. The default of a kind
an account keeps several of is refused while others are left (409
`default_delete_refused`): the server's words, then the edit that makes
another one the default."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager

import typer

from openmagpie_schema.connection_kinds import CONNECTION_KINDS
from openmagpie_schema.connection_refusals import (
    ConnectionDefaultDeleteRefusedResponse,
)
from openmagpie_schema.resource_refusals import IN_USE_RESPONSES

from ... import console
from ...api.connection import ConnectionWire
from ...context import AppContext, app_ctx
from ...http.errors import ApiError
from .._shared import _handle_api_errors, _is_coded_refusal, _refused_while_in_use
from .._shared.connections import DEFAULT_FLAG
from ._apps import connection_app
from ._kinds import known_kind, label

# The code of the refusal a default's delete gets while others are left.
_DEFAULT_DELETE_REFUSED = ConnectionDefaultDeleteRefusedResponse.model_fields["error"].default
# The codes of the refusal a connection's delete gets while a step uses it.
_IN_USE = frozenset(
    IN_USE_RESPONSES[resource].model_fields["error"].default
    for spec in CONNECTION_KINDS.values()
    if (resource := spec.step_resource) is not None
)


@connection_app.command("delete")
@_handle_api_errors
def delete(
    connection_id: str = typer.Argument(..., help="Connection id."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Disconnect: the connection and its saved secret are deleted. Destructive and not reversible."""
    ac = app_ctx()
    connection = ac.api.connection.get(connection_id)
    if not yes:
        if not sys.stdin.isatty():
            console.warn(
                f"Piped input: can't prompt. Re-run with --yes to disconnect {label(connection)} ({connection.id})."
            )
            raise typer.Exit(code=1)
        console.warn(
            f"Disconnect {label(connection)} ({connection.id})? Its saved {_secret_words(connection)} is deleted."
        )
        if not typer.confirm("Disconnect?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    in_use = _refused_while_in_use(codes=_IN_USE, list_command=f"magpie watch list --connection {connection_id}")
    with in_use, _refused_as_the_default(ac, connection):
        ac.api.connection.delete(connection_id)
    console.success(f"Disconnected {label(connection)} ({connection.id})")


@contextmanager
def _refused_as_the_default(ac: AppContext, connection: ConnectionWire) -> Iterator[None]:
    """Around the delete: refused as the default, the server's words and the
    edit that makes another one of its kind the default (when this magpie
    knows its kind and one is found), then exit 1. Any other error goes on
    to the command's error handling."""
    try:
        yield
    except ApiError as e:
        if e.status != 409 or not _is_coded_refusal(e.body) or e.body["error"] != _DEFAULT_DELETE_REFUSED:
            raise
        console.error(e.body["detail"])
        if other := _another_of_its_kind(ac, connection):
            console.hint(f"To make another one the default: `magpie connection edit {other} {DEFAULT_FLAG}`.")
        raise typer.Exit(code=1) from e


def _another_of_its_kind(ac: AppContext, connection: ConnectionWire) -> str | None:
    """Another connection of `connection`'s kind to make the default, or None
    (a kind this magpie doesn't know, none found, or the list refused: the
    server's words already say what to do)."""
    kind = known_kind(connection)
    if kind is None:
        return None
    try:
        listed = ac.api.connection.list(kind=kind, limit=2).items
    except ApiError:
        return None
    return next((c.id for c in listed if c.id != connection.id), None)


def _secret_words(connection: ConnectionWire) -> str:
    """What its secret is called ("API key", "bot token"); "secret" for a
    kind this magpie doesn't know."""
    kind = known_kind(connection)
    return "secret" if kind is None else CONNECTION_KINDS[kind].secret_words()
