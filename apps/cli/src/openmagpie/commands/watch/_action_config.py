"""`magpie watch action config`: show an action's config, or change one value
in it, the rest kept.

`--secret` says the value is a secret: it is never taken from argv, only
piped or typed at a hidden prompt, and it is kept as text. The caller says
so, since only they know a value they are adding is secret. A key whose
current value comes back masked is refused without `--secret`, a guard that
stops a mistake but never decides on its own. Any other value takes the type
of the one it replaces, so `300` stays a number where the config holds a
number and text where it holds text. An entry of the step's input map
(`fields.<key>` / `columns.<key>`) is another step's output when it reads as
a JSON object (as `watch action fields` prints it), else an item field by
name, whatever it held before. `null` sets a setting back to its default
(`connection_id null` runs the step on the default LLM, `engine.model null`
on that LLM's default model); in a map of text it stays text. A step sends to its own URL or to a saved
webhook or signal, never both: setting one side's key clears the other (the
schema's `RESOURCE_FIELD` / `OWN_TARGET_FIELDS`), so a step moves between
them one key at a time, its own URL always given as a secret.
"""

from __future__ import annotations

import json
import sys
from enum import Enum
from typing import Any, NoReturn

import typer
import yaml
from pydantic import BaseModel, ValidationError

from openmagpie_schema.masking import looks_redacted_url
from openmagpie_schema.watch import WatchActionWire, build_watch_action_input
from openmagpie_schema.watch_actions import WatchActionConfigBase

from ... import console
from ...context import app_ctx
from .._shared import _abort_union_validation_error, _handle_api_errors, _read_secret
from ._actions import ACTION_CHANGE, _print_action_detail, _run_action_mutation
from ._apps import action_app
from ._config import _edit_seed_config
from ._newer_steps import editable_step, say_newer_step


@action_app.command("config")
@_handle_api_errors
def action_config(
    action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`)."),
    key: str | None = typer.Argument(
        None, help="A dotted path into the config: `url`, `digest_interval_seconds`, `fields.c_title`."
    ),
    value: str | None = typer.Argument(
        None, help="The new value, or null for the setting's default. Omit to pipe it or be asked for it."
    ),
    secret: bool = typer.Option(
        False,
        "--secret",
        help="The value is a secret (a URL with a token, a header): piped or typed hidden, never an argument.",
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Show an action's config, or change one value in it.

    With no key, prints the config (secrets masked). With a key and a value,
    sets it, keeping the rest; omit the value to pipe it or be asked for it.
    null sets a setting back to its default (connection_id null: the default
    LLM). Give a secret, such as a webhook or bower URL, with --secret: it is then
    piped or typed hidden, never taken as an argument. Setting a step's saved
    webhook or signal (webhook_id, signal_id) clears its own URL, and setting
    its own url clears the saved one: a step sends to one or the other."""
    api = app_ctx().api.watch
    if key is None:
        current = api.get_action(action_id)
        if current.config_unreadable:  # only a read: say what it can't show
            say_newer_step(action_id)
            return
    else:
        current = editable_step(api, action_id)
    config, corrupt = _edit_seed_config(current)
    if corrupt:
        console.error(f"Action {action_id}'s stored config is unreadable; replace it with `magpie watch action edit`.")
        raise typer.Exit(code=1)
    if key is None:
        console.log(yaml.safe_dump(config, sort_keys=False).rstrip())
        return
    parent, leaf = _config_parent(config, key)
    existing = parent.get(leaf)
    # A step's own URL is always a secret where its kind can also send to a
    # saved resource (its path holds a token): never from argv, even when
    # the step points at a resource now and has no URL to mask.
    masked = isinstance(existing, str) and looks_redacted_url(existing)
    own_url = key == _OWN_URL and _target_fields(current) is not None
    if (masked or own_url) and not secret:
        console.error(f"{key} is a secret. Add --secret, then pipe it or type it hidden.")
        raise typer.Exit(code=1)
    if secret and value is not None:
        console.error(f"With --secret, {key} is piped or typed hidden, never given as an argument.")
        raise typer.Exit(code=1)
    if not yes and not dry_run and not sys.stdin.isatty():
        console.error(
            "Input is piped, so there is no prompt to confirm. Check it with --dry-run, then re-run with --yes."
        )
        raise typer.Exit(code=1)
    text = value if value is not None else _ask(key, secret=secret)
    if not text:
        console.error(f"No value for {key}.")
        raise typer.Exit(code=1)
    if secret:
        parent[leaf] = text
    elif _is_input(current, key):
        parent[leaf] = _input_typed(text)
    elif text == "null" and (cleared_to := _null_value(current, key)) is not _NOT_A_SETTING:
        parent[leaf] = cleared_to
    else:
        parent[leaf] = _typed(key, text, existing, parent)
    kind = str(current.kind)
    if (cleared := _switch_target(_target_fields(current), config, key)) is not None:
        console.hint(cleared)
    try:
        build_watch_action_input(kind=kind, config=config)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Action config error:")
    updated = _run_action_mutation(
        lambda dr: api.edit_action(action_id, kind, config, dry_run=dr),
        change=ACTION_CHANGE["EDIT"],
        dry_run=dry_run,
        yes=yes,
    )
    if updated is not None:
        _print_action_detail(updated, title=f"Set {key} on action {updated.id}:")


_OWN_URL = "url"


def _target_fields(action: WatchActionWire) -> type[WatchActionConfigBase] | None:
    """The step's config class when its kind sends to a saved resource or
    its own target (`RESOURCE_FIELD` / `OWN_TARGET_FIELDS`, the schema's),
    else None."""
    config = action.config
    if isinstance(config, WatchActionConfigBase) and type(config).RESOURCE_FIELD:
        return type(config)
    return None


def _switch_target(config_class: type[WatchActionConfigBase] | None, config: dict[str, Any], key: str) -> str | None:
    """Clear the other side when `key` sets one side of where a step sends:
    the resource's id clears its own target (each key to its model default,
    so a setting the server keeps when left out, a webhook's `auth`, is sent
    cleared); its own `url` clears the resource's id. Says what it cleared,
    or None when it cleared nothing."""
    if config_class is None:
        return None
    resource_key = config_class.RESOURCE_FIELD
    if key == resource_key:
        cleared = {name: _default(config_class, name) for name in config_class.OWN_TARGET_FIELDS}
        dropped = [name for name, value in cleared.items() if config.get(name, value) != value]
        config.update(cleared)
        return f"Cleared its own {', '.join(dropped)}: it sends to the saved one now." if dropped else None
    if key == _OWN_URL and config.get(resource_key) is not None:
        config[resource_key] = None
        return f"Cleared {resource_key}: it sends to its own URL now."
    return None


_NOT_A_SETTING = object()


def _null_value(action: WatchActionWire, key: str) -> Any:
    """What `null` sets `key` to: its setting's default, read off the
    config's model along the dotted path. `_NOT_A_SETTING` when `key` names
    no setting (an entry of a map), where `null` is text. Refused for the
    saved resource's id, whose other side is the step's own URL, and for a
    setting with no default."""
    config = action.config
    if not isinstance(config, WatchActionConfigBase):
        return _NOT_A_SETTING
    model: type[BaseModel] | None = type(config)
    *path, leaf = key.split(".")
    for part in path:
        model = _sub_model(model, part)
    if model is None or leaf not in model.model_fields:
        return _NOT_A_SETTING
    if not path and key == type(config).RESOURCE_FIELD:
        console.error(f"{key} can't be null: to stop sending to the saved one, set its own url (with --secret).")
        raise typer.Exit(code=1)
    if model.model_fields[leaf].is_required():
        console.error(f"{key} has no default: give it a value.")
        raise typer.Exit(code=1)
    return _default(model, leaf)


def _sub_model(model: type[BaseModel] | None, part: str) -> type[BaseModel] | None:
    """The model of `model`'s field `part`, or None when it isn't one."""
    field = None if model is None else model.model_fields.get(part)
    annotation = None if field is None else field.annotation
    return annotation if isinstance(annotation, type) and issubclass(annotation, BaseModel) else None


def _default(config_class: type[BaseModel], name: str) -> Any:
    """A field's model default as JSON sends it (a fresh one, for a mutable
    default)."""
    default = config_class.model_fields[name].get_default(call_default_factory=True)
    return default.value if isinstance(default, Enum) else default


def _config_parent(config: dict[str, Any], key: str) -> tuple[dict[str, Any], str]:
    """The dict holding `key`'s last part, walking its dotted path. Every part
    before the last must already name an object, and none may be empty."""
    parts = key.split(".")
    if any(not part for part in parts):
        console.error(f"{key}: a path part is empty.")
        raise typer.Exit(code=1)
    *path, leaf = parts
    parent = config
    for part in path:
        child = parent.get(part)
        if not isinstance(child, dict):
            console.error(f"{key}: the config has no object at {part!r}.")
            raise typer.Exit(code=1)
        parent = child
    return parent, leaf


def _ask(key: str, *, secret: bool) -> str:
    """The value from piped stdin, else a prompt: hidden for a secret."""
    if secret or not sys.stdin.isatty():
        return _read_secret(key)
    answer = typer.prompt(key, default="", show_default=False)
    return answer.strip()


def _is_input(action: WatchActionWire, key: str) -> bool:
    """Whether `key` is one entry of the step's input map (`fields.company`,
    `columns.c_who`), whose value is an item field or another step's output.
    Only a map keyed by name: a list of entries (a Slack step's `fields`) is
    set whole."""
    config = action.config
    map_key = config.INPUT_MAP_FIELD if isinstance(config, WatchActionConfigBase) else ""
    if not map_key or not isinstance(getattr(config, map_key, None), dict):
        return False
    return key.startswith(f"{map_key}.") and key.count(".") == 1


def _input_typed(text: str) -> str | dict[str, Any]:
    """An input as text: another step's output when it reads as a JSON object
    (`{"step": ..., "field": ...}`, as `watch action fields` prints it), else
    an item field by name. Either way round, whatever the entry held before."""
    parsed = _json(text)
    return parsed if isinstance(parsed, dict) else text


def _typed(key: str, text: str, existing: Any, parent: dict[str, Any]) -> Any:
    """`text` as the type of the value it replaces. A new key in a map of
    text stays text; any other new key is JSON when it parses, else text."""
    if isinstance(existing, bool):
        if text.lower() not in ("true", "false"):
            _refuse(key, "true or false")
        return text.lower() == "true"
    if isinstance(existing, int):
        try:
            return int(text)
        except ValueError:
            _refuse(key, "a whole number")
    if isinstance(existing, float):
        try:
            return float(text)
        except ValueError:
            _refuse(key, "a number")
    if isinstance(existing, str):
        return text
    if isinstance(existing, (dict, list)):
        parsed = _json(text)
        if not isinstance(parsed, type(existing)):
            _refuse(key, "a JSON object" if isinstance(existing, dict) else "a JSON list")
        return parsed
    siblings = list(parent.values())
    if siblings and all(isinstance(sibling, str) for sibling in siblings):
        return text
    parsed = _json(text)
    return text if parsed is None else parsed


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None


def _refuse(key: str, wanted: str) -> NoReturn:
    console.error(f"{key} takes {wanted}.")
    raise typer.Exit(code=1)
