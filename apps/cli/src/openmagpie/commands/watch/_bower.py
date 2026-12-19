"""`magpie watch connect-bower`: send a watch's items to OpenBower.

Adds a `bower` action delivering to a custom signal: an existing one, by its
webhook URL (`--webhook-url`, read from piped stdin or a hidden prompt), or a
new one created with a column per item field (`--new`, through the account's
OpenBower connection: `magpie connection create --kind openbower --url
<address>`). The webhook URL is never read from argv.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

import typer
from pydantic import ValidationError

from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.watch import (
    BowerConnectColumn,
    BowerConnectExisting,
    BowerConnectInput,
    BowerConnectNew,
    BowerConnectResponse,
)
from openmagpie_schema.watch_enums import DeliveryCadence

from ... import console
from ...context import app_ctx
from .._shared import _abort_unexpected, _abort_union_validation_error, _handle_api_errors, _read_secret
from .._shared.connections import create_command
from ._actions import _print_action_detail
from ._apps import watch_app

# How to connect OpenBower, as `magpie connection create` takes it.
_CONNECT_OPENBOWER = create_command(ConnectionKind.OPENBOWER)
# The flag before the key was saved once; kept hidden so it says what to do.
_API_URL_GONE = (
    f"--api-url is gone: save the OpenBower server and key once with `{_CONNECT_OPENBOWER}`, "
    "then create the signal with --new."
)


@watch_app.command("connect-bower")
@_handle_api_errors
def connect_bower(
    watch_id: str = typer.Argument(..., help="Watch id (from `magpie watch list`)."),
    webhook_url: bool = typer.Option(
        False, "--webhook-url", help="Connect an existing signal by its webhook URL, piped or typed when asked."
    ),
    new: bool = typer.Option(False, "--new", help="Create a new signal through the account's OpenBower connection."),
    api_url: str = typer.Option("", "--api-url", hidden=True),
    label: str = typer.Option("", "--label", help="A new signal's name in OpenBower. Defaults to the watch's name."),
    fields: str = typer.Option(
        "", "--fields", help="Item fields to send, comma-separated, e.g. title,url. Sends every field when omitted."
    ),
    digest: int | None = typer.Option(
        None,
        "--digest",
        min=1,
        help="Send items in batches every this many seconds. Omit to send each as it matches.",
    ),
    rank: int | None = typer.Option(
        None, "--rank", "-r", min=0, help="Where the action goes in the chain (0-based). Appends when omitted."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Show what it would connect, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Send a watch's items to an OpenBower signal, as rows.

    With --webhook-url, connects an existing signal: its columns are matched
    to the item fields by name. With --new, creates a signal with a column
    per item field the watch's sources produce, through the account's
    OpenBower connection (`magpie connection create`). --fields
    sends only the item fields it names (for a new signal, in that column
    order); --dry-run lists every field to pick from. Either way the watch
    gets a `bower` action, which keeps the signal's webhook URL."""
    if api_url:
        # The address given, so the hint runs as typed.
        console.error(_API_URL_GONE.replace("<address>", api_url))
        raise typer.Exit(code=1)
    if webhook_url == new:
        console.error(
            "Give --webhook-url to connect an existing signal, or --new to create one "
            f"(with the OpenBower connection: `{_CONNECT_OPENBOWER}`)."
        )
        raise typer.Exit(code=1)
    if webhook_url and label:
        console.error("--label names a new signal; an existing one keeps its name.")
        raise typer.Exit(code=1)
    if not yes and not dry_run and not sys.stdin.isatty():
        # Only --webhook-url reads anything (the URL), so only it has a prompt to offer.
        prompt = ", or run without the pipe to paste the URL at a hidden prompt" if webhook_url else ""
        console.error(
            f"Input is piped, so there is no prompt to confirm. Check it with --dry-run, then re-run with --yes{prompt}."
        )
        raise typer.Exit(code=1)
    common = {
        "fields": _field_names(fields),
        "delivery": DeliveryCadence.DIGEST if digest is not None else DeliveryCadence.INSTANT,
        "digest_interval_seconds": digest or 0,
        "rank": rank,
    }
    try:
        if webhook_url:
            body: BowerConnectInput = BowerConnectExisting(webhook_url=_read_webhook_url(), **common)
        else:
            body = BowerConnectNew(new_signal=True, label=label, **common)
    except ValidationError as exc:
        _abort_union_validation_error(exc, header="Connect error:")
    words = _WORDS[type(body)]
    api = app_ctx().api.watch
    preview = api.connect_bower(watch_id, body, dry_run=True)
    if not preview.dry_run or (isinstance(body, BowerConnectNew) and preview.external_id):
        raise _abort_unexpected(
            "asked for a dry run but the server reported a created signal", preview.external_id, noun="signal"
        )
    _print_columns(words.preview.format(label=preview.signal_label, id=preview.external_id), preview)
    if dry_run:
        if not body.fields:
            _print_fields_hint(preview)
        console.warn("Dry run only. Nothing was changed.")
        return
    if not yes:
        if not typer.confirm(words.question):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    connected = api.connect_bower(watch_id, body)
    if connected.dry_run or connected.action is None:
        raise _abort_unexpected("the connect did not report the action it added", connected.external_id, noun="signal")
    console.success(words.done.format(label=connected.signal_label, id=connected.external_id))
    _print_action_detail(connected.action, title=f"Added action {connected.action.id}:")


@dataclass(frozen=True)
class _Words:
    """A route's copy, each with `{label}` / `{id}` for the signal."""

    preview: str
    question: str
    done: str


_WORDS: dict[type, _Words] = {
    BowerConnectNew: _Words(
        preview="Would create the OpenBower signal '{label}' with these columns:",
        question="Create the signal and add the action?",
        done="Created the OpenBower signal '{label}' ({id}).",
    ),
    BowerConnectExisting: _Words(
        preview="Would send to the OpenBower signal {id}, filling these columns:",
        question="Add the action?",
        done="Connected the OpenBower signal {id}.",
    ),
}


def _print_columns(title: str, response: BowerConnectResponse) -> None:
    console.log(title)
    for column in response.columns:
        if column.field:
            console.log(f"  {_named(column)} ({column.type}) <- {column.field}")
    blank = [_named(column) for column in response.columns if not column.field]
    if blank:
        why = "no chosen field matches" if response.left_out_fields else "no item field matches"
        console.log(f"Left blank ({why}): {', '.join(blank)}")
    if response.unmatched_fields:
        console.log(f"Not sent (no column takes them): {', '.join(response.unmatched_fields)}")
    if response.left_out_fields:
        console.log(f"Not sent (left out by --fields): {', '.join(response.left_out_fields)}")


def _print_fields_hint(response: BowerConnectResponse) -> None:
    """How to send fewer fields, with the first few that would be sent."""
    sent = [column.field for column in response.columns if column.field]
    if len(sent) > 1:
        console.log(f"Send fewer with --fields, e.g. --fields {','.join(sent[:3])}")


def _field_names(fields: str) -> list[str]:
    """`title, url` -> ["title", "url"]; blanks between commas dropped."""
    return [name.strip() for name in fields.split(",") if name.strip()]


def _named(column: BowerConnectColumn) -> str:
    """A column's label, with its key when it has one (an existing signal's,
    or a created one's): the key is what a hand-written `fields` map uses."""
    return f"{column.label} [{column.key}]" if column.key else column.label


def _read_webhook_url() -> str:
    """The signal's webhook URL, never from argv (its token is the
    credential): the first line of piped stdin, else a hidden prompt."""
    url = _read_secret("Webhook URL")
    if not url:
        console.error("No webhook URL. Pipe it on stdin or run interactively.")
        raise typer.Exit(code=1)
    return url
