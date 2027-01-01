"""`magpie connection slack channels`: the channels a Slack connection's app
can see, by name, with whether it's in each (it posts only where it is), for a
Slack step's `channel_id`. A connection of another kind is refused here,
before any call. `--search` keeps the channels whose name has its text, in
the CLI: Slack's list has no name filter, so the server reads it all anyway."""

from __future__ import annotations

import typer

from openmagpie_schema.connections import ConnectionKind

from ... import console
from ...context import app_ctx
from .._shared import (
    _columns_option,
    _emit_columns_items,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _print_columns_option,
    _transpose_option,
    col,
)
from ._apps import slack_app
from ._kinds import label

NO_CHANNELS = "The app can't see any channels yet: invite it to one in Slack."
NOT_EVERY = "That's not every channel: Slack stopped answering, or there are more than this lists."


def _no_match(search: str, *, complete: bool) -> str:
    if complete:
        return f'No channel\'s name has "{search}".'
    return f"No channel's name has \"{search}\" in what Slack listed: it's not every channel."


def _yes(value: object) -> str:
    return "yes" if value else console.EMPTY


_CHANNEL_COLUMNS = [
    col("ID:id", width=12),
    col("CHANNEL:name", width=32),
    col("PRIVATE:is_private", fmt=_yes),
    col("APP IN IT:is_member", fmt=lambda value: "yes" if value else "no"),
]


@slack_app.command("channels")
@_handle_api_errors
def channels(
    connection_id: str = typer.Argument(..., help="A Slack connection's id."),
    search: str | None = typer.Option(
        None, "--search", help="Only the channels whose name has this text (case insensitive)."
    ),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("channel"),
    print_columns: bool = _print_columns_option("channel"),
    jsonl: bool = _jsonl_rows_option("channel"),
    output: str | None = _list_output_option(paginated=False),
) -> None:
    """List the channels a Slack connection can see: their ids go in a Slack step's `channel_id`."""
    if search is not None and not search.strip():
        raise typer.BadParameter("give some text to look for in a channel's name", param_hint="--search")
    ac = app_ctx()
    connection = ac.api.connection.get(connection_id)
    if connection.kind != ConnectionKind.SLACK:
        console.error(f"{label(connection)} isn't a Slack connection: only a Slack connection has channels.")
        raise typer.Exit(code=1)
    listed = ac.api.connection.slack_channels(connection_id)
    items = listed.items
    empty_msg = NO_CHANNELS if listed.complete else NOT_EVERY
    if search is not None:
        wanted = search.strip()
        items = [channel for channel in items if wanted.casefold() in channel.name.casefold()]
        empty_msg = _no_match(wanted, complete=listed.complete)
    _emit_columns_items(
        # --print-columns names what a channel has, matched or not.
        items=listed.items if print_columns else items,
        record_of=lambda channel: channel.model_dump(mode="json"),
        default_columns=_CHANNEL_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=empty_msg,
    )
    if jsonl or output is not None or print_columns or not items:
        return
    if not listed.complete:
        console.warn(NOT_EVERY)
    if any(not channel.is_member for channel in items):
        console.hint("The app posts only where it's in: type /invite and the app's name in a channel to add it.")
