"""`magpie connection` verbs: create, list, get, edit, delete (as `webhook`'s).
A secret never comes from argv or a file: it's read from piped stdin, the
kind's env var (`$OPENBOWER_API_KEY`, said when used), or a hidden prompt,
and reads back as `***`. A create, and an edit with a new key or address, is
checked with the service before it's saved; `create` and `edit` check the
settings here, preview (a dry run, the service's check made), confirm, then
apply. Piped input can't confirm, so without --yes (or --dry-run) it's
refused before the key is read or anything is sent. Its words and output
match `webhook`'s."""

from __future__ import annotations

import sys
from typing import Annotated, Any
from urllib.parse import urlsplit

import typer
from pydantic import ValidationError

from openmagpie_schema.connections import (
    LLM_KINDS,
    ConnectionInput,
    ConnectionKind,
    ConnectionSettingsBase,
    ReasoningEffort,
)
from openmagpie_schema.masking import REDACTED
from openmagpie_schema.urls import url_origin

from ... import console
from ...api.connection import ConnectionMutationResponse, ConnectionWire
from ...context import AppContext, app_ctx
from .._shared import (
    _abort,
    _abort_unexpected,
    _abort_union_validation_error,
    _ask,
    _columns_option,
    _emit_columns_paginated,
    _emit_detail,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _print_columns_option,
    _read_secret,
    _read_secret_from,
    _refuse_piped_unconfirmed,
    _transpose_option,
)
from .._shared.connections import (
    ADDRESS_FLAG,
    DEFAULT_FLAG,
    KIND_FLAG,
    MODEL_FLAG,
    NAME_FLAG,
    REASONING_FLAG,
    SECRET_FLAG,
    create_command,
)
from ._apps import connection_app
from ._kinds import (
    SECRET_ENV_VARS,
    label,
    say_newer_kinds,
    settings_class_or_refuse,
    settings_class_or_refuse_kind,
)
from ._render import _CONNECTION_COLUMNS, _print_connection, connection_record


@connection_app.command("create")
@_handle_api_errors
def create(
    kind: Annotated[
        ConnectionKind, typer.Option(..., KIND_FLAG, help="What to connect: openbower, or openai_compat (an LLM).")
    ],
    url: str = typer.Option(
        ..., ADDRESS_FLAG, help="Its address as this server reaches it, e.g. http://host:8000 (an LLM's ends in /v1)."
    ),
    name: Annotated[
        str | None, typer.Option(NAME_FLAG, help="An LLM's name in this account (default: its host).")
    ] = None,
    model: Annotated[
        str | None, typer.Option(MODEL_FLAG, help="An LLM's default model: what a step without one runs.")
    ] = None,
    reasoning: Annotated[
        ReasoningEffort | None,
        typer.Option(REASONING_FLAG, help="How much a thinking LLM reasons before it answers (none turns it off)."),
    ] = None,
    default: Annotated[
        bool, typer.Option(DEFAULT_FLAG, help="Make this LLM the account's default (its first is).")
    ] = False,
    key: Annotated[
        bool, typer.Option(SECRET_FLAG, help="An LLM's API key, read as an OpenBower key is (one needs it).")
    ] = False,
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Check it with the service and show it, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Connect a service, its key checked before it's saved.

    The key comes from piped stdin, its env var (OpenBower:
    $OPENBOWER_API_KEY), or a hidden prompt, never an argument. An LLM takes
    one only with --key: a local one usually needs none."""
    _refuse_piped_unconfirmed("create", yes=yes, dry_run=dry_run)
    cls = settings_class_or_refuse_kind(kind)
    secret_field = cls.SECRET_FIELDS[0]
    llm = kind in LLM_KINDS
    if not llm and (name or model or reasoning or default or key):
        _abort(f"{NAME_FLAG}, {MODEL_FLAG}, {REASONING_FLAG}, {DEFAULT_FLAG} and {SECRET_FLAG} are for an LLM.")
    if llm and not model:
        _abort(f"Give the LLM's default model: {MODEL_FLAG} <model>.")
    extra = {"default_model": model, "reasoning_effort": reasoning} if llm else {}
    # The address checked, and the one connection of a kind kept one of
    # looked for, before the key is asked for (a masked key passes).
    _body(cls, {cls.ADDRESS_FIELD: url, secret_field: REDACTED, **extra})
    ac = app_ctx()
    if not llm and (taken := ac.api.connection.list(kind=kind, limit=1).items):
        _abort(
            f"{cls.LABEL} is already connected ({taken[0].id}). Change it: "
            f"`magpie connection edit {taken[0].id} {ADDRESS_FLAG} <address> {SECRET_FLAG}`."
        )
    secret = _read_secret_from(SECRET_ENV_VARS.get(cls.KIND), f"{cls.LABEL} API key") if key or not llm else ""
    named = (name or urlsplit(url).hostname or url) if llm else None
    body = _body(cls, {cls.ADDRESS_FIELD: url, secret_field: secret, **extra}, name=named, is_default=default or None)
    _run_mutation(ac, body, connection_id=None, dry_run=dry_run, yes=yes)


@connection_app.command("get")
@_handle_api_errors
def get(
    connection_id: str = typer.Argument(..., help="Connection id."),
    jsonl: bool = typer.Option(
        False, "--jsonl", help="Emit the connection as one JSON object instead of a field table."
    ),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Show one connection, its secrets masked."""
    connection = app_ctx().api.connection.get(connection_id)
    _emit_detail(
        render=lambda: _print_connection(connection, f"Connection {connection.id}"),
        json_obj=lambda: connection.model_dump_json(),
        jsonl=jsonl,
        output=output,
    )
    say_newer_kinds([connection])


@connection_app.command("edit")
@_handle_api_errors
def edit(
    connection_id: str = typer.Argument(..., help="Connection id."),
    url: str | None = typer.Option(
        None, ADDRESS_FLAG, help="A new address. Another server (scheme, host or port) needs the key again."
    ),
    key: bool = typer.Option(
        False, SECRET_FLAG, help="Replace the key: read from piped stdin, its env var, or a hidden prompt."
    ),
    name: Annotated[str | None, typer.Option(NAME_FLAG, help="An LLM's new name.")] = None,
    model: Annotated[str | None, typer.Option(MODEL_FLAG, help="An LLM's new default model.")] = None,
    reasoning: Annotated[ReasoningEffort | None, typer.Option(REASONING_FLAG, help="An LLM's new reasoning.")] = None,
    default: Annotated[bool, typer.Option(DEFAULT_FLAG, help="Make this LLM the account's default.")] = False,
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Check the edit and show it, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Change a connection's address or key (an LLM's name, model, reasoning
    or default too).

    With no flag, in a terminal, it asks for the address and the key (the
    key hidden), Enter keeping each; what isn't given stays."""
    llm_flags = name is not None or model is not None or reasoning is not None or default
    ask = url is None and not key and not llm_flags
    if ask and not sys.stdin.isatty():
        _abort(f"Piped input: give {ADDRESS_FLAG} or {SECRET_FLAG}.")
    _refuse_piped_unconfirmed("update", yes=yes, dry_run=dry_run)
    ac = app_ctx()
    current = ac.api.connection.get(connection_id)
    cls = settings_class_or_refuse(current, "edit")
    if llm_flags and current.kind not in LLM_KINDS:
        _abort(f"{NAME_FLAG}, {MODEL_FLAG}, {REASONING_FLAG} and {DEFAULT_FLAG} are for an LLM.")
    settings: dict[str, Any] = dict(current.settings)
    saved_address = str(settings.get(cls.ADDRESS_FIELD, ""))
    new_key: str | None = None
    if ask:
        # Each answer checked as it's given: the address before the key is asked for.
        url = str(
            _body(cls, {**settings, cls.ADDRESS_FIELD: _ask("Address", default=saved_address)})["settings"][
                cls.ADDRESS_FIELD
            ]
        )
        if url_origin(url) == url_origin(saved_address):
            new_key = _read_secret(f"{cls.LABEL} API key (Enter keeps the saved one)") or None
        else:
            # Another server: its key, required (a saved key is never sent elsewhere).
            new_key = _read_secret(f"{cls.LABEL} API key for {urlsplit(url).hostname or url}")
            if not new_key and _key_required(cls):
                _abort("No key entered. Another server needs its own key.")
            new_key = new_key or ""
        if url == saved_address and new_key is None:
            console.warn("Nothing changed.")
            return
    if url is not None:
        # The new address checked first (the saved key masked), so a bad one
        # is said as such, not as a key to add.
        url = str(_body(cls, {**settings, cls.ADDRESS_FIELD: url})["settings"][cls.ADDRESS_FIELD])
        moved = url_origin(url) != url_origin(saved_address)
        if moved and not key and new_key is None:
            if settings.get(cls.SECRET_FIELDS[0]) == REDACTED:
                # The saved key isn't sent to another server: refused here, before any call.
                _abort(f"A key isn't kept for another server. Add {SECRET_FLAG} to enter it for {url}.")
        settings[cls.ADDRESS_FIELD] = url
    if key:
        new_key = _read_secret_from(SECRET_ENV_VARS.get(cls.KIND), f"{cls.LABEL} API key")
    if new_key is not None:
        settings[cls.SECRET_FIELDS[0]] = new_key
    if model is not None:
        settings["default_model"] = model
    if reasoning is not None:
        settings["reasoning_effort"] = reasoning
    body = _body(cls, settings, name=name, is_default=True if default else None)
    _run_mutation(ac, body, connection_id=connection_id, dry_run=dry_run, yes=yes)


@connection_app.command("delete")
@_handle_api_errors
def delete(
    connection_id: str = typer.Argument(..., help="Connection id."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Disconnect: the connection and its saved key are deleted. Destructive and not reversible."""
    ac = app_ctx()
    connection = ac.api.connection.get(connection_id)
    if not yes:
        if not sys.stdin.isatty():
            console.warn(
                f"Piped input: can't prompt. Re-run with --yes to disconnect {label(connection)} ({connection.id})."
            )
            raise typer.Exit(code=1)
        console.warn(f"Disconnect {label(connection)} ({connection.id})? Its saved key is deleted.")
        if not typer.confirm("Disconnect?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    ac.api.connection.delete(connection_id)
    console.success(f"Disconnected {label(connection)} ({connection.id})")


@connection_app.command("list")
@_handle_api_errors
def list_(
    kind: Annotated[ConnectionKind | None, typer.Option(KIND_FLAG, help="Only this kind.")] = None,
    after: str | None = typer.Option(None, "--after", help="Cursor (connection id) to page after."),
    limit: int | None = typer.Option(None, "--limit", "-l", help="Rows per page."),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("connection"),
    print_columns: bool = _print_columns_option("connection"),
    jsonl: bool = _jsonl_rows_option("connection"),
    output: str | None = _list_output_option(paginated=True),
) -> None:
    """List the account's connections, newest first.

    Cursor-paginated: on a terminal it prompt-pages (Fetch next page? [Y/n]);
    piped/`-o` it emits one page plus the next cursor for a scripted loop."""
    shown: list[ConnectionWire] = []

    def record_of(connection: ConnectionWire, _response: object) -> dict[str, Any]:
        shown.append(connection)
        return connection_record(connection)

    _emit_columns_paginated(
        fetch=lambda cursor, lim: app_ctx().api.connection.list(after=cursor, limit=lim, kind=kind),
        after=after,
        limit=limit,
        record_of=record_of,
        default_columns=_CONNECTION_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=f"No connections yet. Try `{create_command(ConnectionKind.OPENAI_COMPAT)}`.",
    )
    say_newer_kinds(shown)


def _body(
    cls: type[ConnectionSettingsBase],
    settings: dict[str, Any],
    *,
    name: str | None = None,
    is_default: bool | None = None,
) -> dict[str, Any]:
    """The request body, its settings checked here first (an address the
    server would refuse is said before any call); a masked key passes. A
    name or default left None stays as saved."""
    try:
        checked = cls.model_validate(settings)
    except ValidationError as exc:
        _abort_union_validation_error(exc, header=f"Can't save this {cls.LABEL} connection:")
    body = ConnectionInput(kind=cls.KIND, settings=checked.model_dump(mode="json"), name=name, is_default=is_default)
    return body.model_dump(mode="json", exclude_none=True)


def _key_required(cls: type[ConnectionSettingsBase]) -> bool:
    return cls.model_fields[cls.SECRET_FIELDS[0]].is_required()


def _run_mutation(ac: AppContext, body: dict[str, Any], *, connection_id: str | None, dry_run: bool, yes: bool) -> None:
    """Preview (the check made) -> confirm -> apply, as `webhook create`."""
    is_edit = connection_id is not None
    noun = "update" if is_edit else "create"
    preview = _mutate(ac, body, connection_id=connection_id, dry_run=True)
    if not preview.dry_run or (preview.id and not is_edit):
        raise _abort_unexpected(
            "asked for a dry run but the server reported a saved connection", preview.id, noun="connection"
        )
    _print_connection(preview, f"Would {noun} this connection (checked with the service):")
    if dry_run:
        console.warn("Dry run only. Nothing was changed.")
        return
    # Piped input without --yes was refused before anything was read or sent
    # (`_refuse_piped_unconfirmed`), so a prompt here always has a terminal.
    if not yes and not typer.confirm(f"{noun.capitalize()} this connection?"):
        console.warn("Aborted.")
        raise typer.Exit(code=1)
    result = _mutate(ac, body, connection_id=connection_id, dry_run=False)
    if result.dry_run or not result.id:
        raise _abort_unexpected(f"{noun} did not confirm it saved", result.id, noun="connection")
    console.success(f"{'Updated' if is_edit else 'Connected'} {label(result)} ({result.id})")


def _mutate(
    ac: AppContext, body: dict[str, Any], *, connection_id: str | None, dry_run: bool
) -> ConnectionMutationResponse:
    if connection_id is None:
        return ac.api.connection.create(body, dry_run=dry_run)
    return ac.api.connection.update(connection_id, body, dry_run=dry_run)
