"""`magpie webhook auth`: set or clear a saved webhook's auth as one
setting (as `magpie watch action auth` does for a step's own URL). The
secret is piped or typed hidden, never an argument."""

from __future__ import annotations

import sys
from typing import Annotated

import typer
from pydantic import ValidationError

from ... import console
from ...api.webhook import WebhookInput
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
from ._apps import webhook_app
from ._crud import _edit_seed, _run_mutation


@webhook_app.command("auth")
@_handle_api_errors
def webhook_auth(
    webhook_id: Annotated[str, typer.Argument(help="Webhook id (from `magpie webhook list`).")],
    kind: Annotated[AuthChoice, typer.Argument(help=AUTH_HELP)],
    username: str | None = typer.Option(None, "--username", help=USERNAME_HELP),
    header: str | None = typer.Option(None, "--header", help=HEADER_HELP),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Set or clear a saved webhook's auth.

    The token, password or key is piped or typed hidden, never an argument:
    `magpie webhook auth <id> bearer`, `... basic --username ops`,
    `... api-key --header X-API-Key`, `... none`."""
    if problem := auth_option_problem(kind, username=username, header=header):
        _abort(problem)
    ac = app_ctx()
    webhook = ac.api.webhook.get(webhook_id)
    if not yes and not dry_run and not sys.stdin.isatty():
        _abort("Input is piped, so there is no prompt to confirm. Check it with --dry-run, then re-run with --yes.")
    body = _edit_seed(webhook)
    secret = ""
    if kind is AuthChoice.NONE:
        if body.get("auth") is None:
            console.warn(f"Nothing to do: webhook {webhook.name} has no auth.")
            return
    else:
        name = secret_name(kind)
        secret = _read_secret(name.capitalize(), hint=f"The {kind.value} {name} for webhook {webhook.name}.")
        if not secret:
            _abort(f"No {name}.")
    try:
        removed = apply_auth(body, kind, secret=secret, username=username, header=header)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Auth error:")
    for removed_name in removed:
        console.warn(f"This removes the webhook's {removed_name} header.")
    try:
        # The rest of the saved webhook, as it read back: one saved before a
        # check got stricter is refused here, said under its field.
        data = WebhookInput.model_validate(body)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Webhook error:")
    # As `watch action auth` words it.
    done = "Cleared the auth on" if kind is AuthChoice.NONE else f"Set {kind.value} auth on"
    _run_mutation(ac, data, webhook_id=webhook_id, dry_run=dry_run, yes=yes, done=done)
