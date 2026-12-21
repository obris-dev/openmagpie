"""`magpie watch action auth`: set or clear a webhook step's auth as one
setting: a Bearer token, Basic username and password, or a key in a header
the receiver names. The server builds the header from it when it sends.

The secret (token, password, key) is piped or typed at a hidden prompt, never
taken from argv. A header of the same name in the step's `headers` (an
`Authorization` header saved before `auth` existed) is removed in the same
save, since `auth` sends it now.
"""

from __future__ import annotations

import shlex
import sys
from typing import Annotated

import typer
from pydantic import ValidationError

from openmagpie_schema.watch import WatchActionWire, build_watch_action_input
from openmagpie_schema.watch_enums import WatchActionKind

from ... import console
from ...context import app_ctx
from .._shared import _abort, _abort_union_validation_error, _handle_api_errors, _read_secret
from .._shared.webhook_auth import (
    AUTH_HELP,
    HEADER_HELP,
    USERNAME_HELP,
    AuthChoice,
    apply_auth,
    auth_option_problem,
    secret_name,
)
from ._actions import ACTION_CHANGE, _print_action_detail, _run_action_mutation
from ._apps import action_app
from ._config import _edit_seed_config
from ._newer_steps import editable_step
from ._render import named_resource


@action_app.command("auth")
@_handle_api_errors
def action_auth(
    action_id: Annotated[str, typer.Argument(help="A webhook step's id (from `magpie watch action list`).")],
    kind: Annotated[AuthChoice, typer.Argument(help=AUTH_HELP)],
    username: str | None = typer.Option(None, "--username", help=USERNAME_HELP),
    header: str | None = typer.Option(None, "--header", help=HEADER_HELP),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Set or clear a webhook step's auth.

    The token, password or key is piped or typed hidden, never an argument:
    `magpie watch action auth <id> bearer`, `... basic --username ops`,
    `... api-key --header X-API-Key`, `... none`. To replace only the secret
    of the auth a step has: `magpie watch action config <id> auth.token`
    (basic: `auth.password`, api-key: `auth.key`) with --secret."""
    if problem := auth_option_problem(kind, username=username, header=header):
        _abort(problem)
    api = app_ctx().api.watch

    def webhook_only(step: WatchActionWire) -> None:
        if step.kind != WatchActionKind.WEBHOOK.value:
            _abort(f"Action {action_id} is a {step.kind} step. Only webhook steps have auth.")

    current = editable_step(api, action_id, check_first=webhook_only)
    config, corrupt = _edit_seed_config(current)
    if corrupt:
        _abort(f"Action {action_id}'s stored config is unreadable; replace it with `magpie watch action edit`.")
    if (webhook_id := config.get("webhook_id")) and not current.resource_name:
        # Its saved webhook is gone: auth there would change nothing.
        _abort(
            f"Action {action_id} sends to {named_resource(None, webhook_id, 'a saved webhook')}. Give it a URL of its own: "
            f"`magpie watch action edit {action_id}`."
        )
    if webhook_id:
        # Its auth is the saved webhook's: say how to set that, as typed here.
        options = "".join(
            f" {flag} {shlex.quote(value)}"
            for flag, value in (("--username", username), ("--header", header))
            if value is not None
        )
        _abort(
            f"Action {action_id} sends to saved webhook "
            f"{named_resource(current.resource_name, webhook_id, 'a saved webhook')}, "
            f"whose auth it uses. To change it for every step that sends there: "
            f"`magpie webhook auth {webhook_id} {kind.value}{options}`. To give this step its own URL and auth "
            f"instead: `magpie watch action edit {action_id}`."
        )
    if not yes and not dry_run and not sys.stdin.isatty():
        _abort("Input is piped, so there is no prompt to confirm. Check it with --dry-run, then re-run with --yes.")
    secret = ""
    if kind is AuthChoice.NONE:
        if config.get("auth") is None:
            console.warn(f"Nothing to do: action {action_id} has no auth.")
            return
    else:
        name = secret_name(kind)
        secret = _read_secret(name.capitalize(), hint=f"The {kind.value} {name} for action {action_id}.")
        if not secret:
            _abort(f"No {name}.")
    try:
        # Checked first, so nothing is said about a header it won't send.
        removed = apply_auth(config, kind, secret=secret, username=username, header=header)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Auth error:")
    for removed_name in removed:
        console.warn(f"This removes the step's {removed_name} header.")
    try:
        build_watch_action_input(kind=current.kind, config=config)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Action config error:")
    updated = _run_action_mutation(
        lambda dr: api.edit_action(action_id, current.kind, config, dry_run=dr),
        change=ACTION_CHANGE["EDIT"],
        dry_run=dry_run,
        yes=yes,
        check_preview=None if kind is AuthChoice.NONE else _server_keeps_auth,
    )
    if updated is None:
        return
    if kind is AuthChoice.NONE:
        _print_action_detail(updated, title=f"Cleared the auth on action {updated.id}:")
    else:
        _print_action_detail(updated, title=f"Set {kind.value} auth on action {updated.id}:")


def _server_keeps_auth(preview: WatchActionWire) -> None:
    """Refuse before anything is applied when the server's preview has no
    auth: a server older than auth drops it as a key it doesn't know, and
    the header this removes would go with it, so the step would send with
    no credential at all."""
    if getattr(preview.config, "auth", None) is None:
        _abort(
            "This server doesn't support webhook auth yet. Nothing was changed. Update the server, then run this again."
        )
