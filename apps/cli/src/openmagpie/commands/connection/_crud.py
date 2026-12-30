"""`magpie connection` verbs: create, list, get, edit (as `webhook`'s;
delete is `_delete`). A secret never comes from argv or a file: it's read
from piped stdin, the kind's env var when it has one (`$OPENBOWER_API_KEY`,
said when used; a kind kept several of, an LLM's or Slack's, has none), or a hidden prompt, and reads back as `***`. A create, and an edit with a new key or address, is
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

from openmagpie_schema.connection_kinds import keeps_several
from openmagpie_schema.connections import ConnectionInput, ConnectionKind, ConnectionSettingsBase, ReasoningEffort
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
    NO_REASONING_FLAG,
    REASONING_FLAG,
    SECRET_FLAG,
    create_command,
)
from ._apps import connection_app
from ._flags import refuse_flags_it_doesnt_take, settings_flags
from ._kinds import (
    SECRET_ENV_VARS,
    address_is_preset,
    creatable,
    has_saved_key,
    label,
    say_newer_kinds,
    secret_prompt,
    settings_class_or_refuse,
)
from ._render import _CONNECTION_COLUMNS, _print_connection, connection_record


@connection_app.command("create")
@_handle_api_errors
def create(
    kind: Annotated[ConnectionKind, typer.Option(..., KIND_FLAG, help="What to connect: openbower, llm or slack.")],
    url: str | None = typer.Option(
        None,
        ADDRESS_FLAG,
        help="Its address as this server reaches it, e.g. http://host:8000 (an LLM's API, /v1). Slack's is preset.",
    ),
    model: Annotated[
        str | None, typer.Option(MODEL_FLAG, help="An LLM's default model: what a step that names none runs.")
    ] = None,
    name: Annotated[
        str | None,
        typer.Option(
            NAME_FLAG,
            help="Its name in this account (default: an LLM's host and port, a Slack workspace's own name).",
        ),
    ] = None,
    reasoning: Annotated[
        ReasoningEffort | None,
        typer.Option(REASONING_FLAG, help="How much a thinking LLM reasons before it answers (none turns it off)."),
    ] = None,
    default: Annotated[
        bool, typer.Option(DEFAULT_FLAG, help="Make it the account's default LLM (its first always is).")
    ] = False,
    key: Annotated[
        bool, typer.Option(SECRET_FLAG, help="Give an LLM an API key (OpenBower and Slack always take one).")
    ] = False,
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Check it with the service and show it, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Connect a service, checked with it before it's saved.

    A key comes from piped stdin, $OPENBOWER_API_KEY for OpenBower, or a
    hidden prompt, never an argument. An LLM takes one only with --key (a
    local one usually needs none), from a pipe or the prompt; Slack's bot
    token, from a pipe or the prompt."""
    _refuse_piped_unconfirmed("create", yes=yes, dry_run=dry_run)
    cls = creatable(kind)
    refuse_flags_it_doesnt_take(kind, cls, name=name, default=default, model=model, reasoning=reasoning)
    if cls.MODEL_FIELD is not None and cls.model_fields[cls.MODEL_FIELD].is_required() and not model:
        _abort(f"Give its default model: {MODEL_FLAG} <model>.")
    secret_field = cls.SECRET_FIELDS[0]
    if url is None and not address_is_preset(cls):
        _abort(f"Give its address: {ADDRESS_FLAG} <address>.")
    address = {} if url is None else {cls.ADDRESS_FIELD: url}
    settings = {**address, **settings_flags(cls, model, reasoning)}
    # The settings checked, and the one connection of a kind kept one of
    # looked for, before the key is asked for (a masked key passes).
    _body(cls, {**settings, secret_field: REDACTED})
    ac = app_ctx()
    if not keeps_several(kind) and (taken := ac.api.connection.list(kind=kind, limit=1).items):
        _abort(
            f"{cls.LABEL} is already connected ({taken[0].id}). Change it: "
            f"`magpie connection edit {taken[0].id} {ADDRESS_FLAG} <address> {SECRET_FLAG}`."
        )
    needs_key = key or cls.model_fields[secret_field].is_required()
    secret = _read_secret_from(SECRET_ENV_VARS.get(cls.KIND), secret_prompt(cls)) if needs_key else ""
    body = _body(cls, {**settings, secret_field: secret}, name=name, is_default=default or None)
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
        False, SECRET_FLAG, help="Replace the key: read from piped stdin, OpenBower's env var, or a hidden prompt."
    ),
    model: Annotated[str | None, typer.Option(MODEL_FLAG, help="An LLM's new default model.")] = None,
    name: Annotated[str | None, typer.Option(NAME_FLAG, help="Its new name (an LLM's or a Slack workspace's).")] = None,
    reasoning: Annotated[
        ReasoningEffort | None, typer.Option(REASONING_FLAG, help="How much a thinking LLM reasons.")
    ] = None,
    no_reasoning: Annotated[
        bool, typer.Option(NO_REASONING_FLAG, help="Stop sending an LLM a reasoning effort (one that takes none).")
    ] = False,
    default: Annotated[bool, typer.Option(DEFAULT_FLAG, help="Make it the account's default LLM.")] = False,
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Check the edit and show it, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Change a connection's address or key (an LLM's model, reasoning or
    default too, and the name of an LLM or a Slack workspace).

    With no flag, in a terminal, it asks for the address and the key (the
    key hidden), Enter keeping each; what isn't given stays."""
    changes = url is not None or key or model is not None or name is not None or reasoning is not None or no_reasoning
    ask = not changes and not default
    if ask and not sys.stdin.isatty():
        _abort(f"Piped input: give {ADDRESS_FLAG}, {SECRET_FLAG} or a setting to change.")
    _refuse_piped_unconfirmed("update", yes=yes, dry_run=dry_run)
    ac = app_ctx()
    current = ac.api.connection.get(connection_id)
    cls = settings_class_or_refuse(current, "edit")
    kind = cls.KIND
    refuse_flags_it_doesnt_take(
        kind, cls, name=name, default=default, model=model, reasoning=reasoning, no_reasoning=no_reasoning
    )
    if default and current.is_default:
        if not changes:
            console.warn(f"{label(current)} is already the default.")
            return
        default = False  # already the default: nothing to send for it
    settings: dict[str, Any] = dict(current.settings)
    saved_address = str(settings.get(cls.ADDRESS_FIELD, ""))
    has_key = has_saved_key(current, cls)
    new_key: str | None = None
    if ask:
        # Each answer checked as it's given: the address before the key is
        # asked for. A preset address (Slack's API) isn't asked for.
        asked = saved_address if address_is_preset(cls) else _ask("Address", default=saved_address)
        url = str(_body(cls, {**settings, cls.ADDRESS_FIELD: asked})["settings"][cls.ADDRESS_FIELD])
        if not has_key:
            new_key = _read_secret(f"{secret_prompt(cls)} (Enter for none)") or None
        elif url_origin(url) == url_origin(saved_address):
            new_key = _read_secret(f"{secret_prompt(cls)} (Enter keeps the saved one)") or None
        else:
            # Another server: its key, required (a saved key is never sent elsewhere).
            new_key = _read_secret(f"{secret_prompt(cls)} for {urlsplit(url).hostname or url}")
            if not new_key:
                _abort("No key entered. Another server needs its own key.")
        if url == saved_address and new_key is None:
            console.warn("Nothing changed.")
            return
    if url is not None:
        # The new address checked first (the saved key masked), so a bad one
        # is said as such, not as a key to add.
        url = str(_body(cls, {**settings, cls.ADDRESS_FIELD: url})["settings"][cls.ADDRESS_FIELD])
        if has_key and not key and new_key is None and url_origin(url) != url_origin(saved_address):
            # The saved key isn't sent to another server: refused here, before any call.
            _abort(f"A key isn't kept for another server. Add {SECRET_FLAG} to enter it for {url}.")
        settings[cls.ADDRESS_FIELD] = url
    if key:
        new_key = _read_secret_from(SECRET_ENV_VARS.get(cls.KIND), secret_prompt(cls))
    if new_key is not None:
        settings[cls.SECRET_FIELDS[0]] = new_key
    settings.update(settings_flags(cls, model, reasoning, no_reasoning=no_reasoning))
    body = _body(cls, settings, name=name, is_default=default or None)
    _run_mutation(ac, body, connection_id=connection_id, dry_run=dry_run, yes=yes)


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
        empty_msg=f"No connections yet. Try `{create_command(kind or ConnectionKind.OPENBOWER)}`.",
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
    name or default left None (null) keeps what's saved."""
    try:
        checked = cls.model_validate(settings)
    except ValidationError as exc:
        _abort_union_validation_error(exc, header=f"Can't save this {cls.LABEL} connection:")
    body = ConnectionInput(kind=cls.KIND, settings=checked.model_dump(mode="json"), name=name, is_default=is_default)
    return body.model_dump(mode="json")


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
