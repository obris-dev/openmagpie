"""`magpie watch action fields <id>`: the fields an action can send.

A list view like `watch action list`: one row per field the action's
`fields` (or `columns`) map can name, the post's fields and the outputs of
the actions above it, each with what to write in the map for it (`write_as`),
so `--jsonl` is one object per row and `--columns` / `--transpose` work as
everywhere. For an action not added yet, `--watch <id> --kind <kind>`
lists what one of that kind could send, placed at `--rank` (if not given,
it goes last). Each row's label and column type are the server's; it lists
only the actions before this one (an action takes values only from actions
above it), and one from a server older than that rule, listing an action
after it, is marked `runs after` (its outputs are empty when this one sends). Wraps `GET /v1/actions/<id>/fields` and
`GET /v1/watches/<id>/fields?kind=&rank=`. `inputs`, its older name, still
runs it (hidden).
"""

from __future__ import annotations

import json

import typer
from pydantic import BaseModel

from openmagpie_schema.watch import StepInputsResponse

from ...context import app_ctx
from .._shared import (
    _columns_option,
    _emit_columns_items,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _print_columns_option,
    _transpose_option,
    col,
)
from ._apps import action_app

NOTHING_TO_SEND = "No fields yet: the watch's feeds have no sources, and no action above this one has outputs."
# Where a field comes from (`source`): the post, or another action.
FROM_POST = "post"
FROM_ACTION = "action"


class ActionFieldRow(BaseModel):
    """One field an action's map can name: where it's from (`source`: `post`
    or `action`), the field, its label, the action's id, rank and kind (None
    for a post field), what to write in the
    map for it (`write_as`: the field's name, or `{"step", "field"}`), and,
    for an OpenBower action, the column type a new signal gives it."""

    source: str
    field: str
    label: str
    step: str | None = None
    rank: int | None = None
    kind: str | None = None
    write_as: str | dict[str, str]
    column_type: str | None = None
    runs_after: bool = False


def _pasteable(value: object) -> str:
    """WRITE AS as the table shows it: another action's output as JSON, so it
    pastes into YAML as is (a field named `true` stays a string). `--jsonl`
    carries the object itself."""
    return json.dumps(value) if isinstance(value, dict) else str(value)


def from_words(row: ActionFieldRow) -> str:
    """Where a field is from, as the table says it: `post`, or the action as
    `watch action list` ranks it, marked when it runs after this one."""
    if row.source == FROM_POST:
        return FROM_POST
    return f"rank {row.rank} ({row.kind}){', runs after' if row.runs_after else ''}"


# The table's FROM: words only a person reads, never in --jsonl.
_FROM_SHOWN = "from"
_FIELD_COLUMNS = [
    col(f"FROM:{_FROM_SHOWN}"),
    col("FIELD:field"),
    col("WRITE AS:write_as", width=0, fmt=_pasteable),
]


@action_app.command("fields")
@_handle_api_errors
def action_fields(
    action_id: str | None = typer.Argument(None, help="Action id (from `magpie watch action list`)."),
    watch: str | None = typer.Option(None, "--watch", "-w", help="A watch, for an action not added yet (with --kind)."),
    kind: str | None = typer.Option(None, "--kind", help="The kind of action not added yet (e.g. bower)."),
    rank: int | None = typer.Option(
        None,
        "--rank",
        "-r",
        min=0,
        help="Where the action not added yet would go in the chain (0-based). If not given, it goes last.",
    ),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("field"),
    print_columns: bool = _print_columns_option("field"),
    jsonl: bool = _jsonl_rows_option("field"),
    output: str | None = _list_output_option(paginated=False),
) -> None:
    """List the fields an action can send: the post's, and the outputs of the actions above it.

    One row per field, with what to write in the action's `fields` or
    `columns` map for it (WRITE AS: a post field by name, another action's
    output as `{"step": <id>, "field": <name>}`). Give an action's id, or
    --watch and --kind (and --rank, where it would go) for one not added
    yet. Only the actions before it are listed: an action takes values only
    from actions above it."""
    api = app_ctx().api.watch
    if action_id and rank is not None:
        raise typer.BadParameter(
            "an action that's added has its own place; --rank places one not added yet", param_hint="--rank"
        )
    if action_id and not watch and not kind:
        inputs = api.get_action_inputs(action_id)
    elif watch and kind and not action_id:
        inputs = api.get_watch_inputs(watch, kind, rank=rank)
    else:
        # A usage error, as `feed source seek`'s: exactly one way to name the action.
        raise typer.BadParameter(
            "pass exactly one target: an action id (`magpie watch action fields <action_id>`) "
            "or `--watch <watch_id> --kind <kind>` (and `--rank`) for an action not added yet",
            param_hint="ACTION_ID / --watch",
        )
    _emit_columns_items(
        items=field_rows(inputs),
        record_of=lambda row: row.model_dump(mode="json") | ({} if jsonl else {_FROM_SHOWN: from_words(row)}),
        default_columns=_FIELD_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=NOTHING_TO_SEND,
    )


# Its older name (never released), for a CLI built from main before the rename.
action_app.command("inputs", hidden=True)(action_fields)


def field_rows(inputs: StepInputsResponse) -> list[ActionFieldRow]:
    """One row per field the map can name: the post's fields, then each
    other action's outputs, each with its label and column type and marked
    when its action runs after the one asking, as the server says."""
    rows = [
        ActionFieldRow(
            source=FROM_POST,
            field=option.field,
            label=option.label,
            write_as=option.field,
            column_type=option.column_type,
        )
        for option in inputs.item
    ]
    for step in inputs.steps:
        # Each output's label and type (an older server's answer has none: the name stands in).
        outputs = {output.field: output for output in step.outputs}
        rows += [
            ActionFieldRow(
                source=FROM_ACTION,
                field=name,
                label=outputs[name].label if name in outputs else name,
                step=step.step,
                rank=step.rank,
                kind=step.kind,
                write_as={"step": step.step, "field": name},
                column_type=outputs[name].column_type if name in outputs else None,
                runs_after=step.runs_after,
            )
            for name in step.fields
        ]
    return rows
