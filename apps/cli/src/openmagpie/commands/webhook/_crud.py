"""`magpie webhook` verbs: template, create, list, get, edit, delete (as
`magpie feed`'s). YAML is the on-disk format; `create` and `edit` share the
validate -> preview -> confirm -> apply flow. A saved secret reads back as
`***`, and an edit that leaves it so keeps it. How it signs in is set with
`webhook auth`, so the secret never sits in a file."""

from __future__ import annotations

import sys

import typer
import yaml

from openmagpie_schema.webhooks import WebhookInUseResponse

from ... import console
from ...api.webhook import WebhookInput, WebhookMutationResponse, WebhookWire
from ...context import AppContext, app_ctx
from ...http import ApiError
from .._shared import (
    _abort_unexpected,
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
    _transpose_option,
)
from ._apps import WEBHOOK_TEMPLATE_YAML, webhook_app
from ._render import _WEBHOOK_COLUMNS, _print_webhook

# The refused delete's code, from the contract (as `feed delete`'s).
WEBHOOK_IN_USE = WebhookInUseResponse.model_fields["error"].default

# ── Template ───────────────────────────────────────────────────────────


@webhook_app.command("template")
def template(
    format: str = typer.Option(
        "yaml",
        "--format",
        case_sensitive=False,
        help="Output format: `yaml` (commented; default) or `json` (structural; no comments).",
    ),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Emit a starter webhook config to stdout."""
    _emit_doc(WEBHOOK_TEMPLATE_YAML, format=_check_format(format), output=output)


# ── Create ─────────────────────────────────────────────────────────────


@webhook_app.command("create")
@_handle_api_errors
def create(
    file: str | None = typer.Option(
        None, "--file", "-f", help="YAML config ('-' for stdin). Omit to edit a fresh template in $EDITOR."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Create a saved webhook from a YAML config."""
    body_text = _read_body(file, seed=WEBHOOK_TEMPLATE_YAML)
    if body_text.strip() == WEBHOOK_TEMPLATE_YAML.strip():
        console.warn(
            "This is the unmodified template (nothing filled in). Edit it and pass it with "
            "-f, or run `magpie webhook create` (no -f) to fill it in interactively."
        )
        raise typer.Exit(code=1)
    body = _parse_yaml_or_abort(body_text, WebhookInput)
    _run_mutation(app_ctx(), body, webhook_id=None, dry_run=dry_run, yes=yes)


# ── Get / Edit / Delete (one webhook) ──────────────────────────────────


@webhook_app.command("get")
@_handle_api_errors
def get(
    webhook_id: str = typer.Argument(..., help="Webhook id."),
    jsonl: bool = typer.Option(False, "--jsonl", help="Emit the webhook as one JSON object instead of a field table."),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Show one saved webhook, its secrets masked."""
    webhook = app_ctx().api.webhook.get(webhook_id)
    _emit_detail(
        render=lambda: _print_webhook(webhook, f"Webhook {webhook.id}"),
        json_obj=lambda: webhook.model_dump_json(),
        jsonl=jsonl,
        output=output,
    )


@webhook_app.command("edit")
@_handle_api_errors
def edit(
    webhook_id: str = typer.Argument(..., help="Webhook id."),
    file: str | None = typer.Option(
        None, "--file", "-f", help="YAML to apply ('-' for stdin). Omit to edit the current config in $EDITOR."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate the edit and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Replace one saved webhook's config. A value left as `***` keeps the saved one."""
    ac = app_ctx()
    seed = yaml.safe_dump(_edit_seed(ac.api.webhook.get(webhook_id)), sort_keys=False)
    body = _parse_yaml_or_abort(_read_body(file, seed=seed), WebhookInput)
    _run_mutation(ac, body, webhook_id=webhook_id, dry_run=dry_run, yes=yes)


@webhook_app.command("delete")
@_handle_api_errors
def delete(
    webhook_id: str = typer.Argument(..., help="Webhook id."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Delete one saved webhook. Destructive and not reversible."""
    ac = app_ctx()
    webhook = ac.api.webhook.get(webhook_id)
    if not yes:
        if not sys.stdin.isatty():
            console.warn(f"Piped input: can't prompt. Re-run with --yes to delete {webhook.name} ({webhook.id}).")
            raise typer.Exit(code=1)
        console.warn(f"Delete webhook {webhook.name} ({webhook.id})? This cannot be undone.")
        if not typer.confirm("Delete?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    try:
        ac.api.webhook.delete(webhook_id)
    except ApiError as e:
        if e.status != 409 or not isinstance(e.body, dict) or e.body.get("error") != WEBHOOK_IN_USE:
            raise
        # The server's message names the newest few; point at the full list.
        console.error(str(e.body.get("detail") or "The webhook is in use."))
        console.hint(f"List them: magpie watch list --webhook {webhook_id}")
        raise typer.Exit(code=1) from e
    console.success(f"Deleted webhook {webhook.name} ({webhook.id})")


# ── List ───────────────────────────────────────────────────────────────


@webhook_app.command("list")
@_handle_api_errors
def list_(
    after: str | None = typer.Option(None, "--after", help="Cursor (webhook id) to page after."),
    limit: int | None = typer.Option(None, "--limit", "-l", help="Rows per page."),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("webhook"),
    print_columns: bool = _print_columns_option("webhook"),
    jsonl: bool = _jsonl_rows_option("webhook"),
    output: str | None = _list_output_option(paginated=True),
) -> None:
    """List saved webhooks in the caller's account, newest first.

    Cursor-paginated: on a terminal it prompt-pages (Fetch next page? [Y/n]);
    piped/`-o` it emits one page plus the next cursor for a scripted loop."""
    _emit_columns_paginated(
        fetch=lambda cursor, lim: app_ctx().api.webhook.list(after=cursor, limit=lim),
        after=after,
        limit=limit,
        record_of=lambda w, _: w.model_dump(mode="json"),
        default_columns=_WEBHOOK_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg="No webhooks yet. Try `magpie webhook template`.",
    )


# ── Helpers ────────────────────────────────────────────────────────────


def _edit_seed(webhook: WebhookWire) -> dict:
    """A webhook as its editable config (secrets as they came, masked)."""
    return {key: value for key, value in webhook.model_dump(mode="json").items() if key in WebhookInput.model_fields}


def _read_body(file: str | None, *, seed: str) -> str:
    if file is None:
        return _open_editor_or_abort(seed)
    if file == "-":
        return sys.stdin.read()
    return _read_file_or_abort(file)


def _mutate(ac: AppContext, body: WebhookInput, *, dry_run: bool, webhook_id: str | None) -> WebhookMutationResponse:
    """Only the keys the file has: an edit keeps every field it leaves out
    (the server's rule), so a file without `auth` keeps the saved auth, and
    `auth: null` clears it."""
    payload = body.model_dump(mode="json", exclude_unset=True)
    if webhook_id is None:
        return ac.api.webhook.create(payload, dry_run=dry_run)
    return ac.api.webhook.update(webhook_id, payload, dry_run=dry_run)


def _run_mutation(
    ac: AppContext,
    body: WebhookInput,
    *,
    webhook_id: str | None,
    dry_run: bool,
    yes: bool,
    done: str | None = None,
) -> None:
    """Preview -> confirm -> apply, as `feed create` / `feed edit`. `done`
    words the success line for a command that changes one thing (`Set bearer
    auth on`); else it's `Created` / `Updated`."""
    is_edit = webhook_id is not None
    noun = "update" if is_edit else "create"
    preview = _mutate(ac, body, dry_run=True, webhook_id=webhook_id)
    if not preview.dry_run or (preview.id and not is_edit):
        raise _abort_unexpected(
            "asked for a dry run but the server reported a persisted webhook", preview.id, noun="webhook"
        )
    _print_webhook(preview, f"Would {noun} this webhook:")
    if dry_run:
        console.warn("Dry run only. Nothing was changed.")
        return
    if not yes:
        if not sys.stdin.isatty():
            console.warn(
                f"Piped input: can't prompt for confirmation. Re-run with --yes to {noun}, "
                f"--dry-run to validate only, or run the command without -f to use $EDITOR."
            )
            raise typer.Exit(code=1)
        if not typer.confirm(f"{noun.capitalize()} this webhook?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    result = _mutate(ac, body, dry_run=False, webhook_id=webhook_id)
    if result.dry_run or not result.id:
        raise _abort_unexpected(f"{noun} did not confirm persistence", result.id, noun="webhook")
    said = done or ("Updated" if is_edit else "Created")
    console.success(f"{said} webhook {result.name} ({result.id})")
