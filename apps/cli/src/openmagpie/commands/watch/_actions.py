"""`magpie watch action ...` verbs: surgical single-action chain ops.

The complement to the whole-watch YAML on `watch create`/`edit`: inspect, add,
edit, or drop one action without round-tripping the full config. `list`/`add`
take `--watch` (no action id yet); `get`/`edit`/`delete` take the action's own
id (as does `fields`, in `_action_fields.py`). `template` emits the starter file `add`/`edit` consume. All wrap
the server's `/v1/watches/<id>/actions` (chain list/add), `/v1/actions/<id>`
(per-action get/edit/delete) and `/v1/actions/<id>/fields` (what its input map
can name) endpoints.

The run / delivery AUDIT for an action is not here: it lives under the flat
`magpie activity` and `magpie delivery` nouns (observability is queried, not
walked through its parent chain).
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

import typer
import yaml
from pydantic import ValidationError

from openmagpie_schema.watch import (
    WatchActionMutationResponse,
    WatchActionWire,
    build_watch_action_input,
)

from ... import console
from ...context import app_ctx
from .._shared import (
    _abort_unexpected,
    _abort_union_validation_error,
    _check_format,
    _columns_option,
    _emit_columns_items,
    _emit_detail,
    _emit_doc,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _open_editor_or_abort,
    _print_columns_option,
    _print_detail,
    _read_file_or_abort,
    _transpose_option,
    col,
)
from ._apps import WATCH_ACTION_TEMPLATE_YAML, action_app
from ._config import _config_json, _edit_seed_config
from ._newer_steps import editable_step, say_newer_step, say_newer_steps, step_json, step_record
from ._render import resource_label

# The change `_run_action_mutation` runs, by name (only an add's preview has no id).
ACTION_CHANGE = {"ADD": "add", "EDIT": "edit", "MOVE": "move"}

# Default `watch action list` columns, as `HEADER:dot-path` into an action record.
_ACTION_COLUMNS = [col("ID:id"), col("RANK:rank"), col("KIND:kind"), col("SUMMARY:summary.detail")]


@action_app.command("list")
@_handle_api_errors
def action_list(
    watch_id: str = typer.Option(..., "--watch", "-w", help="Watch id whose action chain to list."),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("action"),
    print_columns: bool = _print_columns_option("action"),
    jsonl: bool = _jsonl_rows_option("action"),
    output: str | None = _list_output_option(paginated=False),
) -> None:
    """List a watch's action chain, in rank order."""
    actions = app_ctx().api.watch.list_actions(watch_id)
    _emit_columns_items(
        items=actions,
        record_of=step_record,
        default_columns=_ACTION_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg="No actions yet. Add one with `magpie watch action add`.",
    )
    say_newer_steps(actions)


@action_app.command("get")
@_handle_api_errors
def action_get(
    action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`)."),
    jsonl: bool = typer.Option(False, "--jsonl", help="Emit the action as one JSON object instead of a field table."),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Show one action's definition (kind + config) by its own id."""
    action = app_ctx().api.watch.get_action(action_id)
    _emit_detail(
        render=lambda: _print_action_detail(action),
        json_obj=lambda: step_json(action),
        jsonl=jsonl,
        output=output,
    )


def _print_action_detail(a: WatchActionWire, *, title: str | None = None) -> None:
    fields: list[tuple[str, str]] = [
        ("kind", a.kind),
        ("rank", str(a.rank)),
        ("summary", a.summary.detail or console.EMPTY),
    ]
    # A resource is named on every view of a step (get, and each edit's
    # preview): its config holds only the id.
    if (sends_to := resource_label(a)) is not None:
        fields.append(("sends to", sends_to))
    _print_detail(title or f"action {a.id}", fields)
    console.log("\nconfig:")  # the server-redacted config blob, in full
    # `config` is a typed per-kind model (built-in) or a plain dict (plugin kind);
    # normalize to its plain JSON dict for display (secrets already redacted). A
    # corrupt-at-rest config degrades to null on the wire (config=None), rendered
    # as `null` rather than crashing on the missing model.
    config_json = _config_json(a.config)
    console.log(json.dumps(config_json, indent=2, sort_keys=True))
    if a.config_unreadable:
        # This version can't read it: a newer server's shape, not damage.
        say_newer_step(a.id)
    elif a.config is None:
        # Consistent with the edit paths, which flag a corrupt config rather than
        # show a bare null: say why it's null so a reader doesn't read it as "unset".
        console.warn("This action's stored config is unreadable (corrupt at rest); shown as null above.")


@action_app.command("template")
def action_template(
    format: str = typer.Option(
        "yaml",
        "--format",
        case_sensitive=False,
        help="Output format: `yaml` (commented; default) or `json` (structural; no comments).",
    ),
    output: str | None = typer.Option(None, "--output", "-o", help="Write to a file instead of stdout."),
) -> None:
    """Emit a starter single-action file (the `{kind, config}` shape `add` / `edit` consume)."""
    fmt = _check_format(format)
    _emit_doc(WATCH_ACTION_TEMPLATE_YAML, format=fmt, output=output)


@action_app.command("add")
@_handle_api_errors
def action_add(
    watch_id: str = typer.Option(..., "--watch", "-w", help="Watch id whose chain to add to."),
    file: str | None = typer.Option(
        None, "--file", "-f", help="YAML/JSON action ('-' for stdin). Omit to fill in a template in $EDITOR."
    ),
    rank: int | None = typer.Option(
        None, "--rank", "-r", help="Where it goes in the chain (0-based). If not given, it goes last."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Add one action to a watch's chain.

    One action: `{kind: <kind>, config: {...}}` (the same shape as an entry in a
    watch template's `actions:` list, or `magpie watch action template`). Omit
    `-f` to fill in the template in $EDITOR."""
    if file is None:
        text = _open_editor_or_abort(WATCH_ACTION_TEMPLATE_YAML)
    elif file == "-":
        text = sys.stdin.read()
    else:
        text = _read_file_or_abort(file)
    kind, config = _parse_action_or_abort(text)
    api = app_ctx().api.watch
    created = _run_action_mutation(
        lambda dr: api.add_action(watch_id, kind, config, rank=rank, dry_run=dr),
        change=ACTION_CHANGE["ADD"],
        dry_run=dry_run,
        yes=yes,
    )
    if created is not None:
        console.success(f"Added {created.kind} at rank {created.rank} ({created.id})")


@action_app.command("edit")
@_handle_api_errors
def action_edit(
    action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`)."),
    file: str | None = typer.Option(
        None, "--file", "-f", help="YAML/JSON action ('-' for stdin). Omit to edit the current config in $EDITOR."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Replace one action's config in place (same position in the chain).

    One action: `{kind: <kind>, config: {...}}` ; `kind` must stay the action's
    own (a kind is fixed once it exists: to change it, `watch action add` the new
    action and `watch action delete` this one). Omit `-f` to edit the action's
    current config in $EDITOR (a masked secret left in place is preserved
    server-side)."""
    api = app_ctx().api.watch
    current = editable_step(api, action_id)
    if file is None:
        # Shared corrupt-degrade rule (see _edit_seed_config): a corrupt at-rest config
        # comes back null, so seed an empty placeholder and flag why in the seed.
        config, corrupt = _edit_seed_config(current)
        seed = (
            "# NOTE: the stored config was unreadable (corrupt) and replaced with an\n"
            "# empty placeholder; fill it in before applying.\n"
            if corrupt
            else ""
        )
        # str(): a built-in kind is a WatchActionKind StrEnum on the wire, and
        # yaml.safe_dump can't represent an enum (RepresenterError); a plugin kind is
        # already a plain str. Matches _crud._action_edit_seed's str(a.kind).
        seed += yaml.safe_dump({"kind": str(current.kind), "config": config}, sort_keys=False)
        text = _open_editor_or_abort(seed)
    elif file == "-":
        text = sys.stdin.read()
    else:
        text = _read_file_or_abort(file)
    kind, config = _parse_action_or_abort(text)
    updated = _run_action_mutation(
        lambda dr: api.edit_action(action_id, kind, config, dry_run=dr),
        change=ACTION_CHANGE["EDIT"],
        dry_run=dry_run,
        yes=yes,
    )
    if updated is not None:
        console.success(f"Updated action {updated.id} ({updated.kind}, rank {updated.rank})")


@action_app.command("delete")
@_handle_api_errors
def action_delete(
    action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`)."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Delete one action from a watch's chain by its own id (the chain renumbers
    to stay dense). The watch is resolved server-side."""
    api = app_ctx().api.watch
    action = api.get_action(action_id)  # resolve first so the confirm names what goes
    label = f"{action.kind} at rank {action.rank} ({action_id})"
    if not yes:
        if not sys.stdin.isatty():
            console.warn(f"Piped input: can't prompt. Re-run with --yes to delete action {label}.")
            raise typer.Exit(code=1)
        console.warn(f"Delete action {label}? The chain renumbers to stay dense.")
        if not typer.confirm("Delete?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    api.delete_action(action_id)
    console.success(f"Deleted action {label}")


def _parse_action_or_abort(text: str) -> tuple[str, dict[str, Any]]:
    """Parse a single-action file into `(kind, config)`. The expected
    shape is `{kind: <kind>, config: {...}}` ; the same shape as an entry
    in a watch template's `actions:` list, so an operator can copy one
    out and feed it here."""
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError as e:
        console.error(f"YAML parse error: {e}")
        raise typer.Exit(code=1) from None
    if not isinstance(parsed, dict):
        console.error("Action must be a YAML mapping with `kind` and `config`.")
        raise typer.Exit(code=1)
    kind = parsed.get("kind")
    config = parsed.get("config")
    if not isinstance(kind, str) or not kind:
        console.error("Action `kind` is required (a string).")
        raise typer.Exit(code=1)
    if not isinstance(config, dict):
        console.error("Action `config` must be a mapping.")
        raise typer.Exit(code=1)
    # Validate the config against the kind's typed shape HERE, at parse time, so a
    # config typo (a missing/out-of-range field) on a BUILT-IN kind renders per-field
    # errors like it did on main. Left unvalidated it would surface later as a
    # ValidationError the command-boundary handler mislabels as a version mismatch.
    # An UNKNOWN (plugin) kind is accepted here (it validates as the open plugin
    # member) and deferred to the server's known-kinds gate: the CLI can't enumerate
    # a deployment's registered plugin kinds, so a fork's kind must pass through.
    try:
        build_watch_action_input(kind=kind, config=config)
    except ValidationError as e:
        _abort_union_validation_error(e, header="Action config error:")
    return kind, config


def _run_action_mutation(
    mutate: Callable[[bool], WatchActionMutationResponse],
    *,
    change: str,
    dry_run: bool,
    yes: bool,
    check_preview: Callable[[WatchActionWire], None] | None = None,
) -> WatchActionWire | None:
    """Shared dry-run preview -> confirm -> apply for `watch action add`,
    `edit` (and `config` / `auth`, which edit) and `move`, mirroring
    `_run_mutation` for whole-watch (`change`, one of `ACTION_CHANGE`, names it
    in the preview and the prompt; an edit or a move keeps the action's id
    where `_run_mutation` checks `watch_id is not None`). `mutate(dry_run)` calls the api (True for the
    validate-only preview, False to apply). Returns the applied action node, or
    None on `--dry-run` (nothing applied). The interactive `[y/N]` confirm still
    gates a real apply; `--yes` skips it (required when piped). The response
    NESTS the action node under `.action` (dry-run add leaves `action.id` empty
    since nothing persisted). `check_preview` sees the preview before the
    dry-run stop and the confirm, and refuses (raising) what the server's
    answer shows it can't keep."""
    if change not in ACTION_CHANGE.values():
        raise ValueError(f"_run_action_mutation: unknown change {change!r}")
    noun, is_new = change, change == ACTION_CHANGE["ADD"]
    preview = mutate(True)
    # Server must honor dry_run (mirrors _run_mutation's guard): the preview must
    # be flagged dry_run, and an ADD preview must not carry an id - an id there
    # means a row persisted (an edit preview keeps the existing action's id).
    if not preview.dry_run or (preview.action.id and is_new):
        raise _abort_unexpected(
            "asked for a dry run but the server reported a persisted action", preview.action.id, noun="action"
        )
    label = preview.action.id
    title = f"Would {noun} action {label}:" if label else f"Would {noun} this action:"
    _print_action_detail(preview.action, title=title)
    if check_preview is not None:
        check_preview(preview.action)
    if dry_run:
        console.warn("Dry run only. Nothing was changed.")
        return None
    if not yes:
        if not sys.stdin.isatty():
            # Only an add or an edit takes a file, so only they can fall back to $EDITOR.
            editor = ", or run the command without -f to use $EDITOR" if change != ACTION_CHANGE["MOVE"] else ""
            console.warn(
                f"Piped input: can't prompt for confirmation. Re-run with --yes to {noun}, "
                f"--dry-run to validate only{editor}."
            )
            raise typer.Exit(code=1)
        if not typer.confirm(f"{noun.capitalize()} this action?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    result = mutate(False)
    if result.dry_run or not result.action.id:  # the apply must have actually persisted
        raise _abort_unexpected(f"{noun} did not confirm persistence", result.action.id, noun="action")
    return result.action
