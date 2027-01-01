"""`magpie openbower signal` verbs: template, create, import, list, get,
edit, refresh, delete (as `webhook`'s). `create` makes a signal in
OpenBower with the account's connection from a YAML config (a file, stdin,
or the template in $EDITOR); `import` saves an existing one by its webhook
URL. A webhook URL holds its signal's token, so it never comes from argv or
a file: it's read from piped stdin or a hidden prompt, and reads back
masked. Each write checks the body here, previews (a dry run: the name and
connection checked, or the columns read), confirms, then applies. Piped
input can't confirm, so without --yes (or --dry-run) it's refused before
the URL is read or anything is sent. A delete leaves the signal in
OpenBower, and is refused while a step sends to it (`watch list --signal`
lists them)."""

from __future__ import annotations

import sys
from enum import StrEnum
from typing import Any

import typer
import yaml
from pydantic import ValidationError

from openmagpie_schema.openbower import (
    OpenBowerSignalCreate,
    OpenBowerSignalEdit,
    OpenBowerSignalImport,
)
from openmagpie_schema.resource_refusals import in_use_code
from openmagpie_schema.watch_enums import ActionResourceKind

from ... import console
from ...api.openbower import OpenBowerSignalMutationResponse, OpenBowerSignalWire
from ...context import AppContext, app_ctx
from .._shared import (
    _abort,
    _abort_unexpected,
    _abort_union_validation_error,
    _ask,
    _check_format,
    _columns_option,
    _emit_columns_paginated,
    _emit_detail,
    _emit_doc,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _open_editor_or_abort,
    _parse_yaml_or_abort,
    _print_columns_option,
    _read_file_or_abort,
    _read_secret,
    _read_secret_from,
    _refuse_piped_unconfirmed,
    _refused_while_in_use,
    _transpose_option,
)
from ._apps import SIGNAL_TEMPLATE_YAML, signal_app
from ._render import _SIGNAL_COLUMNS, _print_signal

URL_FLAG = "--webhook-url"
_URL_PROMPT = "Webhook URL"

# The refused delete's code (`in_use_code`, shared with the server).
SIGNAL_IN_USE = in_use_code(ActionResourceKind.OPENBOWER_SIGNAL)


class _Write(StrEnum):
    """What a write does: its preview, its prompt and its outcome say so."""

    CREATE = "create"
    IMPORT = "import"
    UPDATE = "update"


# The starter's own name and columns, to know it when it's sent unchanged.
_TEMPLATE_BODY = OpenBowerSignalCreate.model_validate(yaml.safe_load(SIGNAL_TEMPLATE_YAML))

_PREVIEW = {
    _Write.CREATE: "Would create this signal in OpenBower:",
    _Write.IMPORT: "Would import this signal (its columns read from OpenBower):",
    _Write.UPDATE: "Would update this signal (its columns read from OpenBower):",
}
_DONE = {_Write.CREATE: "Created", _Write.IMPORT: "Imported", _Write.UPDATE: "Updated"}


@signal_app.command("template")
def template(
    format: str = typer.Option(
        "yaml",
        "--format",
        case_sensitive=False,
        help="Output format: `yaml` (commented; default) or `json` (structural; no comments).",
    ),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Emit a starter signal config to stdout."""
    _emit_doc(SIGNAL_TEMPLATE_YAML, format=_check_format(format), output=output)


@signal_app.command("create")
@_handle_api_errors
def create(
    file: str | None = typer.Option(
        None, "--file", "-f", help="YAML config ('-' for stdin). Omit to edit a fresh template in $EDITOR."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Check the name and the connection, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Create a signal in OpenBower from a YAML config, and save it.

    Its name and columns (`magpie openbower signal template`), made with the
    account's OpenBower connection."""
    _refuse_piped_unconfirmed("create", yes=yes, dry_run=dry_run)
    if file is None:
        body_text = _open_editor_or_abort(SIGNAL_TEMPLATE_YAML)
    elif file == "-":
        body_text = sys.stdin.read()
    else:
        body_text = _read_file_or_abort(file)
    parsed = _parse_yaml_or_abort(body_text, OpenBowerSignalCreate)
    # The starter sent as it is (its YAML, its JSON, its comments cut): what it
    # says, not its text, so it never makes the template's "my-signal".
    if parsed == _TEMPLATE_BODY:
        console.warn(
            "This is the unmodified template (nothing filled in). Edit it and pass it with "
            "-f, or run `magpie openbower signal create` (no -f) to fill it in interactively."
        )
        raise typer.Exit(code=1)
    body = parsed.model_dump(mode="json")
    _run_mutation(app_ctx(), body, write=_Write.CREATE, signal_id=None, dry_run=dry_run, yes=yes)


@signal_app.command("import")
@_handle_api_errors
def import_(
    name: str | None = typer.Option(
        None, "--name", help="What to call it here; asked for after the URL when left out."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Read its columns and show it, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Save an OpenBower signal by its webhook URL.

    The URL (from the signal's Webhook tab in OpenBower) is read from piped
    stdin or a hidden prompt, never an argument; then its name, unless
    --name gave it. Its columns are read from OpenBower; no connection is
    needed."""
    _refuse_piped_unconfirmed("import", yes=yes, dry_run=dry_run)
    if name is None and not sys.stdin.isatty():
        # Piped stdin holds the URL: there's no prompt to ask for a name.
        _abort("Piped input: give the name with --name.")
    # Each answer checked as it's given: a --name before the URL is read, the
    # URL's shape before the name is asked for.
    if name is not None:
        _edit_body({"name": name})
    url = _read_secret_from(None, _URL_PROMPT)
    _edit_body({"webhook_url": url})
    if name is None:
        name = _ask("Name")
    _run_mutation(app_ctx(), _body(name, url), write=_Write.IMPORT, signal_id=None, dry_run=dry_run, yes=yes)


@signal_app.command("get")
@_handle_api_errors
def get(
    signal_id: str = typer.Argument(..., help="Signal id (this server's, from `openbower signal list`)."),
    jsonl: bool = typer.Option(False, "--jsonl", help="Emit the signal as one JSON object instead of a field table."),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Show one saved signal, its webhook URL masked."""
    signal = app_ctx().api.openbower_signal.get(signal_id)
    _emit_detail(
        render=lambda: _print_signal(signal, f"Signal {signal.id}"),
        json_obj=lambda: signal.model_dump_json(),
        jsonl=jsonl,
        output=output,
    )


@signal_app.command("edit")
@_handle_api_errors
def edit(
    signal_id: str = typer.Argument(..., help="Signal id."),
    name: str | None = typer.Option(None, "--name", help="A new name."),
    webhook_url: bool = typer.Option(
        False, URL_FLAG, help="A new webhook URL for the same signal (a rotated one): piped or typed when asked."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Check the edit and show it, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Rename a saved signal, or give it a rotated webhook URL.

    The new URL is the one OpenBower shows for the same signal after rotating
    it. With neither flag, in a terminal, it asks for both (the URL hidden),
    Enter keeping each. Only what changes is sent; the rest stays."""
    ask = name is None and not webhook_url
    if ask and not sys.stdin.isatty():
        _abort(f"Piped input: give --name or {URL_FLAG}.")
    _refuse_piped_unconfirmed("update", yes=yes, dry_run=dry_run)
    ac = app_ctx()
    current = ac.api.openbower_signal.get(signal_id)
    # Each answer checked as it's given, as `import`'s: the URL before the
    # name is asked for, a --name before the URL is read.
    changes: dict[str, str] = {}
    if ask:
        if url := _read_secret(f"{_URL_PROMPT} (Enter keeps the saved one)"):
            changes.update(_edit_body({"webhook_url": url}))
        if (typed := _ask("Name", default=current.name)) != current.name:
            changes.update(_edit_body({"name": typed}))
        if not changes:
            console.warn("Nothing changed.")
            return
    else:
        if name is not None:
            changes.update(_edit_body({"name": name}))
        if webhook_url:
            changes.update(_edit_body({"webhook_url": _read_secret_from(None, _URL_PROMPT)}))
    _run_mutation(ac, _edit_body(changes), write=_Write.UPDATE, signal_id=signal_id, dry_run=dry_run, yes=yes)


@signal_app.command("refresh")
@_handle_api_errors
def refresh(signal_id: str = typer.Argument(..., help="Signal id.")) -> None:
    """Read a saved signal's columns again from OpenBower.

    After a column is added, renamed or removed there."""
    signal = app_ctx().api.openbower_signal.refresh(signal_id)
    _print_signal(signal, f"Signal {signal.id}, its columns read again:")


@signal_app.command("delete")
@_handle_api_errors
def delete(
    signal_id: str = typer.Argument(..., help="Signal id."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Delete a saved signal here. It stays in OpenBower. Refused while a
    step sends to it: point those steps elsewhere first (`watch list
    --signal <id>` lists them)."""
    ac = app_ctx()
    signal = ac.api.openbower_signal.get(signal_id)
    if not yes:
        if not sys.stdin.isatty():
            console.warn(f"Piped input: can't prompt. Re-run with --yes to delete {signal.name} ({signal.id}).")
            raise typer.Exit(code=1)
        console.warn(f"Delete {signal.name} ({signal.id})? It stays in OpenBower; only this copy goes.")
        if not typer.confirm("Delete?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    with _refused_while_in_use(codes={SIGNAL_IN_USE}, list_command=f"magpie watch list --signal {signal_id}"):
        ac.api.openbower_signal.delete(signal_id)
    console.success(f"Deleted signal {signal.name} ({signal.id})")


@signal_app.command("list")
@_handle_api_errors
def list_(
    after: str | None = typer.Option(None, "--after", help="Cursor (signal id) to page after."),
    limit: int | None = typer.Option(None, "--limit", "-l", help="Rows per page."),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("signal"),
    print_columns: bool = _print_columns_option("signal"),
    jsonl: bool = _jsonl_rows_option("signal"),
    output: str | None = _list_output_option(paginated=True),
) -> None:
    """List the account's saved signals, newest first.

    Cursor-paginated: on a terminal it prompt-pages (Fetch next page? [Y/n]);
    piped/`-o` it emits one page plus the next cursor for a scripted loop."""

    def record_of(signal: OpenBowerSignalWire, _response: object) -> dict[str, Any]:
        return signal.model_dump(mode="json")

    _emit_columns_paginated(
        fetch=lambda cursor, lim: app_ctx().api.openbower_signal.list(after=cursor, limit=lim),
        after=after,
        limit=limit,
        record_of=record_of,
        default_columns=_SIGNAL_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=(
            "No saved signals yet. Try `magpie openbower signal template` to create one in OpenBower, "
            "or `magpie openbower signal import` for one already there."
        ),
    )


def _body(name: str, webhook_url: str) -> dict[str, Any]:
    """An import's body, checked here first (a URL the server would refuse by
    its shape is said before any call)."""
    try:
        checked = OpenBowerSignalImport.model_validate({"name": name, "webhook_url": webhook_url})
    except ValidationError as exc:
        _abort_union_validation_error(exc, header="Can't save this signal:")
    return checked.model_dump(mode="json")


def _edit_body(changes: dict[str, str]) -> dict[str, Any]:
    """An edit's body: only what changes, checked here first."""
    try:
        checked = OpenBowerSignalEdit.model_validate(changes)
    except ValidationError as exc:
        _abort_union_validation_error(exc, header="Can't save this signal:")
    return checked.model_dump(mode="json", exclude_none=True)


def _run_mutation(
    ac: AppContext, body: dict[str, Any], *, write: _Write, signal_id: str | None, dry_run: bool, yes: bool
) -> None:
    """Preview -> confirm -> apply, as `webhook create`."""
    preview = _mutate(ac, body, write=write, signal_id=signal_id, dry_run=True)
    if not preview.dry_run or (preview.id and write is not _Write.UPDATE):
        raise _abort_unexpected("asked for a dry run but the server reported a saved signal", preview.id, noun="signal")
    _print_signal(preview, _PREVIEW[write])
    if dry_run:
        console.warn("Dry run only. Nothing was changed.")
        return
    # Piped input without --yes was refused before anything was read or sent
    # (`_refuse_piped_unconfirmed`), so a prompt here always has a terminal.
    if not yes and not typer.confirm(f"{write.value.capitalize()} this signal?"):
        console.warn("Aborted.")
        raise typer.Exit(code=1)
    result = _mutate(ac, body, write=write, signal_id=signal_id, dry_run=False)
    if result.dry_run or not result.id:
        raise _abort_unexpected(f"{write.value} did not confirm it saved", result.id, noun="signal")
    console.success(f"{_DONE[write]} signal {result.name} ({result.id})")
    if write is _Write.CREATE and result.name != body.get("name"):
        # Its name was taken meanwhile: saved as the next free one.
        console.warn(f"Saved as {result.name}: another signal took {body.get('name')} meanwhile.")


def _mutate(
    ac: AppContext, body: dict[str, Any], *, write: _Write, signal_id: str | None, dry_run: bool
) -> OpenBowerSignalMutationResponse:
    api = ac.api.openbower_signal
    if write is _Write.CREATE:
        return api.create(body, dry_run=dry_run)
    if write is _Write.IMPORT:
        return api.import_signal(body, dry_run=dry_run)
    if write is _Write.UPDATE and signal_id is not None:
        return api.update(signal_id, body, dry_run=dry_run)
    raise ValueError(f"no signal write for {write!r} (signal {signal_id!r})")
