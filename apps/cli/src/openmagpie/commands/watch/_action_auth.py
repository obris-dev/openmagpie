"""`magpie watch action auth`: set or clear a webhook step's auth as one
setting: a Bearer token, Basic username and password, or a key in a header
the receiver names. The server builds the header from it when it sends.

The secret (token, password, key) is piped or typed at a hidden prompt, never
taken from argv. A header of the same name in the step's `headers` (an
`Authorization` header saved before `auth` existed) is removed in the same
save, since `auth` sends it now.
"""

from __future__ import annotations

import sys
from enum import StrEnum
from typing import Annotated, NoReturn

import typer
from pydantic import ValidationError

from openmagpie_schema.watch import WatchActionWire, build_watch_action_input
from openmagpie_schema.watch_actions import ApiKeyAuth, BasicAuth, BearerAuth
from openmagpie_schema.watch_enums import WatchActionKind, WebhookAuthKind

from ... import console
from ...context import app_ctx
from .._shared import _abort_union_validation_error, _handle_api_errors, _read_secret
from ._actions import _print_action_detail, _run_action_mutation
from ._apps import action_app
from ._config import _edit_seed_config


class AuthChoice(StrEnum):
    """The kinds as typed on the command line, and `none` to clear it."""

    BEARER = "bearer"
    BASIC = "basic"
    API_KEY = "api-key"
    NONE = "none"


# Each kind as the config names it, and its model (which checks it, names
# the field holding its secret and the header it's sent as).
_KINDS: dict[AuthChoice, tuple[WebhookAuthKind, type[BearerAuth | BasicAuth | ApiKeyAuth]]] = {
    AuthChoice.BEARER: (WebhookAuthKind.BEARER, BearerAuth),
    AuthChoice.BASIC: (WebhookAuthKind.BASIC, BasicAuth),
    AuthChoice.API_KEY: (WebhookAuthKind.API_KEY, ApiKeyAuth),
}


@action_app.command("auth")
@_handle_api_errors
def action_auth(
    action_id: Annotated[str, typer.Argument(help="A webhook step's id (from `magpie watch action list`).")],
    kind: Annotated[
        AuthChoice,
        typer.Argument(help="bearer, basic, api-key (`api_key` in a config file), or none to clear it."),
    ],
    username: str | None = typer.Option(None, "--username", help="basic: the username."),
    header: str | None = typer.Option(None, "--header", help="api-key: the header it's sent in, e.g. X-API-Key."),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Set or clear a webhook step's auth.

    The token, password or key is piped or typed hidden, never an argument:
    `magpie watch action auth <id> bearer`, `... basic --username ops`,
    `... api-key --header X-API-Key`, `... none`. To replace only the secret
    of the auth a step has: `magpie watch action config <id> auth.token`
    (basic: `auth.password`, api-key: `auth.key`) with --secret."""
    _paired(kind, AuthChoice.BASIC, "--username", username)
    _paired(kind, AuthChoice.API_KEY, "--header", header)
    api = app_ctx().api.watch
    current = api.get_action(action_id)
    if current.kind != WatchActionKind.WEBHOOK.value:
        _abort(f"Action {action_id} is a {current.kind} step. Only webhook steps have auth.")
    config, corrupt = _edit_seed_config(current)
    if corrupt:
        _abort(f"Action {action_id}'s stored config is unreadable; replace it with `magpie watch action edit`.")
    if not yes and not dry_run and not sys.stdin.isatty():
        _abort("Input is piped, so there is no prompt to confirm. Check it with --dry-run, then re-run with --yes.")
    if kind is AuthChoice.NONE:
        if config.get("auth") is None:
            console.warn(f"Nothing to do: action {action_id} has no auth.")
            return
        config["auth"] = None
    else:
        auth_kind, model = _KINDS[kind]
        secret = _read_secret(
            model.SECRET_FIELD.capitalize(), hint=f"The {kind.value} {model.SECRET_FIELD} for action {action_id}."
        )
        if not secret:
            _abort(f"No {model.SECRET_FIELD}.")
        plain: dict[str, str] = {}
        if username is not None:
            plain["username"] = username
        if header is not None:
            plain["header"] = header
        try:
            # Checked first, so nothing is said about a header it won't send.
            auth = model.model_validate({"kind": auth_kind, model.SECRET_FIELD: secret, **plain})
        except ValidationError as e:
            _abort_union_validation_error(e, header="Auth error:")
        # The header it's sent as, by the schema's rule; a header saved under
        # that name (in any case) goes, as the server refuses both.
        sends = auth.header_name().lower()
        headers = config.get("headers") or {}
        removed = [name for name in headers if name.strip().lower() == sends]
        for name in removed:
            console.warn(f"This removes the step's {name} header.")
        config["headers"] = {name: value for name, value in headers.items() if name not in removed}
        config["auth"] = auth.model_dump(mode="json")
    try:
        build_watch_action_input(kind=current.kind, config=config)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Action config error:")
    updated = _run_action_mutation(
        lambda dr: api.edit_action(action_id, current.kind, config, dry_run=dr),
        is_edit=True,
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


def _paired(kind: AuthChoice, needs: AuthChoice, option: str, value: str | None) -> None:
    """`option` is given with the kind that needs it, and only with it."""
    if kind is needs and value is None:
        _abort(f"{needs.value} needs {option}.")
    if kind is not needs and value is not None:
        _abort(f"{option} is only for {needs.value}.")


def _abort(message: str) -> NoReturn:
    console.error(message)
    raise typer.Exit(code=1)
